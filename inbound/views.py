from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
import uuid
from .models import InboundRequest, InboundRequestItem
from materials.models import Material

@login_required
def inbound_list(request):
    from django.core.paginator import Paginator
    from django.db.models import Q
    if request.user.account:
        qs = InboundRequest.objects.filter(account=request.user.account)
    else:
        qs = InboundRequest.objects.all()

    q      = request.GET.get('q', '')
    status = request.GET.get('status', '')
    if q:
        qs = qs.filter(Q(reference__icontains=q) | Q(account__company_name__icontains=q))
    if status:
        qs = qs.filter(status=status)

    qs        = qs.select_related('account').prefetch_related('items').order_by('-created_at')
    paginator = Paginator(qs, 15)
    page      = paginator.get_page(request.GET.get('page'))
    return render(request, 'inbound/list.html', {
        'inbound_requests': page, 'q': q, 'status': status,
        'status_choices': ['Draft','Submitted','Approved','Rejected','Received']
    })

@login_required
def inbound_create(request):
    if request.method == 'POST':
        ref = 'INB-' + timezone.now().strftime('%Y%m%d') + '-' + str(uuid.uuid4())[:6].upper()
        inbound = InboundRequest.objects.create(
            reference             = ref,
            account               = request.user.account,
            created_by            = request.user,
            expected_arrival_date = request.POST['expected_arrival_date'],
            notes                 = request.POST.get('notes', ''),
            status                = 'Submitted',
        )
        # Add items
        material_ids = request.POST.getlist('material_id')
        qtys         = request.POST.getlist('expected_qty')
        for mid, qty in zip(material_ids, qtys):
            if mid and qty:
                InboundRequestItem.objects.create(
                    inbound_request=inbound, material_id=mid, expected_qty=int(qty)
                )
        # Auto-approve if enabled
        if request.user.account.auto_inbound_approval:
            inbound.approve(request.user, auto=True)
            messages.success(request, f"Inbound request {ref} submitted and auto-approved.")
        else:
            messages.success(request, f"Inbound request {ref} submitted for WH approval.")
        return redirect('/inbound/')
    materials = Material.objects.filter(account=request.user.account, is_active=True)
    return render(request, 'inbound/create.html', {'materials': materials})

@login_required
def inbound_detail(request, pk):
    inbound = get_object_or_404(InboundRequest, pk=pk)
    return render(request, 'inbound/detail.html', {'inbound': inbound})
