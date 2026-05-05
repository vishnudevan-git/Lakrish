from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.utils import timezone
from django.db.models import Sum, Count, Q
from accounts.models import User
from suppliers.models import Supplier
from products.models import Product, Category, ProductVariant
from orders.models import Order
from payments.models import Payment, Commission, CommissionRule
from distributors.models import Distributor, DistributorProduct, DistributorVariantPrice


def admin_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        allowed = request.user.get_roles_list()
        if 'admin' not in allowed and not request.user.is_superuser:
            return redirect('accounts:login')
        request.session['active_role'] = 'admin'
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


# ── Dashboard ────────────────────────────────────────────────────────────────

@admin_required
def dashboard(request):
    total_orders = Order.objects.count()
    pending_orders = Order.objects.filter(status='pending').count()
    total_revenue = Payment.objects.filter(status='paid').aggregate(t=Sum('amount'))['t'] or 0
    total_suppliers = Supplier.objects.filter(status='approved').count()
    pending_products = Product.objects.filter(status='pending').count()
    total_distributors = Distributor.objects.filter(status='active').count()
    recent_orders = Order.objects.select_related('customer', 'distributor').order_by('-created_at')[:10]
    from support.models import Ticket as SupportTicket
    pending_support_count = SupportTicket.objects.filter(status='open').count()
    return render(request, 'admin_panel/dashboard.html', {
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'total_revenue': total_revenue,
        'total_suppliers': total_suppliers,
        'pending_products': pending_products,
        'total_distributors': total_distributors,
        'recent_orders': recent_orders,
        'pending_support_count': pending_support_count,
    })


# ── Supplier Management ───────────────────────────────────────────────────────

@admin_required
def supplier_list(request):
    sort = request.GET.get('sort', 'company_name')
    status_filter = request.GET.get('status', 'approved')
    search = request.GET.get('q', '').strip()
    SORT_MAP = {
        'name': 'company_name', '-name': '-company_name',
        'category': 'category', '-category': '-category',
        'status': 'status', '-status': '-status',
        'commission': 'commission_rate', '-commission': '-commission_rate',
    }
    order_by = SORT_MAP.get(sort, 'company_name')
    suppliers = Supplier.objects.select_related('user').filter(user__is_deleted=False).order_by(order_by)
    if status_filter and status_filter != 'all':
        suppliers = suppliers.filter(status=status_filter)
    if search:
        suppliers = suppliers.filter(
            company_name__icontains=search
        ) | Supplier.objects.select_related('user').filter(
            user__username__icontains=search, user__is_deleted=False
        ).order_by(order_by)
        if status_filter and status_filter != 'all':
            suppliers = suppliers.filter(status=status_filter)

    active_count = Supplier.objects.filter(status='approved', user__is_deleted=False).count()
    suspended_count = Supplier.objects.filter(status='suspended', user__is_deleted=False).count()

    return render(request, 'admin_panel/supplier_list.html', {
        'suppliers': suppliers,
        'sort': sort,
        'status_filter': status_filter,
        'active_count': active_count,
        'suspended_count': suspended_count,
        'search': search,
    })


@admin_required
def supplier_create(request):
    """Admin manually creates a supplier account."""
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        phone = request.POST.get('phone', '').strip()
        company_name = request.POST.get('company_name', '').strip()
        category = request.POST.get('category', 'other')
        commission_rate = request.POST.get('commission_rate', '10')

        if not username or not password or not company_name:
            messages.error(request, 'Username, password and company name are required.')
            return render(request, 'admin_panel/supplier_create.html', {
                'category_choices': Supplier.CATEGORY_CHOICES,
                'post': request.POST,
            })

        from accounts.utils import is_valid_username
        if not is_valid_username(username):
            messages.error(request, 'Username must be a valid mobile number or email ID.')
            return render(request, 'admin_panel/supplier_create.html', {
                'category_choices': Supplier.CATEGORY_CHOICES,
                'post': request.POST,
            })

        if User.objects.filter(username=username).exists():
            messages.error(request, f'Username "{username}" already exists.')
            return render(request, 'admin_panel/supplier_create.html', {
                'category_choices': Supplier.CATEGORY_CHOICES,
                'post': request.POST,
            })

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            first_name=first_name,
            role='supplier',
            phone=phone,
        )
        Supplier.objects.create(
            user=user,
            company_name=company_name,
            category=category,
            status='approved',
            commission_rate=commission_rate,
        )
        messages.success(request, f'Supplier "{company_name}" created and approved.')
        return redirect('admin_panel:supplier_list')

    return render(request, 'admin_panel/supplier_create.html', {
        'category_choices': Supplier.CATEGORY_CHOICES,
    })


@admin_required
def supplier_detail(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    products = Product.objects.filter(supplier=supplier, is_deleted=False).prefetch_related('variants')
    return render(request, 'admin_panel/supplier_detail.html', {'supplier': supplier, 'products': products})


@admin_required
def supplier_suspend(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    supplier.status = 'suspended'
    supplier.save()
    messages.warning(request, f'{supplier.company_name} suspended.')
    return redirect('admin_panel:supplier_list')


@admin_required
def supplier_activate(request, pk):
    supplier = get_object_or_404(Supplier, pk=pk)
    supplier.status = 'approved'
    supplier.save()
    messages.success(request, f'{supplier.company_name} activated.')
    return redirect('admin_panel:supplier_list')


# ── Commission Rules ──────────────────────────────────────────────────────────

@admin_required
def commission_rules(request):
    rules = CommissionRule.objects.select_related('supplier', 'product').order_by('rule_type')
    suppliers = Supplier.objects.filter(status='approved')
    products = Product.objects.filter(status='approved').select_related('supplier')
    return render(request, 'admin_panel/commission_rules.html', {
        'rules': rules,
        'suppliers': suppliers,
        'products': products,
        'type_choices': CommissionRule.TYPE_CHOICES,
    })


@admin_required
def commission_rule_add(request):
    if request.method == 'POST':
        rule_type = request.POST.get('rule_type')
        supplier_id = request.POST.get('supplier') or None
        product_id = request.POST.get('product') or None
        rate = request.POST.get('rate') or 0
        fixed_amount = request.POST.get('fixed_amount') or 0

        CommissionRule.objects.create(
            rule_type=rule_type,
            supplier_id=supplier_id,
            product_id=product_id,
            rate=rate,
            fixed_amount=fixed_amount,
        )
        messages.success(request, 'Commission rule added.')
    return redirect('admin_panel:commission_rules')


@admin_required
def commission_rule_delete(request, pk):
    rule = get_object_or_404(CommissionRule, pk=pk)
    rule.delete()
    messages.success(request, 'Rule deleted.')
    return redirect('admin_panel:commission_rules')


@admin_required
def commission_rule_toggle(request, pk):
    rule = get_object_or_404(CommissionRule, pk=pk)
    rule.is_active = not rule.is_active
    rule.save()
    return redirect('admin_panel:commission_rules')


# ── Stock Adjustment ──────────────────────────────────────────────────────────

@admin_required
def stock_adjust(request):
    """Admin can view stock for any variant (read-only)."""
    supplier_id = request.GET.get('supplier')
    suppliers = Supplier.objects.filter(status='approved')
    variants = ProductVariant.objects.select_related('product__supplier')
    if supplier_id:
        variants = variants.filter(product__supplier_id=supplier_id)
    variants = variants.order_by('product__supplier__company_name', 'product__name', 'selling_price')

    # Admin role should not be able to update stock
    can_edit = request.user.role != 'admin'
    
    if request.method == 'POST' and can_edit:
        for key, val in request.POST.items():
            if key.startswith('stock_'):
                try:
                    vid = int(key.split('_')[1])
                    new_stock = int(val)
                    if new_stock >= 0:
                        ProductVariant.objects.filter(pk=vid).update(stock=new_stock)
                except (ValueError, IndexError):
                    pass
        messages.success(request, 'Stock updated.')
        return redirect(request.get_full_path())

    return render(request, 'admin_panel/stock_adjust.html', {
        'variants': variants,
        'suppliers': suppliers,
        'selected_supplier': supplier_id,
        'can_edit': can_edit,
    })


# ── Marketplace / Shop (Admin View) ──────────────────────────────────────────

@admin_required
def marketplace(request):
    """View-only shop for admin to see approved products and their supplier prices."""
    products = Product.objects.filter(is_deleted=False, status='approved').select_related('supplier', 'category').prefetch_related('variants')
    
    # Filter logic
    search = request.GET.get('q', '').strip()
    category_id = request.GET.get('category', '')
    if search:
        products = products.filter(name__icontains=search)
    if category_id:
        products = products.filter(category_id=category_id)
        
    categories = Category.objects.all()
    
    return render(request, 'admin_panel/marketplace.html', {
        'products': products,
        'categories': categories,
        'search': search,
        'category_filter': category_id,
    })


# ── Product Management ────────────────────────────────────────────────────────

@admin_required
def product_list(request):
    show_deleted = request.GET.get('deleted') == '1'
    sort = request.GET.get('sort', 'name')
    search = request.GET.get('q', '').strip()
    status_filter = request.GET.get('status', '')
    supplier_filter = request.GET.get('supplier', '')
    category_filter = request.GET.get('category', '')

    SORT_MAP = {
        'name': 'name', '-name': '-name',
        'supplier': 'supplier__company_name', '-supplier': '-supplier__company_name',
        'category': 'category__name', '-category': '-category__name',
        'status': 'status', '-status': '-status',
        'created': 'created_at', '-created': '-created_at',
    }
    order_by = SORT_MAP.get(sort, 'name')
    products = Product.objects.select_related('supplier', 'category').prefetch_related('variants')
    if show_deleted:
        products = products.filter(is_deleted=True)
    else:
        products = products.filter(is_deleted=False)
    if search:
        products = products.filter(name__icontains=search)
    if status_filter:
        products = products.filter(status=status_filter)
    if supplier_filter:
        products = products.filter(supplier_id=supplier_filter)
    if category_filter:
        products = products.filter(category_id=category_filter)
    products = products.order_by(order_by)
    deleted_count = Product.objects.filter(is_deleted=True).count()
    pending_count = Product.objects.filter(status='pending', is_deleted=False).count()
    return render(request, 'admin_panel/product_list.html', {
        'products': products,
        'show_deleted': show_deleted,
        'deleted_count': deleted_count,
        'pending_count': pending_count,
        'sort': sort,
        'search': search,
        'status_filter': status_filter,
        'supplier_filter': supplier_filter,
        'category_filter': category_filter,
        'suppliers': Supplier.objects.filter(status='approved').order_by('company_name'),
        'categories': Category.objects.all().order_by('name'),
        'status_choices': Product.STATUS_CHOICES,
    })


@admin_required
def product_restore(request, pk):
    product = get_object_or_404(Product, pk=pk, is_deleted=True)
    product.restore()
    messages.success(request, f'"{product.name}" restored.')
    return redirect('admin_panel:product_list')


@admin_required
def product_approve(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.status = 'approved'

    supplier_user = product.supplier.user
    supplier_is_distributor = 'distributor' in supplier_user.get_roles_list()
    has_own_distributor = False
    if supplier_is_distributor:
        try:
            own_dist = supplier_user.distributor_profile
            has_own_distributor = True
            product.charges_confirmed = True
        except Exception:
            pass

    product.save()

    # Auto-list for the supplier's own distributor profile
    if has_own_distributor:
        try:
            _auto_list_product_for_single_distributor(product, own_dist)
        except Exception:
            pass

    # Only auto-list for OTHER distributors if this supplier does NOT have their own store
    # (if they have their own store, admin must explicitly choose to share with others)
    auto_listed = 0
    if not has_own_distributor:
        auto_listed = _auto_list_product_for_distributors(product)

    msg = f'"{product.name}" approved.'
    if has_own_distributor:
        msg += ' Listed in supplier\'s own distributor store only.'
    if auto_listed:
        msg += f' Auto-listed for {auto_listed} other distributor(s).'
    messages.success(request, msg)
    return redirect('admin_panel:product_list')


def _auto_list_product_for_single_distributor(product, dist):
    """Auto-list a product for a specific distributor using their margin settings."""
    from decimal import Decimal
    import re
    mode = dist.auto_list_margin_mode
    rate = dist.auto_list_margin_value

    dp, _ = DistributorProduct.objects.get_or_create(
        distributor=dist, product=product,
        defaults={'is_listed': True, 'margin_mode': mode, 'margin_percent': rate}
    )
    dp.is_listed = True
    dp.save()

    for variant in product.variants.filter(is_active=True):
        base_price = variant.selling_price
        if mode == 'per_unit' and variant.unit_grams:
            label = variant.label.strip().lower()
            m = re.match(r'^([\d.]+)\s*(kg|g|ml|l)?$', label)
            if m:
                num = float(m.group(1))
                unit = m.group(2) or 'g'
                weight_kg = num if unit in ('kg', 'l') else num / 1000
            else:
                weight_kg = 1.0
            markup = float(rate) * weight_kg
            sell = base_price + Decimal(str(round(markup, 2)))
        else:
            sell = base_price * (1 + rate / 100)

        if product.show_mrp and variant.mrp:
            sell = min(sell, variant.mrp)
        sell = max(sell, base_price)

        DistributorVariantPrice.objects.update_or_create(
            distributor=dist, variant=variant,
            defaults={
                'base_price': base_price,
                'selling_price': sell,
                'is_active': True,
                'price_stale': False,
            }
        )


def _auto_list_product_for_distributors(product):
    """Auto-list a newly approved product for all distributors with auto_list enabled."""
    from decimal import Decimal
    import re
    count = 0
    for dist in Distributor.objects.filter(status='active', auto_list_new_products=True):
        mode = dist.auto_list_margin_mode
        rate = dist.auto_list_margin_value

        dp, _ = DistributorProduct.objects.get_or_create(
            distributor=dist, product=product,
            defaults={'is_listed': True, 'margin_mode': mode, 'margin_percent': rate}
        )
        dp.is_listed = True
        dp.margin_mode = mode
        dp.margin_percent = rate
        dp.save()

        for variant in product.variants.filter(is_active=True):
            base_price = variant.selling_price
            # Calculate selling price based on margin mode
            if mode == 'per_unit' and variant.unit_grams:
                label = variant.label.strip().lower()
                m = re.match(r'^([\d.]+)\s*(kg|g|ml|l)?$', label)
                if m:
                    num = float(m.group(1))
                    unit = m.group(2) or 'g'
                    weight_kg = num if unit in ('kg', 'l') else num / 1000
                else:
                    weight_kg = 1.0
                markup = float(rate) / 2 if weight_kg < 1 else float(rate) * weight_kg
                sell = base_price + Decimal(str(markup))
            else:
                sell = base_price * (1 + rate / 100)

            if product.show_mrp and variant.mrp:
                sell = min(sell, variant.mrp)
            sell = max(sell, base_price)

            DistributorVariantPrice.objects.update_or_create(
                distributor=dist, variant=variant,
                defaults={
                    'base_price': base_price,
                    'selling_price': sell,
                    'is_active': True,
                    'price_stale': False,
                }
            )
        count += 1
    return count


@admin_required
def product_reject(request, pk):
    product = get_object_or_404(Product, pk=pk)
    product.status = 'rejected'
    product.save()
    messages.warning(request, f'"{product.name}" rejected.')
    return redirect('admin_panel:product_list')


@admin_required
def product_delete(request, pk):
    product = get_object_or_404(Product, pk=pk, is_deleted=False)
    product.soft_delete()
    messages.success(request, f'"{product.name}" deleted.')
    return redirect('admin_panel:product_list')


# ── Order Management (Read-Only — Admin does not manage orders) ───────────────

@admin_required
def order_list(request):
    """Admin can view all orders for reporting purposes only."""
    sort = request.GET.get('sort', '-created_at')
    status_filter = request.GET.get('status', '')
    SORT_MAP = {
        'id': 'id', '-id': '-id',
        'total': 'total_amount', '-total': '-total_amount',
        'status': 'status', '-status': '-status',
        'date': 'created_at', '-date': '-created_at',
        'customer': 'customer__username', '-customer': '-customer__username',
    }
    order_by = SORT_MAP.get(sort, '-created_at')
    orders = Order.objects.select_related('customer', 'distributor').prefetch_related('items').order_by(order_by)
    if status_filter:
        orders = orders.filter(status=status_filter)
    return render(request, 'admin_panel/order_list.html', {
        'orders': orders,
        'sort': sort,
        'status_filter': status_filter,
        'status_choices': Order.STATUS_CHOICES,
        'readonly': True,
    })


@admin_required
def order_detail(request, pk):
    """Admin can view order details for reporting purposes only."""
    order = get_object_or_404(Order, pk=pk)
    return render(request, 'admin_panel/order_detail.html', {'order': order, 'readonly': True})


@admin_required
def update_order_status(request, pk):
    """Admin updates order status."""
    order = get_object_or_404(Order, pk=pk)
    if request.method == 'POST':
        new_status = request.POST.get('status', '').strip()
        valid_statuses = [s[0] for s in order.STATUS_CHOICES]
        if new_status in valid_statuses:
            order.status = new_status
            order.save(update_fields=['status'])
            messages.success(request, f'Order #{order.pk} status updated to {new_status}.')
        else:
            messages.error(request, 'Invalid status.')
    return redirect('admin_panel:order_detail', pk=pk)


# ── Category Management ───────────────────────────────────────────────────────

@admin_required
def category_list(request):
    categories = Category.objects.all()
    return render(request, 'admin_panel/category_list.html', {'categories': categories})


@admin_required
def category_add(request):
    if request.method == 'POST':
        name = request.POST.get('name', '').strip()
        slug = request.POST.get('slug', '').strip()
        if name and slug:
            Category.objects.create(name=name, slug=slug)
            messages.success(request, 'Category added.')
        return redirect('admin_panel:category_list')
    return render(request, 'admin_panel/category_form.html')


@admin_required
def category_delete(request, pk):
    from products.models import Category
    cat = get_object_or_404(Category, pk=pk)
    if request.method == 'POST':
        if cat.products.exists():
            messages.error(request, f'Cannot delete "{cat.name}" — it has products assigned.')
        else:
            cat.delete()
            messages.success(request, f'Category "{cat.name}" deleted.')
    return redirect('admin_panel:category_list')


# ── Distributor Management ────────────────────────────────────────────────────

@admin_required
def distributor_list(request):
    sort = request.GET.get('sort', 'company_name')
    status_filter = request.GET.get('status', 'active')
    search = request.GET.get('q', '').strip()
    SORT_MAP = {
        'name': 'company_name', '-name': '-company_name',
        'area': 'area', '-area': '-area',
        'status': 'status', '-status': '-status',
        'customers': 'customer_count', '-customers': '-customer_count',
        'orders': 'order_count', '-orders': '-order_count',
        'delivery': 'delivery_charge', '-delivery': '-delivery_charge',
    }
    order_by = SORT_MAP.get(sort, 'company_name')
    distributors = Distributor.objects.select_related('user').filter(
        user__is_deleted=False
    ).annotate(
        customer_count=Count('customers', filter=Q(customers__is_deleted=False), distinct=True),
        order_count=Count('orders', distinct=True),
    ).order_by(order_by)
    if status_filter and status_filter != 'all':
        distributors = distributors.filter(status=status_filter)
    if search:
        distributors = distributors.filter(
            company_name__icontains=search
        ) | Distributor.objects.select_related('user').filter(
            user__username__icontains=search, user__is_deleted=False
        ).annotate(
            customer_count=Count('customers', filter=Q(customers__is_deleted=False), distinct=True),
            order_count=Count('orders', distinct=True),
        ).order_by(order_by)
        if status_filter and status_filter != 'all':
            distributors = distributors.filter(status=status_filter)

    active_count = Distributor.objects.filter(status='active', user__is_deleted=False).count()
    suspended_count = Distributor.objects.filter(status='suspended', user__is_deleted=False).count()

    return render(request, 'admin_panel/distributor_list.html', {
        'distributors': distributors,
        'sort': sort,
        'status_filter': status_filter,
        'active_count': active_count,
        'suspended_count': suspended_count,
        'search': search,
    })


@admin_required
def distributor_create(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        phone = request.POST.get('phone', '').strip()
        company_name = request.POST.get('company_name', '').strip()
        area = request.POST.get('area', '').strip()
        delivery_charge = request.POST.get('delivery_charge', 0)
        free_delivery_above = request.POST.get('free_delivery_above', 0)
        default_margin = request.POST.get('default_margin_percent', 0)

        if not username or not password or not company_name:
            messages.error(request, 'Username, password and company name are required.')
            return render(request, 'admin_panel/distributor_create.html', {'post': request.POST})

        from accounts.utils import is_valid_username
        if not is_valid_username(username):
            messages.error(request, 'Username must be a valid mobile number or email ID.')
            return render(request, 'admin_panel/distributor_create.html', {'post': request.POST})

        if User.objects.filter(username=username).exists():
            messages.error(request, f'Username "{username}" already exists.')
            return render(request, 'admin_panel/distributor_create.html', {'post': request.POST})

        user = User.objects.create_user(
            username=username, password=password, email=email,
            first_name=first_name, role='distributor', phone=phone,
        )
        Distributor.objects.create(
            user=user, company_name=company_name, area=area,
            delivery_charge=delivery_charge,
            free_delivery_above=free_delivery_above,
            default_margin_percent=default_margin,
            status='active',
        )
        messages.success(request, f'Distributor "{company_name}" created.')
        return redirect('admin_panel:distributor_list')

    return render(request, 'admin_panel/distributor_create.html', {})


@admin_required
def distributor_detail(request, pk):
    distributor = get_object_or_404(Distributor, pk=pk)
    customers = User.objects.filter(distributor=distributor, role='customer', is_deleted=False)
    orders = Order.objects.filter(distributor=distributor).order_by('-created_at')[:50]
    return render(request, 'admin_panel/distributor_detail.html', {
        'distributor': distributor, 
        'customers': customers, 
        'orders': orders
    })


@admin_required
def distributor_toggle(request, pk):
    dist = get_object_or_404(Distributor, pk=pk)
    new_status = 'suspended' if dist.status == 'active' else 'active'
    dist.status = new_status
    dist.save()

    if new_status == 'suspended':
        customer_count = dist.customers.filter(is_deleted=False).count()
        pending_orders = dist.orders.filter(status='pending').count()
        msg = f'{dist.company_name} suspended.'
        if customer_count:
            msg += f' {customer_count} customer(s) will not be able to shop until reactivated.'
        if pending_orders:
            msg += f' {pending_orders} pending order(s) need attention.'
        messages.warning(request, msg)
    else:
        messages.success(request, f'{dist.company_name} reactivated. Customers can shop again.')

    return redirect('admin_panel:distributor_list')


@admin_required
def distributor_set_prices(request, pk):
    """Admin sets the price they charge the distributor for each variant."""
    dist = get_object_or_404(Distributor, pk=pk)
    products = Product.objects.filter(status='approved').prefetch_related('variants')
    dvp_map = {dvp.variant_id: dvp for dvp in DistributorVariantPrice.objects.filter(distributor=dist)}

    if request.method == 'POST':
        for key, val in request.POST.items():
            if key.startswith('base_price_') and val.strip():
                try:
                    vid = int(key.replace('base_price_', ''))
                    price = float(val)
                    dvp, _ = DistributorVariantPrice.objects.get_or_create(
                        distributor=dist, variant_id=vid,
                        defaults={'base_price': price, 'selling_price': price}
                    )
                    dvp.base_price = price
                    if dvp.selling_price < price:
                        dvp.selling_price = price
                    dvp.save()
                except (ValueError, IndexError):
                    pass
        messages.success(request, 'Admin prices saved.')
        return redirect('admin_panel:distributor_set_prices', pk=pk)

    products_data = []
    for p in products:
        variants_data = []
        for v in p.variants.filter(is_active=True):
            dvp = dvp_map.get(v.pk)
            variants_data.append({'variant': v, 'dvp': dvp})
        products_data.append({'product': p, 'variants': variants_data})

    return render(request, 'admin_panel/distributor_set_prices.html', {
        'dist': dist, 'products_data': products_data,
    })


# ── Reports ───────────────────────────────────────────────────────────────────

@admin_required
def reports(request):
    from django.db.models import Q, Avg
    from datetime import datetime, timedelta
    import json
    
    # Date range filter
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    
    # Base querysets
    orders_qs = Order.objects.all()
    if date_from:
        try:
            orders_qs = orders_qs.filter(created_at__gte=datetime.strptime(date_from, '%Y-%m-%d'))
        except ValueError:
            pass
    if date_to:
        try:
            orders_qs = orders_qs.filter(created_at__lte=datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
        except ValueError:
            pass
    
    # Commission by Supplier
    revenue_by_supplier = (
        Commission.objects.values('supplier__company_name')
        .annotate(total=Sum('amount')).order_by('-total')
    )
    
    # Top Products by order count
    top_products = (
        Product.objects.filter(status='approved')
        .annotate(order_count=Count('orderitem')).order_by('-order_count')[:10]
    )
    
    # Sales by Status
    sales_by_status = orders_qs.values('status').annotate(
        count=Count('id'),
        total=Sum('total_amount')
    ).order_by('-count')
    
    # Sales by Distributor
    sales_by_distributor = orders_qs.values('distributor__company_name').annotate(
        count=Count('id'),
        total=Sum('total_amount')
    ).order_by('-total')[:10]
    
    # Revenue Over Time (last 30 days)
    from django.db.models.functions import TruncDate
    thirty_days_ago = timezone.now() - timedelta(days=30)
    daily_revenue = orders_qs.filter(
        created_at__gte=thirty_days_ago,
        status='delivered'
    ).annotate(
        day=TruncDate('created_at')
    ).values('day').annotate(
        revenue=Sum('total_amount'),
        orders=Count('id')
    ).order_by('day')
    
    # Overall Statistics
    total_orders = orders_qs.count()
    total_revenue = orders_qs.filter(status='delivered').aggregate(total=Sum('total_amount'))['total'] or 0
    avg_order_value = orders_qs.filter(status='delivered').aggregate(avg=Avg('total_amount'))['avg'] or 0
    pending_orders = orders_qs.filter(status='pending').count()
    
    # Customer Statistics
    total_customers = User.objects.filter(role='customer', is_deleted=False).count()
    customers_with_orders = User.objects.filter(
        role='customer', 
        is_deleted=False,
        orders__isnull=False
    ).distinct().count()
    
    # Product Statistics
    total_products = Product.objects.filter(status='approved', is_deleted=False).count()
    low_stock_count = ProductVariant.objects.filter(stock__lt=10, stock__gt=0).count()
    out_of_stock_count = ProductVariant.objects.filter(stock=0).count()
    
    # Top Customers by order value
    top_customers = User.objects.filter(
        role='customer',
        orders__status='delivered'
    ).annotate(
        total_spent=Sum('orders__total_amount'),
        order_count=Count('orders')
    ).order_by('-total_spent')[:10]
    
    # Prepare chart data
    chart_labels = [str(item['day']) for item in daily_revenue]
    chart_revenue = [float(item['revenue']) for item in daily_revenue]
    chart_orders = [item['orders'] for item in daily_revenue]
    
    context = {
        'revenue_by_supplier': revenue_by_supplier,
        'top_products': top_products,
        'sales_by_status': sales_by_status,
        'sales_by_distributor': sales_by_distributor,
        'total_orders': total_orders,
        'total_revenue': total_revenue,
        'avg_order_value': avg_order_value,
        'pending_orders': pending_orders,
        'total_customers': total_customers,
        'customers_with_orders': customers_with_orders,
        'total_products': total_products,
        'low_stock_count': low_stock_count,
        'out_of_stock_count': out_of_stock_count,
        'top_customers': top_customers,
        'chart_labels': json.dumps(chart_labels),
        'chart_revenue': json.dumps(chart_revenue),
        'chart_orders': json.dumps(chart_orders),
        'date_from': date_from,
        'date_to': date_to,
    }
    
    return render(request, 'admin_panel/reports.html', context)


@admin_required
def export_reports(request):
    """Export various reports in Excel or CSV format"""
    import openpyxl
    from django.http import HttpResponse
    from datetime import datetime, timedelta
    
    report_type = request.GET.get('type', 'summary')
    fmt = request.GET.get('fmt', 'xlsx')
    date_from = request.GET.get('date_from', '')
    date_to = request.GET.get('date_to', '')
    
    # Filter orders by date range
    orders_qs = Order.objects.all()
    if date_from:
        try:
            orders_qs = orders_qs.filter(created_at__gte=datetime.strptime(date_from, '%Y-%m-%d'))
        except ValueError:
            pass
    if date_to:
        try:
            orders_qs = orders_qs.filter(created_at__lte=datetime.strptime(date_to, '%Y-%m-%d').replace(hour=23, minute=59, second=59))
        except ValueError:
            pass
    
    if fmt == 'csv':
        import csv
        response = HttpResponse(content_type='text/csv')
        
        if report_type == 'commission':
            response['Content-Disposition'] = 'attachment; filename="commission_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Supplier', 'Total Commission'])
            revenue_by_supplier = Commission.objects.values('supplier__company_name').annotate(total=Sum('amount')).order_by('-total')
            for row in revenue_by_supplier:
                writer.writerow([row['supplier__company_name'], row['total']])
                
        elif report_type == 'products':
            response['Content-Disposition'] = 'attachment; filename="top_products_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Product', 'Category', 'Supplier', 'Orders', 'Status'])
            top_products = Product.objects.filter(status='approved').annotate(order_count=Count('orderitem')).order_by('-order_count')[:50]
            for p in top_products:
                writer.writerow([p.name, p.category.name if p.category else '', p.supplier.company_name, p.order_count, p.status])
                
        elif report_type == 'customers':
            response['Content-Disposition'] = 'attachment; filename="top_customers_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Customer', 'Email', 'Phone', 'Total Spent', 'Orders', 'Distributor'])
            top_customers = User.objects.filter(role='customer', orders__status='delivered').annotate(
                total_spent=Sum('orders__total_amount'),
                order_count=Count('orders')
            ).order_by('-total_spent')[:50]
            for c in top_customers:
                writer.writerow([
                    c.get_full_name() or c.username,
                    c.email,
                    c.phone or '',
                    c.total_spent,
                    c.order_count,
                    c.distributor.company_name if c.distributor else 'Not Assigned'
                ])
                
        elif report_type == 'distributors':
            response['Content-Disposition'] = 'attachment; filename="distributor_sales_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Distributor', 'Total Orders', 'Total Sales', 'Status'])
            sales_by_distributor = orders_qs.values('distributor__company_name', 'distributor__status').annotate(
                count=Count('id'),
                total=Sum('total_amount')
            ).order_by('-total')
            for row in sales_by_distributor:
                writer.writerow([row['distributor__company_name'] or 'N/A', row['count'], row['total'], row['distributor__status'] or ''])
                
        elif report_type == 'inventory':
            response['Content-Disposition'] = 'attachment; filename="inventory_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Product', 'Variant', 'Supplier', 'Stock', 'Price', 'Status'])
            variants = ProductVariant.objects.select_related('product__supplier').order_by('stock', 'product__name')
            for v in variants:
                writer.writerow([
                    v.product.name,
                    v.label,
                    v.product.supplier.company_name,
                    v.stock,
                    v.selling_price,
                    'Out of Stock' if v.stock == 0 else ('Low Stock' if v.stock < 10 else 'In Stock')
                ])
        else:  # summary
            response['Content-Disposition'] = 'attachment; filename="sales_summary_report.csv"'
            writer = csv.writer(response)
            writer.writerow(['Metric', 'Value'])
            total_orders = orders_qs.count()
            total_revenue = orders_qs.filter(status='delivered').aggregate(total=Sum('total_amount'))['total'] or 0
            writer.writerow(['Total Orders', total_orders])
            writer.writerow(['Total Revenue', total_revenue])
            writer.writerow(['Pending Orders', orders_qs.filter(status='pending').count()])
            writer.writerow(['Delivered Orders', orders_qs.filter(status='delivered').count()])
            writer.writerow(['Cancelled Orders', orders_qs.filter(status='cancelled').count()])
            
        return response
    
    # Excel format
    wb = openpyxl.Workbook()
    ws = wb.active
    
    if report_type == 'commission':
        ws.title = 'Commission Report'
        ws.append(['Supplier', 'Total Commission'])
        revenue_by_supplier = Commission.objects.values('supplier__company_name').annotate(total=Sum('amount')).order_by('-total')
        for row in revenue_by_supplier:
            ws.append([row['supplier__company_name'], float(row['total'])])
        filename = 'commission_report.xlsx'
        
    elif report_type == 'products':
        ws.title = 'Top Products'
        ws.append(['Product', 'Category', 'Supplier', 'Orders', 'Status'])
        top_products = Product.objects.filter(status='approved').annotate(order_count=Count('orderitem')).order_by('-order_count')[:50]
        for p in top_products:
            ws.append([p.name, p.category.name if p.category else '', p.supplier.company_name, p.order_count, p.status])
        filename = 'top_products_report.xlsx'
        
    elif report_type == 'customers':
        ws.title = 'Top Customers'
        ws.append(['Customer', 'Email', 'Phone', 'Total Spent', 'Orders', 'Distributor'])
        top_customers = User.objects.filter(role='customer', orders__status='delivered').annotate(
            total_spent=Sum('orders__total_amount'),
            order_count=Count('orders')
        ).order_by('-total_spent')[:50]
        for c in top_customers:
            ws.append([
                c.get_full_name() or c.username,
                c.email,
                c.phone or '',
                float(c.total_spent),
                c.order_count,
                c.distributor.company_name if c.distributor else 'Not Assigned'
            ])
        filename = 'top_customers_report.xlsx'
        
    elif report_type == 'distributors':
        ws.title = 'Distributor Sales'
        ws.append(['Distributor', 'Total Orders', 'Total Sales', 'Status'])
        sales_by_distributor = orders_qs.values('distributor__company_name', 'distributor__status').annotate(
            count=Count('id'),
            total=Sum('total_amount')
        ).order_by('-total')
        for row in sales_by_distributor:
            ws.append([row['distributor__company_name'] or 'N/A', row['count'], float(row['total'] or 0), row['distributor__status'] or ''])
        filename = 'distributor_sales_report.xlsx'
        
    elif report_type == 'inventory':
        ws.title = 'Inventory Report'
        ws.append(['Product', 'Variant', 'Supplier', 'Stock', 'Price', 'Status'])
        variants = ProductVariant.objects.select_related('product__supplier').order_by('stock', 'product__name')
        for v in variants:
            ws.append([
                v.product.name,
                v.label,
                v.product.supplier.company_name,
                v.stock,
                float(v.selling_price),
                'Out of Stock' if v.stock == 0 else ('Low Stock' if v.stock < 10 else 'In Stock')
            ])
        filename = 'inventory_report.xlsx'
    else:  # summary
        ws.title = 'Sales Summary'
        ws.append(['Metric', 'Value'])
        total_orders = orders_qs.count()
        total_revenue = orders_qs.filter(status='delivered').aggregate(total=Sum('total_amount'))['total'] or 0
        ws.append(['Total Orders', total_orders])
        ws.append(['Total Revenue', float(total_revenue)])
        ws.append(['Pending Orders', orders_qs.filter(status='pending').count()])
        ws.append(['Delivered Orders', orders_qs.filter(status='delivered').count()])
        ws.append(['Cancelled Orders', orders_qs.filter(status='cancelled').count()])
        filename = 'sales_summary_report.xlsx'
    
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = f'attachment; filename="{filename}"'
    wb.save(response)
    return response


# ── User Management ───────────────────────────────────────────────────────────

@admin_required
def user_list(request):
    role = request.GET.get('role', '')
    search = request.GET.get('q', '').strip()
    show_deleted = request.GET.get('deleted') == '1'
    unlinked = request.GET.get('unlinked') == '1'
    sort = request.GET.get('sort', '-date_joined')

    # Quick inline actions
    if request.method == 'POST':
        action = request.POST.get('action')
        user_id = request.POST.get('user_id')
        if user_id:
            target = get_object_or_404(User, pk=user_id)
            if action == 'delete' and not target.is_superuser:
                target.is_deleted = True
                target.is_active = False
                target.save(update_fields=['is_deleted', 'is_active'])
                messages.success(request, f'User "{target.username}" deleted.')
            elif action == 'assign_distributor':
                dist_id = request.POST.get('distributor_id') or None
                target.distributor_id = dist_id
                target.save(update_fields=['distributor'])
                messages.success(request, f'Distributor assigned to "{target.username}".')
        return redirect(request.get_full_path())

    SORT_MAP = {
        'username': 'username', '-username': '-username',
        'name': 'first_name', '-name': '-first_name',
        'role': 'role', '-role': '-role',
        'date_joined': 'date_joined', '-date_joined': '-date_joined',
    }
    order_by = SORT_MAP.get(sort, '-date_joined')

    users = User.objects.select_related(
        'supplier_profile', 'distributor_profile', 'distributor'
    ).order_by(order_by)

    if show_deleted:
        users = users.filter(is_deleted=True)
    else:
        users = users.filter(is_deleted=False)

    if role == 'multi':
        users = users.filter(roles__contains=',')
    elif role:
        users = users.filter(models.Q(role=role) | models.Q(roles__icontains=role))
    if search:
        users = (users.filter(username__icontains=search) |
                 users.filter(first_name__icontains=search) |
                 users.filter(email__icontains=search))
    if unlinked:
        users = users.filter(role='customer', distributor__isnull=True)

    deleted_count = User.objects.filter(is_deleted=True).count()
    unlinked_count = User.objects.filter(role='customer', distributor__isnull=True, is_deleted=False).count()

    return render(request, 'admin_panel/user_list.html', {
        'users': users,
        'role_filter': role,
        'search': search,
        'show_deleted': show_deleted,
        'unlinked': unlinked,
        'deleted_count': deleted_count,
        'unlinked_count': unlinked_count,
        'role_choices': User.ROLE_CHOICES,
        'sort': sort,
        'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
    })


@admin_required
def customer_list(request):
    """View specifically for customers only"""
    search = request.GET.get('q', '').strip()
    show_deleted = request.GET.get('deleted') == '1'
    unlinked = request.GET.get('unlinked') == '1'
    sort = request.GET.get('sort', '-date_joined')

    # Quick inline actions
    if request.method == 'POST':
        action = request.POST.get('action')
        user_id = request.POST.get('user_id')
        if user_id:
            target = get_object_or_404(User, pk=user_id)
            if action == 'delete':
                target.is_deleted = True
                target.is_active = False
                target.save(update_fields=['is_deleted', 'is_active'])
                messages.success(request, f'Customer "{target.username}" deleted.')
            elif action == 'assign_distributor':
                dist_id = request.POST.get('distributor_id') or None
                target.distributor_id = dist_id
                target.save(update_fields=['distributor'])
                messages.success(request, f'Distributor assigned to "{target.username}".')
        return redirect(request.get_full_path())

    SORT_MAP = {
        'username': 'username', '-username': '-username',
        'name': 'first_name', '-name': '-first_name',
        'date_joined': 'date_joined', '-date_joined': '-date_joined',
    }
    order_by = SORT_MAP.get(sort, '-date_joined')

    suspended_dist = request.GET.get('suspended_dist') == '1'

    # Filter only customers
    customers = User.objects.filter(role='customer').select_related('distributor').order_by(order_by)

    if show_deleted:
        customers = customers.filter(is_deleted=True)
    else:
        customers = customers.filter(is_deleted=False)

    if search:
        customers = (customers.filter(username__icontains=search) |
                     customers.filter(first_name__icontains=search) |
                     customers.filter(email__icontains=search))
    if unlinked:
        customers = customers.filter(distributor__isnull=True)
    if suspended_dist:
        customers = customers.filter(distributor__status='suspended')

    deleted_count = User.objects.filter(role='customer', is_deleted=True).count()
    unlinked_count = User.objects.filter(role='customer', distributor__isnull=True, is_deleted=False).count()
    suspended_dist_count = User.objects.filter(role='customer', distributor__status='suspended', is_deleted=False).count()

    return render(request, 'admin_panel/customer_list.html', {
        'customers': customers,
        'search': search,
        'show_deleted': show_deleted,
        'unlinked': unlinked,
        'suspended_dist': suspended_dist,
        'deleted_count': deleted_count,
        'unlinked_count': unlinked_count,
        'suspended_dist_count': suspended_dist_count,
        'sort': sort,
        'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
    })


@admin_required
def user_create(request):
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        email = request.POST.get('email', '').strip()
        first_name = request.POST.get('first_name', '').strip()
        last_name = request.POST.get('last_name', '').strip()
        phone = request.POST.get('phone', '').strip()
        selected_roles = request.POST.getlist('roles')
        is_active = request.POST.get('is_active') == '1'
        distributor_id = request.POST.get('distributor_id') or None

        if not username or not password or not selected_roles:
            messages.error(request, 'Username, password and at least one role are required.')
            return render(request, 'admin_panel/user_create.html', {
                'role_choices': User.ROLE_CHOICES,
                'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
            })

        from accounts.utils import is_valid_username
        if not is_valid_username(username):
            messages.error(request, 'Username must be a valid mobile number or email ID.')
            return render(request, 'admin_panel/user_create.html', {
                'role_choices': User.ROLE_CHOICES,
                'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
            })

        if User.objects.filter(username=username).exists():
            messages.error(request, f'Username "{username}" already exists.')
            return render(request, 'admin_panel/user_create.html', {
                'role_choices': User.ROLE_CHOICES,
                'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
            })

        primary_role = selected_roles[0]

        user = User.objects.create_user(
            username=username,
            password=password,
            email=email,
            first_name=first_name,
            last_name=last_name,
            role=primary_role,
            phone=phone,
        )
        user.roles = ','.join(selected_roles)
        user.is_active = is_active
        if 'customer' in selected_roles and distributor_id:
            user.distributor_id = distributor_id
        user.save()

        if 'supplier' in selected_roles:
            Supplier.objects.get_or_create(user=user, defaults={'company_name': f"{username} Supplier", 'status':'approved'})
        if 'distributor' in selected_roles:
            Distributor.objects.get_or_create(user=user, defaults={'company_name': f"{username} Distributor", 'status':'active'})

        messages.success(request, f'User "{username}" created successfully.')
        return redirect('admin_panel:user_list')

    return render(request, 'admin_panel/user_create.html', {
        'role_choices': User.ROLE_CHOICES,
        'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
    })


@admin_required
def user_detail(request, pk):
    user = get_object_or_404(User, pk=pk)
    supplier = getattr(user, 'supplier_profile', None)
    distributor = getattr(user, 'distributor_profile', None)
    orders = None
    if user.role == 'customer':
        orders = user.orders.order_by('-created_at')[:10]
    return render(request, 'admin_panel/user_detail.html', {
        'u': user,
        'supplier': supplier,
        'distributor': distributor,
        'orders': orders,
    })


@admin_required
def user_edit(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        user.first_name  = request.POST.get('first_name', '').strip()
        user.last_name   = request.POST.get('last_name', '').strip()
        user.email       = request.POST.get('email', '').strip()
        user.phone       = request.POST.get('phone', '').strip()
        user.is_active   = request.POST.get('is_active') == '1'

        # Save roles
        selected_roles = request.POST.getlist('roles')
        if selected_roles:
            user.roles = ','.join(selected_roles)
            user.role = selected_roles[0]

        # Save distributor assignment for customers
        if 'customer' in (selected_roles or user.get_roles_list()):
            # If user is also a distributor, always force-tag to their own profile
            if 'distributor' in (selected_roles or user.get_roles_list()):
                try:
                    own_dist = user.distributor_profile
                    user.distributor = own_dist
                except Exception:
                    pass
            else:
                dist_id = request.POST.get('distributor_id') or None
                user.distributor_id = dist_id

        user.save()

        # Update linked profile if supplier
        supplier = getattr(user, 'supplier_profile', None)
        if supplier:
            supplier.company_name    = request.POST.get('company_name', supplier.company_name).strip()
            supplier.commission_rate = request.POST.get('commission_rate', supplier.commission_rate)
            supplier.status          = request.POST.get('supplier_status', supplier.status)
            supplier.save()

        # Update linked profile if distributor
        distributor = getattr(user, 'distributor_profile', None)
        if distributor:
            distributor.company_name           = request.POST.get('company_name', distributor.company_name).strip()
            distributor.area                   = request.POST.get('area', distributor.area).strip()
            distributor.delivery_charge        = request.POST.get('delivery_charge', distributor.delivery_charge)
            distributor.free_delivery_above    = request.POST.get('free_delivery_above', distributor.free_delivery_above)
            distributor.default_margin_percent = request.POST.get('default_margin_percent', distributor.default_margin_percent)
            distributor.status                 = request.POST.get('dist_status', distributor.status)
            distributor.save()

        messages.success(request, f'User "{user.username}" updated.')
        return redirect('admin_panel:user_detail', pk=pk)

    return render(request, 'admin_panel/user_edit.html', {
        'u': user,
        'supplier': getattr(user, 'supplier_profile', None),
        'distributor': getattr(user, 'distributor_profile', None),
        'role_choices': User.ROLE_CHOICES,
        'current_roles': user.get_roles_list(),
        'distributors': Distributor.objects.filter(status='active').order_by('company_name'),
    })


@admin_required
def user_reset_password(request, pk):
    user = get_object_or_404(User, pk=pk)
    if request.method == 'POST':
        new_password = request.POST.get('new_password', '').strip()
        confirm      = request.POST.get('confirm_password', '').strip()
        if not new_password:
            messages.error(request, 'Password cannot be empty.')
        elif new_password != confirm:
            messages.error(request, 'Passwords do not match.')
        elif len(new_password) < 6:
            messages.error(request, 'Password must be at least 6 characters.')
        else:
            user.set_password(new_password)
            user.save()
            messages.success(request, f'Password for "{user.username}" has been reset.')
            return redirect('admin_panel:user_detail', pk=pk)
    return render(request, 'admin_panel/user_reset_password.html', {'u': user})


@admin_required
def user_toggle_active(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.username == 'admin':
        messages.error(request, 'Cannot deactivate the main admin account.')
        return redirect('admin_panel:user_list')
    user.is_active = not user.is_active
    user.save()
    state = 'activated' if user.is_active else 'deactivated'
    messages.success(request, f'"{user.username}" {state}.')
    return redirect('admin_panel:user_detail', pk=pk)


@admin_required
def user_delete(request, pk):
    user = get_object_or_404(User, pk=pk)
    if user.username == 'admin' or user.is_superuser:
        messages.error(request, 'Cannot delete the admin account.')
        return redirect('admin_panel:user_list')
    if request.method == 'POST':
        user.soft_delete(deleted_by=request.user.username)
        messages.success(request, f'User "{user.username}" moved to deleted accounts.')
        return redirect('admin_panel:user_list')
    return render(request, 'admin_panel/user_confirm_delete.html', {'u': user})


@admin_required
def user_restore(request, pk):
    user = get_object_or_404(User, pk=pk, is_deleted=True)
    user.restore()
    messages.success(request, f'User "{user.username}" restored.')
    return redirect('admin_panel:user_list')


@admin_required
def bulk_user_action(request):
    """Bulk restore or hard-delete for deleted accounts."""
    if request.method == 'POST':
        action = request.POST.get('action')
        ids = request.POST.getlist('user_ids')
        if ids and action in ('restore', 'hard_delete'):
            qs = User.objects.filter(pk__in=ids, is_deleted=True).exclude(is_superuser=True)
            if action == 'restore':
                count = 0
                for u in qs:
                    u.restore()
                    count += 1
                messages.success(request, f'{count} user(s) restored.')
            elif action == 'hard_delete':
                count = qs.count()
                qs.delete()
                messages.success(request, f'{count} user(s) permanently deleted.')
        else:
            messages.warning(request, 'No users selected or invalid action.')
    from django.urls import reverse
    return redirect(reverse('admin_panel:user_list') + '?deleted=1')


@admin_required
def user_hard_delete(request, pk):
    """Permanent delete — only from deleted accounts section."""
    user = get_object_or_404(User, pk=pk, is_deleted=True)
    if user.username == 'admin' or user.is_superuser:
        messages.error(request, 'Cannot delete the admin account.')
        return redirect('admin_panel:user_list')
    if request.method == 'POST':
        username = user.username
        user.delete()
        messages.success(request, f'User "{username}" permanently deleted.')
        return redirect('admin_panel:user_list')
    return render(request, 'admin_panel/user_confirm_delete.html', {'u': user, 'hard': True})


# ── Price History ─────────────────────────────────────────────────────────────

@admin_required
def price_history(request):
    from products.models import VariantPriceHistory
    supplier_id = request.GET.get('supplier')
    product_id  = request.GET.get('product')
    variant_id  = request.GET.get('variant')

    history = VariantPriceHistory.objects.select_related(
        'variant__product__supplier'
    ).order_by('-changed_at')

    if supplier_id:
        history = history.filter(variant__product__supplier_id=supplier_id)
    if product_id:
        history = history.filter(variant__product_id=product_id)
    if variant_id:
        history = history.filter(variant_id=variant_id)

    suppliers = Supplier.objects.filter(status='approved')
    products  = Product.objects.filter(status='approved').select_related('supplier')

    return render(request, 'admin_panel/price_history.html', {
        'history': history[:200],
        'suppliers': suppliers,
        'products': products,
        'sel_supplier': supplier_id,
        'sel_product': product_id,
    })


# ── Password Reset Requests ───────────────────────────────────────────────────

@admin_required
def reset_requests(request):
    from accounts.models import PasswordResetRequest
    requests_qs = PasswordResetRequest.objects.select_related('user', 'resolved_by').all()
    return render(request, 'admin_panel/reset_requests.html', {'reset_requests': requests_qs})


@admin_required
def reset_request_action(request, pk):
    from accounts.models import PasswordResetRequest
    reset_req = get_object_or_404(PasswordResetRequest, pk=pk)
    if request.method == 'POST':
        new_password = request.POST.get('new_password', '').strip()
        if not new_password or len(new_password) < 6:
            messages.error(request, 'Password must be at least 6 characters.')
            return redirect('admin_panel:reset_requests')
        reset_req.user.set_password(new_password)
        reset_req.user.save()
        reset_req.status = 'resolved'
        reset_req.resolved_by = request.user
        reset_req.resolved_at = timezone.now()
        reset_req.save()
        messages.success(request, f'Password reset for {reset_req.user.username}.')
    return redirect('admin_panel:reset_requests')


# ── Export Orders ─────────────────────────────────────────────────────────────

@admin_required
def export_orders(request):
    import openpyxl
    from django.http import HttpResponse
    fmt = request.GET.get('fmt', 'xlsx')
    orders = Order.objects.select_related('customer', 'distributor').prefetch_related('items').order_by('-created_at')

    if fmt == 'csv':
        import csv
        response = HttpResponse(content_type='text/csv')
        response['Content-Disposition'] = 'attachment; filename="orders.csv"'
        writer = csv.writer(response)
        writer.writerow(['Order ID', 'Customer', 'Distributor', 'Total', 'Status', 'Date'])
        for o in orders:
            writer.writerow([o.id, o.customer.username, o.distributor.company_name if o.distributor else '', o.total_amount, o.status, o.created_at.strftime('%d/%m/%Y')])
        return response

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Orders'
    ws.append(['Order ID', 'Customer', 'Phone', 'Distributor', 'Subtotal', 'Delivery', 'Total', 'Status', 'Date'])
    for o in orders:
        ws.append([o.id, o.customer.get_full_name() or o.customer.username, o.phone,
                   o.distributor.company_name if o.distributor else '',
                   float(o.subtotal), float(o.delivery_charge), float(o.total_amount),
                   o.status, o.created_at.strftime('%d/%m/%Y')])
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="orders.xlsx"'
    wb.save(response)
    return response


# ── Low Stock Alerts ──────────────────────────────────────────────────────────

@admin_required
def low_stock(request):
    threshold = int(request.GET.get('threshold', 10))
    from products.models import ProductVariant
    variants = ProductVariant.objects.filter(
        stock__lte=threshold, is_active=True, product__is_deleted=False
    ).select_related('product__supplier').order_by('stock')
    return render(request, 'admin_panel/low_stock.html', {'variants': variants, 'threshold': threshold})


# ── Bulk Product Actions ──────────────────────────────────────────────────────

@admin_required
def bulk_product_action(request):
    if request.method == 'POST':
        action = request.POST.get('action')
        ids = request.POST.getlist('product_ids')
        if ids:
            from products.models import Product
            if action in ('approve', 'reject'):
                status = 'approved' if action == 'approve' else 'rejected'
                count = Product.objects.filter(pk__in=ids, is_deleted=False).update(status=status)
                messages.success(request, f'{count} product(s) {status}.')
            elif action == 'delete':
                from django.utils import timezone
                count = Product.objects.filter(pk__in=ids, is_deleted=False).update(
                    is_deleted=True, deleted_at=timezone.now(), status='rejected'
                )
                messages.success(request, f'{count} product(s) deleted.')
            elif action == 'restore':
                count = Product.objects.filter(pk__in=ids, is_deleted=True).update(
                    is_deleted=False, deleted_at=None, status='approved'
                )
                messages.success(request, f'{count} product(s) restored.')
    return redirect(request.META.get('HTTP_REFERER', 'admin_panel:product_list'))


# ── Stockist Management ───────────────────────────────────────────────────────

@admin_required
def stockist_list(request):
    from stockist.models import Stockist
    status_filter = request.GET.get('status', 'active')
    search = request.GET.get('q', '').strip()
    stockists = Stockist.objects.select_related('user').filter(user__is_deleted=False)
    if status_filter and status_filter != 'all':
        stockists = stockists.filter(status=status_filter)
    if search:
        stockists = stockists.filter(
            company_name__icontains=search
        ) | Stockist.objects.select_related('user').filter(
            user__username__icontains=search, user__is_deleted=False
        )
        if status_filter and status_filter != 'all':
            stockists = stockists.filter(status=status_filter)
    active_count = Stockist.objects.filter(status='active', user__is_deleted=False).count()
    suspended_count = Stockist.objects.filter(status='suspended', user__is_deleted=False).count()
    return render(request, 'admin_panel/stockist_list.html', {
        'stockists': stockists,
        'status_filter': status_filter,
        'active_count': active_count,
        'suspended_count': suspended_count,
        'search': search,
    })


@admin_required
def stockist_toggle(request, pk):
    from stockist.models import Stockist
    stockist = get_object_or_404(Stockist, pk=pk)
    stockist.status = 'suspended' if stockist.status == 'active' else 'active'
    stockist.save()
    messages.success(request, f'{stockist.company_name} is now {stockist.status}.')
    return redirect('admin_panel:stockist_list')


@admin_required
def stockist_create(request):
    """Admin creates the stockist account."""
    from stockist.models import Stockist
    if request.method == 'POST':
        username = request.POST.get('username', '').strip()
        password = request.POST.get('password', '').strip()
        email    = request.POST.get('email', '').strip()
        name     = request.POST.get('first_name', '').strip()
        phone    = request.POST.get('phone', '').strip()
        company  = request.POST.get('company_name', '').strip()
        area     = request.POST.get('area', '').strip()

        if not username or not password or not company:
            messages.error(request, 'Username, password and company name are required.')
            return render(request, 'admin_panel/stockist_create.html', {'post': request.POST})

        from accounts.utils import is_valid_username
        if not is_valid_username(username):
            messages.error(request, 'Username must be a valid mobile number or email ID.')
            return render(request, 'admin_panel/stockist_create.html', {'post': request.POST})

        if User.objects.filter(username=username).exists():
            messages.error(request, f'Username "{username}" already exists.')
            return render(request, 'admin_panel/stockist_create.html', {'post': request.POST})

        user = User.objects.create_user(
            username=username, password=password, email=email,
            first_name=name, role='stockist', roles='stockist', phone=phone,
        )
        Stockist.objects.create(user=user, company_name=company, area=area, status='active')
        messages.success(request, f'Stockist "{company}" created.')
        return redirect('admin_panel:stockist_list')

    return render(request, 'admin_panel/stockist_create.html', {})


@admin_required
def stockist_restock_list(request):
    """Admin sees all stockist restock requests and can fulfill them."""
    from stockist.models import StockistRestockRequest, StockistInventory, Stockist
    requests_qs = StockistRestockRequest.objects.select_related(
        'stockist', 'variant__product__supplier'
    ).all()

    if request.method == 'POST':
        req_id = request.POST.get('req_id')
        action = request.POST.get('action')
        try:
            req = StockistRestockRequest.objects.get(pk=req_id)
            if action == 'fulfill':
                # Add to stockist inventory
                inv, _ = StockistInventory.objects.get_or_create(
                    stockist=req.stockist, variant=req.variant, defaults={'quantity': 0}
                )
                inv.quantity += req.quantity_requested
                inv.save()
                req.status = 'fulfilled'
                from django.utils import timezone
                req.fulfilled_at = timezone.now()
                req.save()
                messages.success(request, f'Fulfilled {req.quantity_requested} units of {req.variant}.')
            elif action == 'reject':
                req.status = 'rejected'
                req.save()
                messages.warning(request, 'Request rejected.')
        except StockistRestockRequest.DoesNotExist:
            messages.error(request, 'Request not found.')
        return redirect('admin_panel:stockist_restock')

    return render(request, 'admin_panel/stockist_restock.html', {
        'requests': requests_qs,
        'pending_count': requests_qs.filter(status='pending').count(),
    })


@admin_required
def impersonate(request, pk):
    """Admin logs in as another user to view the site from their perspective."""
    target = get_object_or_404(User, pk=pk)
    if target.is_superuser:
        messages.error(request, 'Cannot impersonate a superuser.')
        return redirect('admin_panel:user_list')

    # Store admin's real user id BEFORE login() which may flush session
    impersonator_id = request.user.pk
    impersonator_name = request.user.get_full_name() or request.user.username

    # Log in as target user using the project's custom backend
    from django.contrib.auth import login
    target.backend = 'accounts.backends.CaseInsensitiveBackend'
    login(request, target)

    # Restore impersonation markers AFTER login (login may cycle the session)
    request.session['impersonator_id'] = impersonator_id
    request.session['impersonator_name'] = impersonator_name

    # Set active role to their primary role
    request.session['active_role'] = target.role

    messages.info(request, f'You are now viewing as {target.username}. Click "Return to Admin" to go back.')

    # Redirect to their natural home
    role = target.role
    if role == 'distributor':
        return redirect('distributors:dashboard')
    elif role == 'supplier':
        return redirect('suppliers:dashboard')
    elif role == 'customer':
        return redirect('products:home')
    return redirect('products:home')


def impersonate_return(request):
    """Return to admin account after impersonating."""
    admin_id = request.session.get('impersonator_id')
    if not admin_id:
        return redirect('accounts:login')

    admin_user = get_object_or_404(User, pk=admin_id)

    # Verify the stored user is actually an admin to prevent privilege escalation
    if not admin_user.is_superuser and 'admin' not in admin_user.get_roles_list():
        request.session.pop('impersonator_id', None)
        request.session.pop('impersonator_name', None)
        messages.error(request, 'Invalid impersonation session.')
        return redirect('accounts:login')

    from django.contrib.auth import login
    admin_user.backend = 'accounts.backends.CaseInsensitiveBackend'
    login(request, admin_user)
    request.session['active_role'] = 'admin'
    request.session.pop('impersonator_id', None)
    request.session.pop('impersonator_name', None)
    messages.success(request, 'Returned to admin account.')
    return redirect('admin_panel:dashboard')
