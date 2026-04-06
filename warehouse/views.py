"""
Warehouse Views
===============
GRN creation, pallet management, bin location assignment, inbound approvals,
extra service charges, and barcode printing.
"""
import uuid
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from django.core.paginator import Paginator
from django.db.models import Q
from .models import GRN, GRNItem, Pallet, PalletTagValue, SpaceAllocation
from materials.models import PalletTagDefinition
from inbound.models import InboundRequest


# ─────────────────────────────────────────────────────────────
# INBOUND APPROVAL
# ─────────────────────────────────────────────────────────────

@login_required
def inbound_approvals(request):
    """WH staff: all submitted inbound requests awaiting approval."""
    pending = InboundRequest.objects.filter(
        status='Submitted'
    ).select_related('account').prefetch_related('items__material').order_by('expected_arrival_date')
    return render(request, 'warehouse/approvals.html', {'pending': pending})


@login_required
def approve_inbound(request, pk):
    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')
    inbound = get_object_or_404(InboundRequest, pk=pk)
    inbound.approve(request.user)
    messages.success(request, f"Request {inbound.reference} approved.")
    return redirect('/warehouse/inbound-approvals/')


@login_required
def reject_inbound(request, pk):
    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')
    inbound = get_object_or_404(InboundRequest, pk=pk)
    inbound.reject(request.user)
    messages.warning(request, f"Request {inbound.reference} rejected.")
    return redirect('/warehouse/inbound-approvals/')


# ─────────────────────────────────────────────────────────────
# GRN
# ─────────────────────────────────────────────────────────────

@login_required
def grn_list(request):
    """List GRNs with search and pagination."""
    qs = GRN.objects.filter(account=request.user.account) if request.user.account else GRN.objects.all()
    q  = request.GET.get('q', '')
    if q:
        qs = qs.filter(
            Q(grn_number__icontains=q) | Q(gate_pass_number__icontains=q) |
            Q(driver_name__icontains=q) | Q(vehicle_plate__icontains=q)
        )
    qs        = qs.select_related('account').prefetch_related('items').order_by('-created_at')
    paginator = Paginator(qs, 15)
    page      = paginator.get_page(request.GET.get('page'))
    return render(request, 'warehouse/grn_list.html', {'grns': page, 'q': q})


@login_required
def grn_create(request, inbound_pk):
    """
    WH staff creates a GRN for an approved inbound request.
    - For Pallet type: creates one Pallet record per unit + collects tag values
    - For Space type: creates a SpaceAllocation record
    - After completion: auto-emails receiving service note to customer
    """
    inbound = get_object_or_404(InboundRequest, pk=inbound_pk)

    if inbound.status != 'Approved':
        messages.error(request, "This inbound request is not approved yet.")
        return redirect('/warehouse/grns/')

    if hasattr(inbound, 'grn'):
        messages.error(request, "A GRN already exists for this inbound request.")
        return redirect(f'/warehouse/grns/{inbound.grn.id}/')

    # Pre-load tag definitions for all pallet materials in this inbound
    item_tags = {}
    for item in inbound.items.select_related('material').prefetch_related('material__pallet_tags'):
        if item.material.is_pallet():
            item_tags[item.id] = list(item.material.pallet_tags.order_by('tag_number'))

    if request.method == 'POST':
        today_count = GRN.objects.filter(created_at__date=timezone.now().date()).count()
        grn_num = f"GRN-{timezone.now().strftime('%Y%m%d')}-{str(today_count + 1).zfill(4)}"

        grn = GRN.objects.create(
            grn_number       = grn_num,
            inbound_request  = inbound,
            account          = inbound.account,
            created_by       = request.user,
            gate_pass_number = request.POST['gate_pass_number'],
            driver_name      = request.POST['driver_name'],
            driver_id_number = request.POST.get('driver_id_number', ''),
            vehicle_plate    = request.POST['vehicle_plate'],
            seal_number      = request.POST.get('seal_number', ''),
            remarks          = request.POST.get('remarks', ''),
        )

        total_pallets = 0

        for item in inbound.items.select_related('material').prefetch_related('material__pallet_tags'):
            received_qty = int(request.POST.get(f'received_qty_{item.id}', item.expected_qty))
            condition    = request.POST.get(f'condition_{item.id}', 'Good')

            grn_item = GRNItem.objects.create(
                grn=grn, material=item.material,
                received_qty=received_qty, condition=condition,
            )

            if item.material.is_pallet():
                tags = item_tags.get(item.id, [])

                for pallet_idx in range(received_qty):
                    # Generate unique barcode
                    barcode = Pallet.generate_barcode(inbound.account.id)
                    while Pallet.objects.filter(barcode=barcode).exists():
                        barcode = Pallet.generate_barcode(inbound.account.id)

                    pallet = Pallet.objects.create(
                        barcode=barcode, grn_item=grn_item,
                        material=item.material, account=inbound.account,
                        status='In Stock',
                    )
                    total_pallets += 1

                    # Save tag values for this pallet
                    # Form field name: tag_{item_id}_{tag_number}_{pallet_index}
                    for tag_def in tags:
                        field_name = f'tag_{item.id}_{tag_def.tag_number}_{pallet_idx}'
                        value      = request.POST.get(field_name, '').strip()

                        # Tag 1 (mandatory) fallback to a shared field if individual not provided
                        if not value and tag_def.tag_number == 1:
                            value = request.POST.get(f'tag_{item.id}_{tag_def.tag_number}_shared', '').strip()

                        if value:
                            PalletTagValue.objects.create(
                                pallet         = pallet,
                                tag_definition = tag_def,
                                value          = value,
                            )

            elif item.material.is_space():
                SpaceAllocation.objects.create(
                    account=inbound.account, material=item.material,
                    grn_item=grn_item, qty=received_qty,
                )

        grn.complete()
        inbound.status = 'Received'
        inbound.save(update_fields=['status'])

        # Auto service note + email
        _auto_service_note_receiving(grn)

        messages.success(
            request,
            f"GRN {grn_num} completed. {total_pallets} pallet(s) with barcodes generated. Customer notified."
        )
        return redirect(f'/warehouse/grns/{grn.id}/')

    return render(request, 'warehouse/grn_create.html', {
        'inbound':   inbound,
        'item_tags': item_tags,   # {item_id: [PalletTagDefinition, ...]}
    })


@login_required
def grn_detail(request, pk):
    """GRN detail: pallets with barcodes, tag values, bin locations, service charges."""
    from billing.models import ServiceCharge
    from django.contrib.contenttypes.models import ContentType

    grn       = get_object_or_404(GRN, pk=pk)
    grn_items = grn.items.prefetch_related(
        'pallets__tag_values__tag_definition',
        'pallets__grn_item__material__pallet_tags'
    ).select_related('material')
    total_pallets = sum(i.pallets.count() for i in grn_items)

    ct      = ContentType.objects.get_for_model(GRN)
    charges = ServiceCharge.objects.filter(
        content_type=ct, object_id=grn.pk
    ).select_related('extra_service', 'added_by')

    return render(request, 'warehouse/grn_detail.html', {
        'grn':           grn,
        'grn_items':     grn_items,
        'total_pallets': total_pallets,
        'charges':       charges,
    })


@login_required
def barcode_print(request, pk):
    """Print-ready barcode sheet for all pallets in a GRN."""
    grn     = get_object_or_404(GRN, pk=pk)
    pallets = Pallet.objects.filter(
        grn_item__grn=grn
    ).select_related('material', 'account').prefetch_related('tag_values__tag_definition')
    return render(request, 'warehouse/barcode_print.html', {'grn': grn, 'pallets': pallets})


# ─────────────────────────────────────────────────────────────
# PALLETS
# ─────────────────────────────────────────────────────────────

@login_required
def pallet_list(request):
    """Pallet inventory with search, status filter tabs, and pagination."""
    base_qs = Pallet.objects.filter(account=request.user.account) if request.user.account else Pallet.objects.all()
    qs      = base_qs

    q      = request.GET.get('q', '')
    status = request.GET.get('status', '')

    if q:
        qs = qs.filter(
            Q(barcode__icontains=q) | Q(material__name__icontains=q) | Q(bin_location__icontains=q)
        )
    if status:
        qs = qs.filter(status=status)

    qs        = qs.select_related('account', 'material').order_by('-created_at')
    paginator = Paginator(qs, 20)
    page      = paginator.get_page(request.GET.get('page'))

    counts = {
        'all':        base_qs.count(),
        'in_stock':   base_qs.filter(status='In Stock').count(),
        'dispatched': base_qs.filter(status='Dispatched').count(),
        'reserved':   base_qs.filter(status='Reserved').count(),
    }

    return render(request, 'warehouse/pallets.html', {
        'pallets': page, 'q': q, 'status': status, 'counts': counts,
    })


@login_required
def update_bin_location(request, pk):
    """WH staff assigns a bin location to a pallet."""
    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Only warehouse staff can assign bin locations.")
        return redirect('/warehouse/pallets/')
    pallet  = get_object_or_404(Pallet, pk=pk)
    bin_loc = request.POST.get('bin_location', '').strip()
    if bin_loc:
        pallet.bin_location = bin_loc
        pallet.save(update_fields=['bin_location'])
        messages.success(request, f"Bin '{bin_loc}' set for {pallet.barcode}.")
    else:
        messages.error(request, "Please enter a valid bin location.")
    return redirect(request.META.get('HTTP_REFERER', '/warehouse/pallets/'))


# ─────────────────────────────────────────────────────────────
# EXTRA SERVICE CHARGES
# ─────────────────────────────────────────────────────────────

@login_required
def add_service_charge(request, grn_pk):
    """WH staff adds an extra service charge (container offload, labor, etc.) to a GRN."""
    from billing.models import ExtraService, ServiceCharge
    from django.contrib.contenttypes.models import ContentType

    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Access denied.")
        return redirect('/warehouse/grns/')

    grn = get_object_or_404(GRN, pk=grn_pk)

    if request.method == 'POST':
        service = get_object_or_404(ExtraService, pk=request.POST.get('extra_service_id'))
        ct      = ContentType.objects.get_for_model(GRN)

        charge = ServiceCharge.objects.create(
            account       = grn.account,
            content_type  = ct,
            object_id     = grn.pk,
            extra_service = service,
            unit_price    = request.POST.get('unit_price'),
            qty           = int(request.POST.get('qty', 1)),
            notes         = request.POST.get('notes', ''),
            added_by      = request.user,
        )
        _create_service_note(grn, charge, 'Extra Service', grn.account)
        messages.success(
            request,
            f"'{service.name}' × {charge.qty} = {charge.total} added. Customer notified."
        )
        return redirect(f'/warehouse/grns/{grn.pk}/')

    from billing.models import ExtraService
    extra_services = ExtraService.objects.filter(is_active=True)
    pricing        = grn.account.get_active_pricing()
    service_prices = {}
    if pricing:
        for sp in pricing.service_prices.all():
            service_prices[sp.service_code] = sp.unit_price

    return render(request, 'warehouse/add_service_charge.html', {
        'grn': grn, 'extra_services': extra_services, 'service_prices': service_prices,
    })


# ─────────────────────────────────────────────────────────────
# HELPERS (auto service notes + email)
# ─────────────────────────────────────────────────────────────

def _auto_service_note_receiving(grn):
    """Auto-create receiving service note + email customer after GRN is completed."""
    from billing.models import ServiceNote
    from django.contrib.contenttypes.models import ContentType
    from django.core.mail import send_mail
    from django.conf import settings
    import uuid

    pricing = grn.account.get_active_pricing()
    lines   = []
    total   = 0

    for item in grn.items.select_related('material'):
        if item.material.is_pallet() and pricing:
            fee    = float(pricing.pallet_inbound_fee)
            amount = fee * item.received_qty
            total += amount
            lines.append({
                'description': f"Inbound Handling – {item.material.name}",
                'qty':         item.received_qty,
                'unit_price':  str(fee),
                'amount':      str(amount),
            })

    ct   = ContentType.objects.get_for_model(GRN)
    note = ServiceNote.objects.create(
        reference    = 'SN-' + str(uuid.uuid4())[:10].upper(),
        account      = grn.account,
        content_type = ct,
        object_id    = grn.pk,
        note_type    = 'Receiving',
        line_items   = lines,
        total        = total,
        email_sent   = True,
        sent_at      = timezone.now(),
    )

    main_user = grn.account.users.filter(is_main_user=True).first()
    if main_user:
        total_units = sum(i.received_qty for i in grn.items.all())
        send_mail(
            subject        = f'[WMS] Goods Received – {grn.grn_number}',
            message        = (
                f"Dear {main_user.get_full_name()},\n\n"
                f"Your shipment has been received and processed.\n\n"
                f"GRN Number:     {grn.grn_number}\n"
                f"Gate Pass:      {grn.gate_pass_number}\n"
                f"Driver:         {grn.driver_name}\n"
                f"Vehicle:        {grn.vehicle_plate}\n"
                f"Units Received: {total_units}\n"
                f"Received At:    {grn.received_at.strftime('%d %b %Y %H:%M')}\n\n"
                f"Service Note: {note.reference}  |  Amount: {total}\n\n"
                f"This charge will be included in your next monthly invoice.\n\n"
                f"WMS Warehouse"
            ),
            from_email     = settings.DEFAULT_FROM_EMAIL,
            recipient_list = [main_user.email],
            fail_silently  = True,
        )
    return note


def _create_service_note(related_obj, charge, note_type, account):
    """Create a service note for an extra charge and email the customer."""
    from billing.models import ServiceNote
    from django.contrib.contenttypes.models import ContentType
    from django.core.mail import send_mail
    from django.conf import settings
    import uuid

    ct   = ContentType.objects.get_for_model(related_obj)
    note = ServiceNote.objects.create(
        reference    = 'SN-' + str(uuid.uuid4())[:10].upper(),
        account      = account,
        content_type = ct,
        object_id    = related_obj.pk,
        note_type    = note_type,
        line_items   = [{
            'description': charge.extra_service.name,
            'qty':         charge.qty,
            'unit_price':  str(charge.unit_price),
            'amount':      str(charge.total),
        }],
        total      = charge.total,
        email_sent = True,
        sent_at    = timezone.now(),
    )

    main_user = account.users.filter(is_main_user=True).first()
    if main_user:
        send_mail(
            subject        = f'[WMS] Service Note {note.reference} – {note_type}',
            message        = (
                f"Dear {main_user.get_full_name()},\n\n"
                f"A service note has been issued for your account.\n\n"
                f"Reference: {note.reference}\n"
                f"Type:      {note_type}\n"
                f"Service:   {charge.extra_service.name}\n"
                f"Qty:       {charge.qty} × {charge.unit_price} = {charge.total}\n\n"
                f"This will appear in your next monthly invoice.\n\n"
                f"WMS Warehouse"
            ),
            from_email     = settings.DEFAULT_FROM_EMAIL,
            recipient_list = [main_user.email],
            fail_silently  = True,
        )
    return note
