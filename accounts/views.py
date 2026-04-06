"""
Accounts Views
==============
Login, logout, registration, account approval, sub-user management, dashboard.
"""
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.utils import timezone
from .models import Account, User


# ─────────────────────────────────────────────────────────────────────────────
# AUTH
# ─────────────────────────────────────────────────────────────────────────────

def login_view(request):
    """Show login page and handle form submit."""
    if request.user.is_authenticated:
        return redirect('/dashboard/')

    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '')

        # Allow login with email OR username
        if '@' in username:
            try:
                user_obj = User.objects.get(email=username)
                username = user_obj.username
            except User.DoesNotExist:
                pass

        user = authenticate(request, username=username, password=password)

        if user:
            # Block inactive customer accounts
            if user.account and not user.account.is_active() and not user.is_staff:
                messages.error(
                    request,
                    f"Your account is currently <strong>{user.account.status}</strong>. "
                    f"Please wait for admin approval."
                )
                return render(request, 'login.html', {'has_error': True})

            login(request, user)
            return redirect('/dashboard/')
        else:
            return render(request, 'login.html', {'has_error': True})

    return render(request, 'login.html')


def logout_view(request):
    logout(request)
    return redirect('/accounts/login/')


def register_view(request):
    """New company registration — creates account with Pending status."""
    if request.method == 'POST':
        data = {
            'company_name':   request.POST.get('company_name', '').strip(),
            'account_type':   request.POST.get('account_type', ''),
            'trade_license':  request.POST.get('trade_license', '').strip(),
            'tax_number':     request.POST.get('tax_number', '').strip(),
            'address':        request.POST.get('address', '').strip(),
            'contact_person': request.POST.get('contact_person', '').strip(),
            'contact_email':  request.POST.get('contact_email', '').strip().lower(),
            'contact_phone':  request.POST.get('contact_phone', '').strip(),
        }
        password  = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')

        # Validation
        errors = []
        if password != password2:
            errors.append("Passwords do not match.")
        if len(password) < 8:
            errors.append("Password must be at least 8 characters.")
        if Account.objects.filter(trade_license=data['trade_license']).exists():
            errors.append("This trade license is already registered.")
        if User.objects.filter(email=data['contact_email']).exists():
            errors.append("This email address is already in use.")
        if not data['company_name']:
            errors.append("Company name is required.")

        if errors:
            for e in errors:
                messages.error(request, e)
            return render(request, 'accounts/register.html', {
                'data':          data,
                'account_types': Account.Type.choices,
            })

        # Create account (Pending)
        account = Account.objects.create(**data, status=Account.Status.PENDING)

        # Create main user
        User.objects.create_user(
            username            = data['contact_email'],
            email               = data['contact_email'],
            password            = password,
            first_name          = data['contact_person'].split()[0],
            last_name           = ' '.join(data['contact_person'].split()[1:]) or '',
            account             = account,
            is_main_user        = True,
            can_manage_products = True,
            can_create_inbound  = True,
            can_create_dispatch = True,
            can_view_billing    = True,
        )

        messages.success(request, "Registration submitted successfully! Your account is pending warehouse approval.")
        return redirect('/accounts/login/')

    return render(request, 'accounts/register.html', {
        'data':          {},
        'account_types': Account.Type.choices,
    })


# ─────────────────────────────────────────────────────────────────────────────
# DASHBOARD
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def dashboard_view(request):
    """Main dashboard — stats adapt based on user role."""
    from warehouse.models import Pallet, GRN
    from inbound.models import InboundRequest
    from dispatch.models import DispatchNote
    from billing.models import Invoice

    user = request.user

    if user.is_staff or user.is_wh_staff:
        # ── Warehouse / Admin view ──
        stats = {
            'accounts':          Account.objects.filter(status='Active').count(),
            'pending_approvals': Account.objects.filter(status='Pending').count(),
            'pallets_in_stock':  Pallet.objects.filter(status='In Stock').count(),
            'pending_inbound':   InboundRequest.objects.filter(status='Submitted').count(),
            'pending_dispatch':  DispatchNote.objects.filter(status='Pending').count(),
            'unpaid_invoices':   Invoice.objects.filter(status='Issued').count(),
        }
        recent_grns      = GRN.objects.select_related('account').order_by('-created_at')[:5]
        recent_invoices  = Invoice.objects.select_related('account').order_by('-created_at')[:5]
        pending_inbounds = (InboundRequest.objects
                            .filter(status='Submitted')
                            .select_related('account')
                            .prefetch_related('items')
                            .order_by('expected_arrival_date')[:8])
    else:
        # ── Customer view — only their own data ──
        acc = user.account
        stats = {
            'accounts':          0,
            'pending_approvals': 0,
            'pallets_in_stock':  Pallet.objects.filter(account=acc, status='In Stock').count(),
            'pending_inbound':   InboundRequest.objects.filter(account=acc, status='Submitted').count(),
            'pending_dispatch':  DispatchNote.objects.filter(account=acc, status='Pending').count(),
            'unpaid_invoices':   Invoice.objects.filter(account=acc, status='Issued').count(),
        }
        recent_grns      = GRN.objects.filter(account=acc).select_related('account').order_by('-created_at')[:5]
        recent_invoices  = Invoice.objects.filter(account=acc).select_related('account').order_by('-created_at')[:5]
        pending_inbounds = (InboundRequest.objects
                            .filter(account=acc, status__in=['Draft','Submitted','Approved'])
                            .prefetch_related('items')
                            .order_by('-created_at')[:8])

    # Chart data: last 6 months invoice totals
    from billing.models import Invoice
    from django.utils import timezone
    import datetime, json

    now          = timezone.now().date()
    chart_months = []
    chart_totals = []
    for i in range(5, -1, -1):
        # Go back i months
        month_date = (now.replace(day=1) - datetime.timedelta(days=i*28)).replace(day=1)
        label      = month_date.strftime('%b %Y')
        qs_filter  = Invoice.objects.filter(
            period_start__year  = month_date.year,
            period_start__month = month_date.month,
        )
        if request.user.account:
            qs_filter = qs_filter.filter(account=request.user.account)
        total = float(qs_filter.aggregate(t=__import__('django.db.models', fromlist=['Sum']).Sum('total'))['t'] or 0)
        chart_months.append(label)
        chart_totals.append(total)

    # Extra pallet breakdown stats
    from warehouse.models import Pallet
    if request.user.account:
        pallet_qs = Pallet.objects.filter(account=request.user.account)
    else:
        pallet_qs = Pallet.objects.all()
    stats['pallets_dispatched'] = pallet_qs.filter(status='Dispatched').count()
    stats['pallets_reserved']   = pallet_qs.filter(status='Reserved').count()

    return render(request, 'dashboard.html', {
        'stats':            stats,
        'recent_grns':      recent_grns,
        'recent_invoices':  recent_invoices,
        'pending_inbounds': pending_inbounds,
        'chart_months':     json.dumps(chart_months),
        'chart_totals':     json.dumps(chart_totals),
    })


# ─────────────────────────────────────────────────────────────────────────────
# ACCOUNT MANAGEMENT (Admin)
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def account_list_view(request):
    """Admin: list and manage all company accounts."""
    if not request.user.is_staff:
        messages.error(request, "Admin access required.")
        return redirect('/dashboard/')

    accounts = Account.objects.all().select_related('approved_by').order_by('-created_at')
    return render(request, 'accounts/list.html', {'accounts': accounts})


@login_required
def account_approve_view(request, pk):
    if not request.user.is_staff:
        return redirect('/dashboard/')
    account = get_object_or_404(Account, pk=pk)
    account.approve(request.user)
    messages.success(request, f"✅ {account.company_name} has been approved and is now active.")
    return redirect('/accounts/manage/')


@login_required
def account_reject_view(request, pk):
    if not request.user.is_staff:
        return redirect('/dashboard/')
    account = get_object_or_404(Account, pk=pk)
    account.reject(request.user)
    messages.warning(request, f"❌ {account.company_name} has been rejected.")
    return redirect('/accounts/manage/')


# ─────────────────────────────────────────────────────────────────────────────
# SUB-USER MANAGEMENT (Main customer user)
# ─────────────────────────────────────────────────────────────────────────────

@login_required
def subuser_list(request):
    """Main user manages sub-users under their account."""
    if not request.user.is_main_user:
        messages.error(request, "Only the main account user can manage sub-users.")
        return redirect('/dashboard/')

    sub_users = User.objects.filter(
        account      = request.user.account,
        is_main_user = False,
    )
    return render(request, 'accounts/subusers.html', {'sub_users': sub_users})


@login_required
def subuser_create(request):
    """Create a new sub-user with specific permissions."""
    if not request.user.is_main_user:
        messages.error(request, "Only the main account user can add sub-users.")
        return redirect('/dashboard/')

    if request.method == 'POST':
        email     = request.POST.get('email', '').strip().lower()
        password  = request.POST.get('password', '')
        password2 = request.POST.get('password2', '')
        name      = request.POST.get('name', '').strip()

        if password != password2:
            messages.error(request, "Passwords do not match.")
            return redirect('/accounts/sub-users/create/')

        if User.objects.filter(email=email).exists():
            messages.error(request, "This email is already in use.")
            return redirect('/accounts/sub-users/create/')

        parts = name.split(' ', 1)
        user  = User.objects.create_user(
            username            = email,
            email               = email,
            password            = password,
            first_name          = parts[0],
            last_name           = parts[1] if len(parts) > 1 else '',
            account             = request.user.account,
            is_main_user        = False,
            can_manage_products = bool(request.POST.get('can_manage_products')),
            can_create_inbound  = bool(request.POST.get('can_create_inbound')),
            can_create_dispatch = bool(request.POST.get('can_create_dispatch')),
            can_view_billing    = bool(request.POST.get('can_view_billing')),
        )
        messages.success(request, f"Sub-user '{user.get_full_name()}' created successfully.")
        return redirect('/accounts/sub-users/')

    return render(request, 'accounts/subuser_create.html', {
        'permissions': [
            ('can_manage_products', 'Manage Products',  'Add, edit, and view materials',       'bi-archive-fill',        '#27ae60'),
            ('can_create_inbound',  'Inbound Requests', 'Submit inbound delivery requests',    'bi-arrow-down-circle-fill','#1a6bbf'),
            ('can_create_dispatch', 'Dispatch Notes',   'Create dispatch and release goods',   'bi-arrow-up-circle-fill', '#805ad5'),
            ('can_view_billing',    'View Billing',     'Access invoices and service notes',   'bi-receipt-cutoff',       '#e67e22'),
        ],
    })


@login_required
def subuser_delete(request, pk):
    """Delete a sub-user."""
    if not request.user.is_main_user:
        return redirect('/dashboard/')

    user = get_object_or_404(User, pk=pk, account=request.user.account, is_main_user=False)
    name = user.get_full_name() or user.username
    user.delete()
    messages.success(request, f"Sub-user '{name}' removed.")
    return redirect('/accounts/sub-users/')


@login_required
def profile_view(request):
    """User profile — shows account info and allows password change."""
    return render(request, 'accounts/profile.html', {'user': request.user})


@login_required
def change_password(request):
    """Change the logged-in user's password."""
    from django.contrib.auth import update_session_auth_hash

    if request.method == 'POST':
        current  = request.POST.get('current_password')
        new_pw   = request.POST.get('new_password')
        confirm  = request.POST.get('confirm_password')

        if not request.user.check_password(current):
            messages.error(request, "Current password is incorrect.")
            return redirect('/accounts/profile/')

        if new_pw != confirm:
            messages.error(request, "New passwords do not match.")
            return redirect('/accounts/profile/')

        if len(new_pw) < 8:
            messages.error(request, "Password must be at least 8 characters.")
            return redirect('/accounts/profile/')

        request.user.set_password(new_pw)
        request.user.save()
        # Keep the user logged in after password change
        update_session_auth_hash(request, request.user)
        messages.success(request, "Password changed successfully.")
        return redirect('/accounts/profile/')

    return redirect('/accounts/profile/')
