"""
Billing Views
=============
Invoices, service notes, pricing agreements, extra service charges.
"""
import datetime
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from .models import Invoice, ServiceNote, PricingAgreement, ExtraService, ServiceCharge
from accounts.models import Account


# ─── Invoices ────────────────────────────────────────────────

@login_required
def invoice_list(request):
    if request.user.account:
        invoices = Invoice.objects.filter(account=request.user.account)
    else:
        invoices = Invoice.objects.all()
    return render(request, 'billing/invoice_list.html', {
        'invoices': invoices.select_related('account').order_by('-period_start')
    })


@login_required
def invoice_detail(request, pk):
    invoice = get_object_or_404(Invoice, pk=pk)
    return render(request, 'billing/invoice_detail.html', {'invoice': invoice})


@login_required
def generate_invoice(request):
    """Admin manually generates invoice for a specific account + month."""
    if not request.user.is_staff:
        messages.error(request, "Admin access required.")
        return redirect('/billing/invoices/')

    if request.method == 'POST':
        account_id   = request.POST.get('account_id')
        period_str   = request.POST.get('period')   # format: YYYY-MM

        try:
            year, month  = map(int, period_str.split('-'))
            period_start = datetime.date(year, month, 1)
            if month == 12:
                period_end = datetime.date(year, 12, 31)
            else:
                period_end = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)

            account = Account.objects.get(pk=account_id)
            from .services import BillingService
            invoice = BillingService().generate_monthly_invoice(account, period_start, period_end)
            messages.success(request, f"Invoice {invoice.invoice_number} generated. Total: {invoice.total}")
            return redirect(f'/billing/invoices/{invoice.id}/')

        except ValueError as e:
            messages.error(request, str(e))
        except Exception as e:
            messages.error(request, f"Error: {e}")

    accounts = Account.objects.filter(status='Active').order_by('company_name')
    return render(request, 'billing/generate_invoice.html', {'accounts': accounts})


# ─── Service Notes ────────────────────────────────────────────

@login_required
def service_notes(request):
    if request.user.account:
        notes = ServiceNote.objects.filter(account=request.user.account)
    else:
        notes = ServiceNote.objects.all()
    return render(request, 'billing/service_notes.html', {
        'notes': notes.select_related('account').order_by('-created_at')
    })


# ─── Pricing Agreements ───────────────────────────────────────

@login_required
def pricing_list(request):
    """Admin: list all pricing agreements."""
    if not request.user.is_staff:
        messages.error(request, "Admin access required.")
        return redirect('/dashboard/')

    agreements = PricingAgreement.objects.select_related('account').order_by('-created_at')
    accounts   = Account.objects.filter(status='Active').order_by('company_name')
    return render(request, 'billing/pricing_list.html', {
        'agreements': agreements,
        'accounts':   accounts,
    })


@login_required
def pricing_create(request, account_id):
    """Admin creates a new pricing agreement for an account."""
    if not request.user.is_staff:
        return redirect('/dashboard/')

    account = get_object_or_404(Account, pk=account_id)

    if request.method == 'POST':
        try:
            # Deactivate all existing agreements for this account
            PricingAgreement.objects.filter(account=account).update(is_active=False)

            import uuid
            agreement = PricingAgreement.objects.create(
                account             = account,
                reference           = f"PRC-{account.id}-{timezone.now().strftime('%Y%m%d%H%M')}",
                effective_from      = request.POST['effective_from'],
                effective_to        = request.POST.get('effective_to') or None,
                pallet_storage_rate = request.POST['pallet_storage_rate'],
                space_storage_rate  = request.POST['space_storage_rate'],
                pallet_inbound_fee  = request.POST['pallet_inbound_fee'],
                pallet_outbound_fee = request.POST['pallet_outbound_fee'],
                vat_percentage      = request.POST.get('vat_percentage', 15),
                is_active           = True,
                created_by          = request.user,
                approved_by         = request.user,
                approved_at         = timezone.now(),
            )

            # Handle agreement document upload
            if request.FILES.get('agreement_file'):
                agreement.agreement_file = request.FILES['agreement_file']
                agreement.save(update_fields=['agreement_file'])

            messages.success(request, f"Pricing agreement {agreement.reference} created and activated.")
        except Exception as e:
            messages.error(request, f"Error creating agreement: {e}")

        return redirect('/billing/pricing/')

    return render(request, 'billing/pricing_create.html', {'account': account})


@login_required
def pricing_activate(request, pk):
    """Activate a specific pricing agreement."""
    if not request.user.is_staff:
        return redirect('/dashboard/')

    agreement = get_object_or_404(PricingAgreement, pk=pk)
    agreement.activate(request.user)
    messages.success(request, f"Agreement {agreement.reference} is now active.")
    return redirect('/billing/pricing/')


# ─── Extra Service Charges ────────────────────────────────────

@login_required
def add_service_charge(request):
    """WH staff adds an extra charge to a GRN or dispatch note."""
    if not (request.user.is_wh_staff or request.user.is_staff):
        messages.error(request, "Warehouse staff access required.")
        return redirect('/dashboard/')

    if request.method == 'POST':
        from django.contrib.contenttypes.models import ContentType
        from warehouse.models import GRN
        from dispatch.models import DispatchNote

        chargeable_type = request.POST.get('chargeable_type')
        chargeable_id   = request.POST.get('chargeable_id')
        service_id      = request.POST.get('extra_service_id')
        unit_price      = request.POST.get('unit_price')
        qty             = request.POST.get('qty', 1)
        notes           = request.POST.get('notes', '')

        # Resolve the object being charged
        model_map = {'grn': GRN, 'dispatch': DispatchNote}
        model     = model_map.get(chargeable_type)

        if not model:
            messages.error(request, "Invalid chargeable type.")
            return redirect('/billing/extra-charges/')

        chargeable   = get_object_or_404(model, pk=chargeable_id)
        content_type = ContentType.objects.get_for_model(model)

        charge = ServiceCharge.objects.create(
            account       = chargeable.account,
            content_type  = content_type,
            object_id     = chargeable.id,
            extra_service = get_object_or_404(ExtraService, pk=service_id),
            unit_price    = unit_price,
            qty           = qty,
            notes         = notes,
            added_by      = request.user,
        )

        messages.success(
            request,
            f"Service charge added: {charge.extra_service.name} × {charge.qty} = {charge.total}"
        )
        # Redirect back to the GRN or dispatch
        if chargeable_type == 'grn':
            return redirect(f'/warehouse/grns/{chargeable_id}/')
        return redirect(f'/dispatch/{chargeable_id}/')

    # GET: Show the form
    from warehouse.models import GRN
    from dispatch.models import DispatchNote
    grns       = GRN.objects.filter(status='Completed').select_related('account').order_by('-created_at')[:50]
    dispatches = DispatchNote.objects.filter(status__in=['Pending','Dispatched']).select_related('account').order_by('-created_at')[:50]
    services   = ExtraService.objects.filter(is_active=True)

    return render(request, 'billing/service_charge.html', {
        'grns':       grns,
        'dispatches': dispatches,
        'services':   services,
    })


@login_required
def invoice_pdf(request, pk):
    """
    Generate a PDF version of the invoice.
    Uses Django's HttpResponse with PDF content type.
    ReportLab draws the full 19-column billing report.
    """
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from django.http import HttpResponse
    import io

    invoice  = get_object_or_404(Invoice, pk=pk)
    lines    = list(invoice.lines.all())

    # --- Build PDF in memory ---
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize   = landscape(A4),
        leftMargin = 10*mm, rightMargin = 10*mm,
        topMargin  = 12*mm, bottomMargin= 12*mm,
    )

    styles   = getSampleStyleSheet()
    elements = []

    # Title
    title_style = ParagraphStyle('title', fontSize=14, fontName='Helvetica-Bold', spaceAfter=4)
    sub_style   = ParagraphStyle('sub',   fontSize=9,  fontName='Helvetica',      spaceAfter=8, textColor=colors.grey)

    elements.append(Paragraph(f"INVOICE — {invoice.invoice_number}", title_style))
    elements.append(Paragraph(
        f"Account: {invoice.account.company_name}  |  "
        f"Period: {invoice.period_start.strftime('%d %b %Y')} – {invoice.period_end.strftime('%d %b %Y')}  |  "
        f"Issue Date: {invoice.issue_date.strftime('%d %b %Y')}  |  "
        f"Due: {invoice.due_date.strftime('%d %b %Y')}  |  Status: {invoice.status}",
        sub_style
    ))

    # Table headers — 19 columns matching the billing report
    headers = [
        'DATE','DELIVERY','ITEM CODE','DESCRIPTION','LOT NO',
        'TTL\nPALLETS','DATE IN','DATE OUT','#DAYS',
        'DAYS×\nPALLETS','RATE','TOTAL','TTL\nVAT',
        'HND\nIN','HND\nOUT','TTL\nHND','HND\nVAT','TOTAL','REMARKS'
    ]

    def fmt(val, decimals=2):
        try:
            return f"{float(val):.{decimals}f}" if val else '0.00'
        except:
            return str(val or '')

    data = [headers]
    for ln in lines:
        data.append([
            ln.line_date.strftime('%Y/%m/%d')   if ln.line_date  else '',
            ln.delivery_no  or '',
            ln.item_code    or '',
            ln.description  or '',
            ln.lot_no       or '',
            str(ln.total_pallets),
            ln.date_in.strftime('%Y-%m-%d')     if ln.date_in    else '',
            ln.date_out.strftime('%Y-%m-%d')    if ln.date_out   else '',
            str(ln.num_days),
            fmt(ln.total_days_pallets),
            fmt(ln.rate, 4),
            fmt(ln.total_storage),
            fmt(ln.total_vat),
            fmt(ln.handling_in),
            fmt(ln.handling_out),
            fmt(ln.total_handling),
            fmt(ln.handling_vat),
            fmt(ln.line_total),
            ln.remarks or '',
        ])

    # Totals row
    data.append([
        '','','','','','','','','','','',
        fmt(invoice.subtotal),'',
        '','','','',
        fmt(invoice.total),
        '',
    ])

    col_widths = [
        18,18,22,48,22,14,18,18,10,16,14,16,12,12,12,14,12,16,24
    ]
    col_widths = [w*mm for w in col_widths]

    table = Table(data, colWidths=col_widths, repeatRows=1)
    table.setStyle(TableStyle([
        # Header
        ('BACKGROUND',  (0,0), (-1,0), colors.HexColor('#0f4c81')),
        ('TEXTCOLOR',   (0,0), (-1,0), colors.white),
        ('FONTNAME',    (0,0), (-1,0), 'Helvetica-Bold'),
        ('FONTSIZE',    (0,0), (-1,0), 7),
        ('ALIGN',       (0,0), (-1,0), 'CENTER'),
        ('VALIGN',      (0,0), (-1,0), 'MIDDLE'),
        ('ROWBACKGROUND',(0,0),(-1,0), colors.HexColor('#0f4c81')),

        # Data rows
        ('FONTNAME',    (0,1), (-1,-2), 'Helvetica'),
        ('FONTSIZE',    (0,1), (-1,-2), 7),
        ('ALIGN',       (5,1), (-2,-2), 'RIGHT'),  # numbers right-aligned
        ('VALIGN',      (0,1), (-1,-1), 'MIDDLE'),
        ('ROWBACKGROUNDS',(0,1),(-1,-2),[colors.white, colors.HexColor('#f8fafc')]),

        # Totals row
        ('BACKGROUND',  (0,-1), (-1,-1), colors.HexColor('#e8ecf0')),
        ('FONTNAME',    (0,-1), (-1,-1), 'Helvetica-Bold'),
        ('FONTSIZE',    (0,-1), (-1,-1), 7),
        ('ALIGN',       (0,-1), (-1,-1), 'RIGHT'),

        # Grid
        ('GRID',        (0,0),  (-1,-1), 0.3, colors.HexColor('#d0d7de')),
        ('LINEABOVE',   (0,-1), (-1,-1), 1.0, colors.HexColor('#0f4c81')),

        # Padding
        ('TOPPADDING',  (0,0),  (-1,-1), 3),
        ('BOTTOMPADDING',(0,0), (-1,-1), 3),
        ('LEFTPADDING', (0,0),  (-1,-1), 3),
        ('RIGHTPADDING',(0,0),  (-1,-1), 3),
    ]))

    elements.append(table)
    elements.append(Spacer(1, 8*mm))

    # Summary paragraph
    summary_style = ParagraphStyle('summ', fontSize=9, fontName='Helvetica', rightIndent=0)
    elements.append(Paragraph(
        f"<b>Subtotal:</b> {fmt(invoice.subtotal)}  |  "
        f"<b>VAT ({invoice.vat_percentage}%):</b> {fmt(invoice.vat_amount)}  |  "
        f"<b>TOTAL DUE: {fmt(invoice.total)}</b>",
        summary_style
    ))

    doc.build(elements)
    buf.seek(0)

    response = HttpResponse(buf, content_type='application/pdf')
    response['Content-Disposition'] = f'attachment; filename="{invoice.invoice_number}.pdf"'
    return response


@login_required
def generate_invoice_ui(request):
    """
    Admin UI to manually trigger monthly invoice generation
    for one account or all active accounts.
    """
    from accounts.models import Account
    from .services import BillingService
    import datetime

    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/dashboard/')

    if request.method == 'POST':
        year       = int(request.POST['year'])
        month      = int(request.POST['month'])
        account_id = request.POST.get('account_id', 'all')

        period_start = datetime.date(year, month, 1)
        if month == 12:
            period_end = datetime.date(year, 12, 31)
        else:
            period_end = datetime.date(year, month + 1, 1) - datetime.timedelta(days=1)

        svc       = BillingService()
        generated = []
        errors    = []

        accounts = (
            Account.objects.filter(pk=account_id, status='Active')
            if account_id != 'all'
            else Account.objects.filter(status='Active')
        )

        for acc in accounts:
            try:
                inv = svc.generate_monthly_invoice(acc, period_start, period_end)
                generated.append(f"{acc.company_name} → {inv.invoice_number} (Total: {inv.total})")
            except ValueError as e:
                errors.append(f"{acc.company_name}: {e}")
            except Exception as e:
                errors.append(f"{acc.company_name}: Unexpected error — {e}")

        for msg in generated:
            messages.success(request, f"✓ {msg}")
        for msg in errors:
            messages.warning(request, f"⚠ {msg}")

        return redirect('/billing/invoices/generate/')

    accounts = Account.objects.filter(status='Active').order_by('company_name')
    now      = timezone.now()
    # Default to last month
    if now.month == 1:
        default_year, default_month = now.year - 1, 12
    else:
        default_year, default_month = now.year, now.month - 1

    return render(request, 'billing/generate_invoice.html', {
        'accounts':      accounts,
        'default_year':  default_year,
        'default_month': default_month,
        'years':         range(now.year - 2, now.year + 1),
        'months':        [
            (1,'January'),(2,'February'),(3,'March'),(4,'April'),
            (5,'May'),(6,'June'),(7,'July'),(8,'August'),
            (9,'September'),(10,'October'),(11,'November'),(12,'December'),
        ],
    })


@login_required
def extra_charges_list(request):
    """
    List all extra service charges across all GRNs.
    WH staff can also add a new charge from this page.
    """
    from billing.models import ServiceCharge
    from accounts.models import Account

    qs = ServiceCharge.objects.select_related(
        'extra_service', 'account', 'added_by'
    ).order_by('-created_at')

    # Filter by account if customer
    if request.user.account:
        qs = qs.filter(account=request.user.account)

    # Filter by account (admin/staff search)
    account_id = request.GET.get('account_id', '')
    if account_id and not request.user.account:
        qs = qs.filter(account_id=account_id)

    from django.core.paginator import Paginator
    paginator = Paginator(qs, 20)
    page      = paginator.get_page(request.GET.get('page'))

    accounts = Account.objects.filter(status='Active') if not request.user.account else None

    return render(request, 'billing/extra_charges.html', {
        'charges':    page,
        'accounts':   accounts,
        'account_id': account_id,
    })


@login_required
def invoice_delete(request, pk):
    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/billing/invoices/')
    invoice = get_object_or_404(Invoice, pk=pk)
    invoice.delete()
    messages.success(request, f"Invoice {invoice.invoice_number} deleted.")
    return redirect('/billing/invoices/')

@login_required
def invoice_mark_paid(request, pk):
    if not request.user.is_staff:
        messages.error(request, "Access denied.")
        return redirect('/billing/invoices/')
    invoice = get_object_or_404(Invoice, pk=pk)
    print(invoice)
    invoice.status = 'Paid'
    invoice.paid_at = timezone.now()
    invoice.save(update_fields=['status', 'paid_at'])
    messages.success(request, f"{invoice.invoice_number} marked as Paid.")
    return redirect(f'/billing/invoices/{invoice.id}/')