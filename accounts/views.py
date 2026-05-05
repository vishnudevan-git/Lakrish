from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import login, logout, authenticate
from django.contrib.auth.decorators import login_required
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.utils import timezone
from .forms import CustomerRegisterForm
from .models import User, PasswordResetRequest

ROLE_LABELS = {
    'admin': ('Admin Panel', 'bi-speedometer2', 'danger'),
    'supplier': ('Supplier Portal', 'bi-shop', 'warning'),
    'stockist': ('Stockist Portal', 'bi-boxes', 'primary'),
    'distributor': ('Distributor Portal', 'bi-truck', 'info'),
    'customer': ('Shop', 'bi-bag', 'success'),
    'design': ('Design Panel', 'bi-palette', 'secondary'),
}


def _get_active_role(request, user):
    session_role = request.session.get('active_role')
    allowed = user.get_roles_list()
    if session_role and session_role in allowed:
        return session_role
    return user.role


def _redirect_by_active_role(role):
    if role == 'admin':
        return redirect('admin_panel:dashboard')
    elif role == 'supplier':
        return redirect('suppliers:dashboard')
    elif role == 'stockist':
        return redirect('stockist:dashboard')
    elif role == 'distributor':
        return redirect('distributors:dashboard')
    elif role == 'design':
        return redirect('design:dashboard')
    else:
        return redirect('products:home')


def _merge_and_redirect(request, user):
    active_role = _get_active_role(request, user)
    if active_role == 'customer':
        from cart.session_cart import merge_guest_cart_to_user
        merge_guest_cart_to_user(request, user)
    return _redirect_by_active_role(active_role)


def login_view(request):
    if request.user.is_authenticated:
        return _merge_and_redirect(request, request.user)
    
    # Handle "register" confirmation from prompt
    if request.GET.get('action') == 'register':
        identifier = request.session.get('new_identifier', '')
        if identifier:
            request.session['register_identifier'] = identifier
            request.session.pop('new_identifier', None)
            return redirect('accounts:register')
        return redirect('accounts:login')
    
    show_register_prompt = False
    prompt_identifier = ''
    
    if request.method == 'POST':
        identifier = request.POST.get('identifier', '').strip()
        
        from accounts.utils import is_valid_login_identifier
        if not identifier or not is_valid_login_identifier(identifier):
            messages.error(request, 'Please enter a valid 10-digit mobile number or email ID.')
            return redirect('accounts:login')
        
        # Check if user exists by username, email, or phone
        user_exists = User.objects.filter(username__iexact=identifier).exists() or \
                      User.objects.filter(email__iexact=identifier).exists() or \
                      User.objects.filter(phone=identifier).exists()
                      
        if user_exists:
            request.session['login_identifier'] = identifier
            return redirect('accounts:login_password')
        else:
            request.session['new_identifier'] = identifier
            show_register_prompt = True
            prompt_identifier = identifier
            
    return render(request, 'accounts/login.html', {
        'show_register_prompt': show_register_prompt,
        'prompt_identifier': prompt_identifier,
    })


def login_password(request):
    if request.user.is_authenticated:
        return _merge_and_redirect(request, request.user)
    
    identifier = request.session.get('login_identifier')
    if not identifier:
        return redirect('accounts:login')
        
    if request.method == 'POST':
        password = request.POST.get('password', '').strip()
        user = authenticate(request, username=identifier, password=password)
        if user:
            login(request, user)
            request.session.pop('login_identifier', None)
            roles = user.get_roles_list()
            if len(roles) > 1:
                request.session.pop('active_role', None)  # clear stale role
                return redirect('accounts:pick_role')
            request.session['active_role'] = user.role
            return _merge_and_redirect(request, user)
        messages.error(request, 'Invalid password.')
        
    return render(request, 'accounts/login_password.html', {'identifier': identifier})


def register_prompt(request):
    if request.user.is_authenticated:
        return _merge_and_redirect(request, request.user)
        
    identifier = request.session.get('register_identifier')
    if not identifier:
        return redirect('accounts:login')
        
    if request.method == 'POST':
        return redirect('accounts:register')
        
    return render(request, 'accounts/register_prompt.html', {'identifier': identifier})


@login_required
def pick_role(request):
    user = request.user
    roles = user.get_roles_list()
    if len(roles) <= 1:
        request.session['active_role'] = user.role
        return _merge_and_redirect(request, user)
    role_info = [(r, ROLE_LABELS.get(r, (r.title(), 'bi-person', 'secondary'))) for r in roles]
    return render(request, 'accounts/pick_role.html', {'role_info': role_info})


@login_required
@login_required
@require_POST
def switch_role(request):
    role = request.POST.get('role')
    user = request.user
    allowed = user.get_roles_list()
    if role and role in allowed:
        request.session['active_role'] = role
        if role == 'customer':
            from cart.session_cart import merge_guest_cart_to_user
            merge_guest_cart_to_user(request, user)
        return _redirect_by_active_role(role)
    messages.error(request, 'Invalid role.')
    return redirect('accounts:pick_role')


def logout_view(request):
    logout(request)
    request.session.pop('active_role', None)
    return redirect('accounts:login')


def forgot_password(request):
    """User submits mobile or email — creates a reset request for admin/distributor."""
    if request.method == 'POST':
        identifier = request.POST.get('identifier', '').strip()
        user = None
        if identifier:
            try:
                user = User.objects.get(phone=identifier)
            except User.DoesNotExist:
                pass
            if user is None:
                try:
                    user = User.objects.get(email__iexact=identifier)
                except (User.DoesNotExist, User.MultipleObjectsReturned):
                    user = User.objects.filter(email__iexact=identifier).first()

        if user:
            if not PasswordResetRequest.objects.filter(user=user, status='pending').exists():
                PasswordResetRequest.objects.create(user=user)
        # Always show same message — don't reveal if account exists
        messages.success(
            request,
            'Your request has been submitted. Your admin or distributor will reset your password shortly.'
        )
        return redirect('accounts:login')
    return render(request, 'accounts/forgot_password.html')


def register_customer(request):
    invite_code = request.GET.get('ref') or request.session.get('distributor_invite')
    initial_data = {'invite_code': invite_code}
    
    identifier = request.session.get('register_identifier')
    if identifier:
        initial_data['username'] = identifier
        if '@' in identifier:
            initial_data['email'] = identifier
        else:
            initial_data['phone'] = identifier

    form = CustomerRegisterForm(request.POST or None, initial=initial_data)

    if request.method == 'POST' and form.is_valid():
        user = form.save(commit=False)
        code = form.cleaned_data.get('invite_code', '').strip()
        if code:
            from distributors.models import Distributor
            from django.db.models import Q
            try:
                # Allow finding distributor by invite_code, their registered phone, or user account phone/username
                dist = Distributor.objects.filter(
                    Q(invite_code__iexact=code) | 
                    Q(phone=code) | 
                    Q(user__phone=code) | 
                    Q(user__username=code),
                    status='active'
                ).first()
                if dist:
                    user.distributor = dist
                    request.session['distributor_id'] = dist.pk
            except Exception:
                pass
        elif request.session.get('distributor_id'):
            from distributors.models import Distributor
            try:
                user.distributor = Distributor.objects.get(pk=request.session['distributor_id'])
            except Distributor.DoesNotExist:
                pass
        user.roles = 'customer'
        user.save()
        login(request, user, backend='accounts.backends.CaseInsensitiveBackend')
        request.session['active_role'] = 'customer'
        request.session.pop('register_identifier', None)
        # Give welcome bonus if distributor has it enabled
        if user.distributor:
            try:
                from distributors.rewards import give_welcome_bonus
                give_welcome_bonus(user, user.distributor)
            except Exception:
                pass
        messages.success(request, 'Welcome to LaKrish Mart!')
        return _merge_and_redirect(request, user)

    return render(request, 'accounts/register_customer.html', {'form': form})


@login_required
@login_required
def profile(request):
    if request.method == 'POST':
        user = request.user
        user.first_name = request.POST.get('first_name', '').strip()
        user.last_name = request.POST.get('last_name', '').strip()
        user.email = request.POST.get('email', '').strip()
        user.phone = request.POST.get('phone', '').strip()
        user.save()
        messages.success(request, 'Profile updated successfully.')
        return redirect('accounts:profile')
    return render(request, 'accounts/profile.html')


def redirect_by_role(user):
    if user.role == 'admin' or user.is_superuser:
        return redirect('admin_panel:dashboard')
    elif user.role == 'supplier':
        return redirect('suppliers:dashboard')
    elif user.role == 'distributor':
        return redirect('distributors:dashboard')
    else:
        return redirect('products:home')


@login_required
@login_required
def save_preferences(request):
    """Save language and dark mode preference to user profile."""
    if request.method == 'POST':
        lang = request.POST.get('language', '').strip()
        dark = request.POST.get('dark_mode') == '1'
        user = request.user
        if lang:
            user.preferred_language = lang
            from django.utils.translation import activate
            activate(lang)
            request.session['_language'] = lang
        user.dark_mode = dark
        user.save(update_fields=['preferred_language', 'dark_mode'])
    return redirect(request.POST.get('next', '/'))


@login_required
@login_required
def toggle_dark_mode(request):
    """Quick toggle dark mode via GET."""
    user = request.user
    user.dark_mode = not user.dark_mode
    user.save(update_fields=['dark_mode'])
    return redirect(request.META.get('HTTP_REFERER', '/'))


@login_required
@login_required
def manage_addresses(request):
    from .models import CustomerAddress
    addresses = CustomerAddress.objects.filter(user=request.user)
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        phone = request.POST.get('phone', '').strip()
        door_number = request.POST.get('door_number', '').strip()
        street_details = request.POST.get('street_details', '').strip()
        locality = request.POST.get('locality', '').strip()
        city = request.POST.get('city', '').strip()
        pincode = request.POST.get('pincode', '').strip()

        if not all([name, phone, door_number, street_details, locality, city, pincode]):
            messages.error(request, "Name, phone, door number, street, locality, city, and pincode are required.")
            return render(request, 'accounts/addresses.html', {'addresses': addresses})

        CustomerAddress.objects.create(
            user=request.user,
            label=request.POST.get('label', 'Home'),
            name=name,
            phone=phone,
            door_number=door_number,
            street_details=street_details,
            locality=locality,
            post_office=request.POST.get('post_office', '').strip(),
            taluk=request.POST.get('taluk', '').strip(),
            city=city,
            district=request.POST.get('district', '').strip(),
            state=request.POST.get('state', '').strip(),
            pincode=pincode,
            google_map_link=request.POST.get('google_map_link', '').strip(),
            is_default=True if not addresses.exists() else False
        )
        messages.success(request, "Address added successfully.")
        return redirect('accounts:addresses')
    return render(request, 'accounts/addresses.html', {'addresses': addresses})


@login_required
@login_required
@require_POST
def delete_address(request, pk):
    from .models import CustomerAddress
    get_object_or_404(CustomerAddress, pk=pk, user=request.user).delete()
    messages.success(request, "Address deleted.")
    return redirect('accounts:addresses')



@login_required
def my_rewards(request):
    """Customer views their reward points balance and history."""
    from distributors.reward_models import RewardPoints, RewardTransaction
    distributor = getattr(request.user, 'distributor', None)
    reward_data = None
    transactions = []
    if distributor:
        try:
            rp = RewardPoints.objects.get(customer=request.user, distributor=distributor)
            transactions = rp.transactions.order_by('-created_at')[:20]
            reward_data = rp
        except RewardPoints.DoesNotExist:
            pass
    return render(request, 'accounts/my_rewards.html', {
        'reward_data': reward_data,
        'transactions': transactions,
        'distributor': distributor,
    })
