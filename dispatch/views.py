"""
Dispatch Views
==============
Handles dispatch note creation by customers, WH confirmation,
gate pass generation, print view, and auto service notes.
"""
import uuid
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.core.paginator import Paginator
from .models import DispatchNote, DispatchItem
from warehouse.models import Pallet, SpaceAllocation


@login_required
def dispatch_list(request):
    """List dispatch notes — filtered by account for customers."""
    qs = DispatchNote.objects.filter(account=request.user.account) if request.user.account else DispatchNote.objects.all()
    paginator = Paginator(qs.select_related('account').order_by('-created_at'), 15)
    return render(request, 'dispatch/list.html', {
        'dispatches': paginator.get_page(request.GET.get('page'))
    })


@login_required
def dispatch_create(request):
    """
    Customer creates a dispatch note by selecting:
    - Pallets (Pallet type) — checked by barcode
    - Space allocations (Space type) — enter qty to release
    """
    account = request.user.account

    if request.method == 'POST':
        pallet_ids    = request.POST.getlist('pallet_ids')
        space_ids     = request.POST.getlist('space_allocation_ids')
        space_qtys    = request.POST.getlist('space_qtys')

        if not pallet_ids and not space_ids:
            messages.error(request, "Select at least one pallet or space unit to dispatch.")
            return redirect('/dispatch/create/')

        dispatch_num = 'DSP-' + timezone.now().strftime('%Y%m%d') + '-' + str(uuid.uuid4())[:6].upper()

        dispatch = DispatchNote.objects.create(
            dispatch_number  = dispatch_num,
            account          = account,
            created_by       = request.user,
            driver_name      = request.POST['driver_name'],
            driver_id_number = request.POST.get('driver_id_number', ''),
            vehicle_plate    = request.POST['vehicle_plate'],
            destination      = request.POST.get('destination', ''),
            notes            = request.POST.get('notes', ''),
            status           = 'Pending',
        )

        # Link pallets — verify each belongs to this account and is in stock
        for pid in pallet_ids:
            try:
                pallet = Pallet.objects.get(id=pid, account=account)
            except Pallet.DoesNotExist:
                continue  # skip pallets not belonging to this account
            if pallet.status != 'In Stock':
                continue  # skip already dispatched/reserved pallets
            DispatchItem.objects.create(dispatch_note=dispatch, pallet=pallet, qty=1)
            pallet.status = 'Reserved'
            pallet.save(update_fields=['status'])

        # Link space allocations
        for sid, qty_str in zip(space_ids, space_qtys):
            try:
                qty = int(qty_str)
            except (ValueError, TypeError):
                qty = 1
            if qty > 0:
                alloc = get_object_or_404(SpaceAllocation, id=sid, account=account, status='Active')
                DispatchItem.objects.create(dispatch_note=dispatch, space_allocation=alloc, qty=qty)

        messages.success(request, f"Dispatch note {dispatch_num} submitted. Pending WH confirmation.")
        return redirect('/dispatch/')

    # Data for the form
    pallets = Pallet.objects.filter(
        account=account, status='In Stock'
    ).select_related('material').order_by('material__name', 'bin_location')

    spaces = SpaceAllocation.objects.filter(
        account=account, status='Active'
    ).select_related('material')

    return render(request, 'dispatch/create.html', {
        'pallets': pallets,
        'spaces':  spaces,
    })


@login_required
def dispatch_detail(request, pk):
    """Dispatch note detail view."""
    dispatch = get_object_or_404(DispatchNote, pk=pk)
    return render(request, 'dispatch/detail.html', {'dispatch': dispatch})


@login_required
def dispatch_confirm(request, pk):
    """
    WH staff confirms the dispatch:
    - Marks pallets as Dispatched
    - Marks space allocations as Released (if applicable)
    - Generates gate pass
    - Emails outbound service note to customer
    """
    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Only warehouse staff can confirm dispatches.")
        return redirect('/dispatch/')

    dispatch = get_object_or_404(DispatchNote, pk=pk)

    # Update pallet statuses
    for item in dispatch.items.filter(pallet__isnull=False).select_related('pallet'):
        item.pallet.status = 'Dispatched'
        item.pallet.save(update_fields=['status'])

    # Update space allocations
    for item in dispatch.items.filter(space_allocation__isnull=False).select_related('space_allocation'):
        item.space_allocation.status = 'Released'
        item.space_allocation.save(update_fields=['status'])

    # Confirm dispatch and generate gate pass
    dispatch.confirm_dispatch()

    # Auto email outbound service note
    _auto_service_note_dispatch(dispatch)

    messages.success(
        request,
        f"Dispatch {dispatch.dispatch_number} confirmed. Gate Pass: {dispatch.gate_pass_number}"
    )
    return redirect('/dispatch/')


@login_required
def dispatch_print(request, pk):
    """Print-ready dispatch note with driver signature lines."""
    dispatch = get_object_or_404(DispatchNote, pk=pk)
    return render(request, 'dispatch/print.html', {'dispatch': dispatch})


def _auto_service_note_dispatch(dispatch):
    """Auto-create outbound service note and email customer after dispatch confirmed."""
    from billing.models import ServiceNote
    from django.contrib.contenttypes.models import ContentType
    from django.core.mail import send_mail
    from django.conf import settings
    import uuid

    account = dispatch.account
    pricing = account.get_active_pricing()
    if not pricing:
        return

    pallet_count = dispatch.items.filter(pallet__isnull=False).count()
    if pallet_count == 0:
        return

    fee    = float(pricing.pallet_outbound_fee)
    amount = fee * pallet_count

    ct   = ContentType.objects.get_for_model(DispatchNote)
    note = ServiceNote.objects.create(
        reference    = 'SN-' + str(uuid.uuid4())[:10].upper(),
        account      = account,
        content_type = ct,
        object_id    = dispatch.pk,
        note_type    = 'Sending',
        line_items   = [{
            'description': 'Outbound Handling – Pallets',
            'qty':         pallet_count,
            'unit_price':  str(fee),
            'amount':      str(amount),
        }],
        total      = amount,
        email_sent = True,
        sent_at    = timezone.now(),
    )

    main_user = account.users.filter(is_main_user=True).first()
    if main_user:
        send_mail(
            subject        = f'[WMS] Dispatch Confirmed – {dispatch.dispatch_number}',
            message        = (
                f"Dear {main_user.get_full_name()},\n\n"
                f"Your dispatch has been confirmed and goods have left the warehouse.\n\n"
                f"Dispatch No:  {dispatch.dispatch_number}\n"
                f"Gate Pass:    {dispatch.gate_pass_number}\n"
                f"Driver:       {dispatch.driver_name}\n"
                f"Vehicle:      {dispatch.vehicle_plate}\n"
                f"Pallets Out:  {pallet_count}\n"
                f"Dispatched:   {dispatch.dispatched_at.strftime('%d %b %Y %H:%M')}\n\n"
                f"Service Note: {note.reference}  |  Outbound Handling: {amount}\n\n"
                f"WMS Warehouse"
            ),
            from_email     = settings.DEFAULT_FROM_EMAIL,
            recipient_list = [main_user.email],
            fail_silently  = True,
        )
