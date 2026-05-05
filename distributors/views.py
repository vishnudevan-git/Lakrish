from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import models
from django.db.models import Sum, Count
from products.models import Product, ProductVariant
from orders.models import Order, OrderItem
from .models import Distributor, DistributorProduct, DistributorVariantPrice


# ── decorator ────────────────────────────────────────────────────────────────

def distributor_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        active_role = request.session.get('active_role', request.user.role)
        allowed = request.user.get_roles_list()
        if active_role not in allowed or active_role != 'distributor':
            # Check if user has distributor role at all
            if 'distributor' not in allowed:
                return redirect('accounts:login')
            # They have it but wrong active role — switch it
            request.session['active_role'] = 'distributor'
        try:
            dist = request.user.distributor_profile
            if dist.status != 'active':
                return render(request, 'distributors/suspended.html', {'distributor': dist})
        except Distributor.DoesNotExist:
            messages.error(request, 'Your distributor profile is missing. Please contact admin to create it.')
            request.session['active_role'] = 'customer'
            return redirect('products:home')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


# ── dashboard ─────────────────────────────────────────────────────────────────

@distributor_required
def dashboard(request):
    dist = request.user.distributor_profile
    total_orders = Order.objects.filter(distributor=dist).count()
    pending_orders = Order.objects.filter(distributor=dist, status='pending').count()
    total_customers = dist.customers.count()
    total_revenue = OrderItem.objects.filter(
        order__distributor=dist, order__status='delivered'
    ).aggregate(t=Sum('price'))['t'] or 0
    recent_orders = Order.objects.filter(distributor=dist).select_related('customer').order_by('-created_at')[:10]
    return render(request, 'distributors/dashboard.html', {
        'dist': dist,
        'total_orders': total_orders,
        'pending_orders': pending_orders,
        'total_customers': total_customers,
        'total_revenue': total_revenue,
        'recent_orders': recent_orders,
    })


# ── product catalogue management ─────────────────────────────────────────────

@distributor_required
def product_catalogue(request):
    """Distributor sees all admin-approved products and can toggle listing + set prices."""
    dist = request.user.distributor_profile
    supplier_filter = request.GET.get('supplier', '')
    status_filter = request.GET.get('status', '')  # listed / unlisted / all
    category_filter = request.GET.get('category', '')

    from django.db.models import Q
    own_listed_ids = DistributorProduct.objects.filter(
        distributor=dist, is_listed=True
    ).values_list('product_id', flat=True)

    approved_products = list(Product.objects.filter(
        Q(status='approved') |
        Q(status='pending', charges_confirmed=True, pk__in=own_listed_ids)
    ).filter(is_deleted=False).prefetch_related(
        'variants', 'dist_products', 'category'
    ).select_related('supplier').order_by('supplier__company_name', 'name'))

    if supplier_filter:
        approved_products = [p for p in approved_products if str(p.supplier_id) == supplier_filter]
    if category_filter:
        approved_products = [p for p in approved_products if str(p.category_id) == category_filter]

    from suppliers.models import Supplier
    suppliers = Supplier.objects.filter(status='approved').order_by('company_name')
    from products.models import Category
    categories = Category.objects.all().order_by('name')

    # Build a map of existing DistributorProduct entries
    dp_map = {dp.product_id: dp for dp in DistributorProduct.objects.filter(distributor=dist)}
    dvp_map = {dvp.variant_id: dvp for dvp in DistributorVariantPrice.objects.filter(distributor=dist)}

    # Get active stockist for price calculations
    from stockist.models import get_stockist_price, Stockist as StockistModel
    active_stockist = StockistModel.objects.filter(status='active').first()

    # Build name→suppliers map for duplicate info display only (no restriction)
    from collections import defaultdict, OrderedDict
    name_to_suppliers = defaultdict(list)
    for p in approved_products:
        name = p.name.lower()
        name_to_suppliers[name].append((p.pk, p.supplier.company_name))

    products_data = []
    for p in approved_products:
        dp = dp_map.get(p.pk)
        name = p.name.lower()
        is_listed = bool(dp and dp.is_listed)

        duplicate_suppliers = [
            sname for pid, sname in name_to_suppliers[name] if pid != p.pk
        ]

        variants_data = []
        for v in p.variants.filter(is_active=True):
            dvp = dvp_map.get(v.pk)
            # Get stockist price = supplier price + all active charges
            stockist_price, charges_breakdown = get_stockist_price(p, v, active_stockist)
            # Use stockist price as the admin/cost price for distributor
            base_price = dvp.base_price if dvp else stockist_price
            selling_price = dvp.selling_price if dvp else stockist_price
            variants_data.append({
                'variant': v,
                'dvp': dvp,
                'supplier_price': v.selling_price,
                'stockist_price': stockist_price,
                'charges_breakdown': charges_breakdown,
                'base_price': base_price,
                'selling_price': selling_price,
                'price_stale': dvp.price_stale if dvp else False,
                'new_supplier_price': dvp.new_supplier_price if dvp else None,
            })
        products_data.append({
            'product': p,
            'dp': dp,
            'is_listed': is_listed,
            'charges_pending': not p.charges_confirmed,
            'variants': variants_data,
            'has_duplicate': bool(duplicate_suppliers),
            'duplicate_suppliers': duplicate_suppliers,
        })

    # Counts always from full unfiltered data
    listed_count = sum(1 for pd in products_data if pd['is_listed'])
    unlisted_count = sum(1 for pd in products_data if not pd['is_listed'])

    # global = using the same margin as global pricing session, manual = custom per-product margin
    global_pricing_session = request.session.get('global_pricing', {})
    # Extract global margin values by unit type
    global_values = {k: float(v.get('value', 0)) for k, v in global_pricing_session.items() if v.get('value')}

    def _is_manual(pd):
        if not pd['is_listed'] or not pd['dp']:
            return False
        dp_margin = float(pd['dp'].margin_percent or 0)
        # If no global pricing set, anything non-zero is considered manual
        if not global_values:
            return dp_margin > 0
        # Check if this product's margin matches any global value
        for gval in global_values.values():
            if abs(dp_margin - gval) < 0.01:
                return False  # matches global
        return True  # differs from all global values = manual

    global_price_count = sum(1 for pd in products_data if pd['is_listed'] and pd['dp'] and not _is_manual(pd))
    manual_price_count = sum(1 for pd in products_data if pd['is_listed'] and _is_manual(pd))

    # Apply status filter after counting
    if status_filter == 'listed':
        products_data = [pd for pd in products_data if pd['is_listed']]
    elif status_filter == 'unlisted':
        products_data = [pd for pd in products_data if not pd['is_listed']]
    elif status_filter == 'global_price':
        products_data = [pd for pd in products_data if pd['is_listed'] and pd['dp'] and not _is_manual(pd)]
    elif status_filter == 'manual_price':
        products_data = [pd for pd in products_data if pd['is_listed'] and _is_manual(pd)]

    # Group products by name so duplicates appear side by side
    from collections import OrderedDict
    grouped = OrderedDict()
    for pd in products_data:
        name = pd['product'].name.lower()
        if name not in grouped:
            grouped[name] = []
        grouped[name].append(pd)
    grouped_products = list(grouped.values())

    return render(request, 'distributors/product_catalogue.html', {
        'dist': dist,
        'products_data': products_data,
        'grouped_products': grouped_products,
        'suppliers': suppliers,
        'categories': categories,
        'supplier_filter': supplier_filter,
        'category_filter': category_filter,
        'status_filter': status_filter,
        'listed_count': listed_count,
        'unlisted_count': unlisted_count,
        'global_price_count': global_price_count,
        'manual_price_count': manual_price_count,
        'global_pricing': request.session.get('global_pricing', {}),
    })


@distributor_required
def save_product_listing(request, product_pk):
    """Toggle listing and save prices for a product."""
    if request.method != 'POST':
        return redirect('distributors:product_catalogue')

    dist = request.user.distributor_profile
    from django.db.models import Q
    product = get_object_or_404(
        Product, pk=product_pk,
        charges_confirmed=True
    )
    if product.status not in ('approved', 'pending'):
        from django.http import Http404
        raise Http404

    if not product.charges_confirmed:
        messages.error(request, f'"{product.name}" is pending stockist charges. You cannot set prices yet.')
        return redirect('distributors:product_catalogue')

    is_listed = request.POST.get('is_listed') == '1'
    margin = request.POST.get('margin_percent', '').strip()
    margin_mode = request.POST.get('margin_mode', 'percent')

    dp, _ = DistributorProduct.objects.get_or_create(
        distributor=dist, product=product
    )
    dp.is_listed = is_listed
    dp.margin_percent = float(margin) if margin != '' else None
    dp.margin_mode = margin_mode
    dp.save()

    from decimal import Decimal
    import re as regex

    for variant in product.variants.filter(is_active=True):
        selling_price_key = f'selling_price_{variant.pk}'
        selling_price_raw = request.POST.get(selling_price_key, '').strip()

        # Get base/stockist price
        from stockist.models import get_stockist_price, Stockist as StockistModel
        active_stockist = StockistModel.objects.filter(status='active').first()
        stockist_price, _ = get_stockist_price(product, variant, active_stockist)
        base_price = stockist_price or variant.selling_price

        existing_dvp = DistributorVariantPrice.objects.filter(
            distributor=dist, variant=variant
        ).first()
        if existing_dvp and existing_dvp.base_price:
            base_price = existing_dvp.base_price

        # If user typed a specific price, use it
        if selling_price_raw:
            sell = Decimal(selling_price_raw)
        elif margin:
            # Recalculate from margin
            margin_val = Decimal(margin)
            if margin_mode == 'per_unit':
                label = variant.label.strip().lower()
                m = regex.match(r'^([\d.]+)\s*(kg|g|ml|l|litre|liter)?$', label)
                if m:
                    num = float(m.group(1))
                    unit = (m.group(2) or 'g').lower()
                    if unit in ('kg', 'l', 'litre', 'liter'):
                        multiplier = num
                    else:
                        multiplier = num / 1000
                else:
                    multiplier = 1.0
                markup = float(margin_val) * multiplier
                sell = base_price + Decimal(str(round(markup, 2)))
            else:
                sell = base_price * (1 + margin_val / 100)
        else:
            # No price and no margin — keep existing or use base
            sell = existing_dvp.selling_price if existing_dvp else base_price

        # Enforce MRP cap
        if product.show_mrp and variant.mrp:
            sell = min(sell, variant.mrp)
        sell = max(sell, base_price)

        DistributorVariantPrice.objects.update_or_create(
            distributor=dist, variant=variant,
            defaults={
                'base_price': base_price,
                'selling_price': sell.quantize(Decimal('0.01')) if hasattr(sell, 'quantize') else Decimal(str(round(float(sell), 2))),
                'is_active': is_listed,
                'price_stale': False,
                'new_supplier_price': None,
            }
        )

    messages.success(request, f'"{product.name}" {"listed" if is_listed else "unlisted"} — prices updated.')
    return redirect('distributors:product_catalogue')


# ── orders ────────────────────────────────────────────────────────────────────

@distributor_required
def apply_global_pricing(request):
    """Apply margin by unit type (weight/volume/pieces) to all products."""
    if request.method != 'POST':
        return redirect('distributors:product_catalogue')

    from decimal import Decimal, InvalidOperation
    import re as regex
    dist = request.user.distributor_profile

    # Parse per-unit-type margins
    unit_configs = {}
    for unit_key, unit_label in [('weight', 'g'), ('volume', 'ml'), ('pieces', 'qty')]:
        mode = request.POST.get(f'mode_{unit_key}', 'percent')
        val_raw = request.POST.get(f'value_{unit_key}', '').strip()
        if not val_raw:
            continue
        try:
            val = Decimal(val_raw)
        except InvalidOperation:
            continue
        if mode not in ('percent', 'per_unit'):
            mode = 'percent'
        unit_configs[unit_key] = {'mode': mode, 'value': val}

    if not unit_configs:
        messages.warning(request, 'Please enter a margin value for at least one unit type.')
        return redirect('distributors:product_catalogue')

    products = list(Product.objects.filter(
        status='approved', charges_confirmed=True
    ).prefetch_related('variants').select_related('supplier'))

    updated_products = 0
    updated_variants = 0

    for p in products:
        # Determine product's unit type
        master_unit = getattr(p, 'master_unit', 'g')
        if master_unit in ('g',):
            unit_key = 'weight'
        elif master_unit in ('ml',):
            unit_key = 'volume'
        else:
            unit_key = 'pieces'

        config = unit_configs.get(unit_key)
        if not config:
            continue

        margin_mode = config['mode']
        margin_val = config['value']

        dp, _ = DistributorProduct.objects.get_or_create(distributor=dist, product=p)
        dp.margin_mode = margin_mode
        dp.margin_percent = margin_val
        dp.save()
        updated_products += 1

        for v in p.variants.filter(is_active=True):
            # Get stockist/base price
            from stockist.models import get_stockist_price, Stockist as StockistModel
            active_stockist = StockistModel.objects.filter(status='active').first()
            stockist_price, _ = get_stockist_price(p, v, active_stockist)
            base_price = stockist_price or v.selling_price

            existing_dvp = DistributorVariantPrice.objects.filter(
                distributor=dist, variant=v
            ).first()
            if existing_dvp and existing_dvp.base_price:
                base_price = existing_dvp.base_price

            # Calculate selling price
            if margin_mode == 'per_unit':
                label = v.label.strip().lower()
                m = regex.match(r'^([\d.]+)\s*(kg|g|ml|l|litre|liter)?$', label)
                if m:
                    num = float(m.group(1))
                    unit = (m.group(2) or 'g').lower()
                    if unit in ('kg', 'l', 'litre', 'liter'):
                        multiplier = num
                    else:
                        multiplier = num / 1000
                else:
                    multiplier = 1.0
                markup = float(margin_val) * multiplier
                sell = base_price + Decimal(str(round(markup, 2)))
            else:
                sell = base_price * (1 + margin_val / 100)

            # Enforce MRP cap
            if p.show_mrp and v.mrp:
                sell = min(sell, v.mrp)
            sell = max(sell, base_price)

            DistributorVariantPrice.objects.update_or_create(
                distributor=dist, variant=v,
                defaults={
                    'base_price': base_price,
                    'selling_price': sell.quantize(Decimal('0.01')),
                    'is_active': dp.is_listed,
                }
            )
            updated_variants += 1

    # Store applied values in session so they persist in the form
    request.session['global_pricing'] = {
        k: {'mode': v['mode'], 'value': str(v['value'])}
        for k, v in unit_configs.items()
    }

    unit_names = {'weight': 'Weight', 'volume': 'Volume', 'pieces': 'Pieces'}
    applied = ', '.join(f'{unit_names[k]}: {v["value"]}' for k, v in unit_configs.items())
    messages.success(
        request,
        f'Global pricing applied ({applied}) — {updated_products} products, {updated_variants} variants updated.'
    )
    return redirect('distributors:product_catalogue')


@distributor_required
def catalogue_export(request):
    """Download current product catalogue as Excel for offline editing."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    from django.http import HttpResponse

    dist = request.user.distributor_profile
    dp_map = {dp.product_id: dp for dp in DistributorProduct.objects.filter(distributor=dist)}
    dvp_map = {dvp.variant_id: dvp for dvp in DistributorVariantPrice.objects.filter(distributor=dist)}

    products = list(Product.objects.filter(status='approved')
                    .select_related('supplier', 'category')
                    .prefetch_related('variants')
                    .order_by('name'))

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = 'Product Catalogue'

    # Header
    headers = [
        'product_id', 'variant_id', 'Product Name', 'Supplier',
        'Category', 'Variant', 'Supplier Price (₹)', 'MRP (₹)',
        'Admin Price (₹)', 'Your Price (₹)', 'Margin Mode',
        'Margin Value', 'Listed (yes/no)'
    ]
    ws.append(headers)
    hdr_fill = PatternFill('solid', fgColor='2E7D32')
    hdr_font = Font(bold=True, color='FFFFFF')
    for cell in ws[1]:
        cell.fill = hdr_fill
        cell.font = hdr_font
        cell.alignment = Alignment(horizontal='center')

    # Lock columns A & B (IDs) — grey them out as hint
    id_fill = PatternFill('solid', fgColor='EEEEEE')

    for p in products:
        dp = dp_map.get(p.pk)
        is_listed = 'yes' if (dp and dp.is_listed) else 'no'
        margin_mode = dp.margin_mode if dp else 'percent'
        margin_val = float(dp.margin_percent) if (dp and dp.margin_percent is not None) else ''

        for v in p.variants.filter(is_active=True):
            dvp = dvp_map.get(v.pk)
            base_price = float(dvp.base_price) if dvp else float(v.selling_price)
            your_price  = float(dvp.selling_price) if dvp else float(v.selling_price)
            row = [
                p.pk, v.pk, p.name, p.supplier.company_name,
                p.category.name if p.category else '',
                v.label,
                float(v.selling_price),
                float(v.mrp) if v.mrp else '',
                base_price, your_price,
                margin_mode, margin_val, is_listed,
            ]
            ws.append(row)
            # Grey out ID cells
            for col in (1, 2):
                ws.cell(ws.max_row, col).fill = id_fill

    # Column widths
    for col, width in zip('ABCDEFGHIJKLM', [10,10,28,20,16,10,14,10,14,14,14,12,12]):
        ws.column_dimensions[col].width = width

    # Add a Notes sheet explaining the columns
    notes = wb.create_sheet('Instructions')
    notes.append(['Column', 'Notes'])
    for r in [
        ('product_id / variant_id', 'DO NOT edit — used to match rows on upload'),
        ('Your Price (₹)', 'Set the price your customers pay'),
        ('Margin Mode', 'percent  OR  per_unit'),
        ('Margin Value', 'If percent: e.g. 10 means 10%. If per_unit: ₹ per kg rate (e.g. 10)'),
        ('Listed (yes/no)', 'yes = show to customers, no = hide'),
    ]:
        notes.append(r)
    notes.column_dimensions['A'].width = 28
    notes.column_dimensions['B'].width = 60

    response = HttpResponse(
        content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
    )
    response['Content-Disposition'] = 'attachment; filename="catalogue.xlsx"'
    wb.save(response)
    return response


@distributor_required
def catalogue_import(request):
    """Upload edited Excel catalogue and apply changes."""
    import openpyxl
    from decimal import Decimal, InvalidOperation

    dist = request.user.distributor_profile

    if request.method != 'POST':
        return redirect('distributors:product_catalogue')

    f = request.FILES.get('catalogue_file')
    if not f:
        messages.error(request, 'No file uploaded.')
        return redirect('distributors:product_catalogue')

    try:
        wb = openpyxl.load_workbook(f, data_only=True)
        ws = wb.active
    except Exception as e:
        messages.error(request, f'Could not read file: {e}')
        return redirect('distributors:product_catalogue')

    updated = skipped = errors = 0

    for row in ws.iter_rows(min_row=2, values_only=True):
        if not row or not row[0]:
            continue
        try:
            product_id  = int(row[0])
            variant_id  = int(row[1])
            your_price  = row[9]   # col J
            margin_mode = str(row[10] or 'percent').strip().lower()
            margin_val  = row[11]  # col L
            listed_raw  = str(row[12] or 'no').strip().lower()
        except (TypeError, ValueError, IndexError):
            errors += 1
            continue

        is_listed = listed_raw in ('yes', 'true', '1')
        if margin_mode not in ('percent', 'per_unit'):
            margin_mode = 'percent'

        try:
            product = Product.objects.get(pk=product_id, status='approved')
            variant = ProductVariant.objects.get(pk=variant_id, product=product)
        except (Product.DoesNotExist, ProductVariant.DoesNotExist):
            skipped += 1
            continue

        # Update DistributorProduct
        dp, _ = DistributorProduct.objects.get_or_create(distributor=dist, product=product)
        dp.is_listed = is_listed
        dp.margin_mode = margin_mode
        try:
            dp.margin_percent = Decimal(str(margin_val)) if margin_val not in (None, '') else None
        except InvalidOperation:
            dp.margin_percent = None
        dp.save()

        # Update DistributorVariantPrice
        if your_price not in (None, ''):
            try:
                sell = Decimal(str(your_price))
                base_price = variant.selling_price
                dvp_qs = DistributorVariantPrice.objects.filter(distributor=dist, variant=variant)
                if dvp_qs.exists():
                    base_price = dvp_qs.first().base_price
                # Enforce MRP cap
                if product.show_mrp and variant.mrp:
                    sell = min(sell, variant.mrp)
                sell = max(sell, base_price)
                DistributorVariantPrice.objects.update_or_create(
                    distributor=dist, variant=variant,
                    defaults={'base_price': base_price, 'selling_price': sell, 'is_active': is_listed}
                )
                updated += 1
            except (InvalidOperation, Exception):
                errors += 1
        else:
            # Just sync is_active
            DistributorVariantPrice.objects.filter(
                distributor=dist, variant=variant
            ).update(is_active=is_listed)
            updated += 1

    messages.success(request, f'Import done — {updated} updated, {skipped} skipped, {errors} errors.')
    return redirect('distributors:product_catalogue')


# ── orders ────────────────────────────────────────────────────────────────────

@distributor_required
def order_list(request):
    dist = request.user.distributor_profile
    status_filter = request.GET.get('status', '')
    orders = Order.objects.filter(distributor=dist).select_related('customer').prefetch_related('items').order_by('-created_at')
    if status_filter:
        orders = orders.filter(status=status_filter)

    # Annotate each order with distributor margin
    for order in orders:
        order.dist_margin = sum(item.distributor_margin() for item in order.items.all())

    return render(request, 'distributors/order_list.html', {
        'dist': dist,
        'orders': orders,
        'status_filter': status_filter,
        'status_choices': Order.STATUS_CHOICES,
    })


@distributor_required
def order_detail(request, pk):
    dist = request.user.distributor_profile
    order = get_object_or_404(Order, pk=pk, distributor=dist)
    if request.method == 'POST':
        new_status = request.POST.get('status')
        # Distributor can confirm, set out_for_delivery, delivered, or cancel
        allowed = ['confirmed', 'out_for_delivery', 'delivered', 'cancelled']
        if new_status in allowed:
            order.status = new_status
            order.save()
            if new_status == 'delivered':
                try:
                    order.payment.status = 'paid'
                    order.payment.save()
                except Exception:
                    pass
                # Award reward points
                try:
                    from distributors.rewards import earn_points
                    pts = earn_points(order)
                    if pts:
                        messages.success(request, f'Order #{order.id} delivered. Customer earned {pts} reward points.')
                except Exception:
                    pass
            messages.success(request, f'Order #{order.id} updated to {new_status}.')
        return redirect('distributors:order_detail', pk=pk)

    dist_margin = sum(item.distributor_margin() for item in order.items.all())

    # Reward info
    reward_enabled = False
    existing_reward = 0
    customer_reward_balance = 0
    try:
        config = dist.reward_config
        reward_enabled = config.is_enabled
    except Exception:
        pass

    if reward_enabled:
        existing_txn = order.reward_transactions.filter(
            reward__distributor=dist, transaction_type='allocated'
        ).first()
        existing_reward = existing_txn.points if existing_txn else 0
        from distributors.rewards import get_balance
        bal = get_balance(order.customer, dist)
        customer_reward_balance = bal.balance

    backordered_items = order.items.filter(fulfillment_status='backordered') if order.is_partial_shipment else []

    return render(request, 'distributors/order_detail.html', {
        'dist': dist, 'order': order,
        'dist_margin': dist_margin,
        'reward_enabled': reward_enabled,
        'existing_reward': existing_reward,
        'customer_reward_balance': customer_reward_balance,
        'backordered_items': backordered_items,
    })


# ── customers ─────────────────────────────────────────────────────────────────

@distributor_required
def customer_list(request):
    dist = request.user.distributor_profile
    customers = dist.customers.filter(is_deleted=False).order_by('username')

    # Attach zone info to each customer
    from distributors.models import CustomerZone, DeliveryZone
    cz_map = {cz.customer_id: cz.zone for cz in CustomerZone.objects.filter(
        distributor=dist
    ).select_related('zone')}
    zones = DeliveryZone.objects.filter(distributor=dist, is_active=True)

    customers_data = []
    for c in customers:
        customers_data.append({
            'user': c,
            'zone': cz_map.get(c.pk),
        })

    return render(request, 'distributors/customer_list.html', {
        'dist': dist,
        'customers': customers_data,
        'zones': zones,
    })


@distributor_required
def customer_detail(request, customer_pk):
    """Distributor views a single customer's profile and order history."""
    from accounts.models import User
    dist = request.user.distributor_profile
    customer = get_object_or_404(User, pk=customer_pk, distributor=dist, is_deleted=False)
    orders = Order.objects.filter(customer=customer, distributor=dist).order_by('-created_at')
    total_spent = sum(o.total_amount for o in orders if o.status == 'delivered')
    return render(request, 'distributors/customer_detail.html', {
        'customer': customer,
        'orders': orders,
        'total_spent': total_spent,
    })


@distributor_required
def delete_customer(request, customer_pk):
    """Soft-delete a customer removed by distributor — moves to admin's Deleted Accounts."""
    from accounts.models import User
    dist = request.user.distributor_profile
    customer = get_object_or_404(User, pk=customer_pk, distributor=dist, is_deleted=False)
    if request.method == 'POST':
        customer.soft_delete(deleted_by=f'distributor:{dist.company_name}')
        messages.success(request, f'{customer.get_full_name() or customer.username} removed from your store.')
    return redirect('distributors:customer_list')


@distributor_required
def storefront(request):
    """Public-facing storefront preview for this distributor."""
    dist = request.user.distributor_profile
    from distributors.models import DistributorProduct, DistributorVariantPrice
    listed = DistributorProduct.objects.filter(
        distributor=dist, is_listed=True
    ).select_related('product__category', 'product__supplier').prefetch_related('product__variants')
    return render(request, 'distributors/storefront.html', {
        'dist': dist,
        'listed': listed,
    })


# ── earnings ──────────────────────────────────────────────────────────────────

@distributor_required
def earnings(request):
    dist = request.user.distributor_profile
    delivered_items = OrderItem.objects.filter(
        order__distributor=dist, order__status='delivered'
    ).select_related('product', 'variant', 'order')

    total_revenue = sum(i.subtotal() for i in delivered_items)
    total_admin_cost = sum(i.admin_subtotal() for i in delivered_items)
    total_margin = total_revenue - total_admin_cost

    delivery_charges = Order.objects.filter(
        distributor=dist, status='delivered'
    ).aggregate(t=Sum('delivery_charge'))['t'] or 0

    return render(request, 'distributors/earnings.html', {
        'dist': dist,
        'delivered_items': delivered_items,
        'total_revenue': total_revenue,
        'total_admin_cost': total_admin_cost,
        'total_margin': total_margin,
        'delivery_charges': delivery_charges,
        'total_earnings': total_margin + delivery_charges,
    })


# ── settings ──────────────────────────────────────────────────────────────────

@distributor_required
def settings_view(request):
    dist = request.user.distributor_profile
    if request.method == 'POST':
        dist.delivery_charge = request.POST.get('delivery_charge', 0)
        dist.free_delivery_above = request.POST.get('free_delivery_above', 0)
        dist.default_margin_percent = request.POST.get('default_margin_percent', 0)
        dist.area = request.POST.get('area', '')
        dist.address = request.POST.get('address', '')
        dist.allow_partial_shipment = request.POST.get('allow_partial_shipment') == '1'
        dist.auto_list_new_products = request.POST.get('auto_list_new_products') == '1'
        dist.auto_list_margin_mode = request.POST.get('auto_list_margin_mode', 'percent')
        dist.auto_list_margin_value = request.POST.get('auto_list_margin_value', 0) or 0
        dist.theme_color = request.POST.get('theme_color', '#2e7d32').strip() or '#2e7d32'
        dist.save()
        messages.success(request, 'Settings saved.')
        return redirect('distributors:settings')
    return render(request, 'distributors/settings.html', {'dist': dist})


@distributor_required
def price_history(request):
    """Distributor sees price trends for products they have listed."""
    from products.models import VariantPriceHistory
    dist = request.user.distributor_profile
    product_id = request.GET.get('product')

    listed_product_ids = dist.dist_products.filter(is_listed=True).values_list('product_id', flat=True)
    products = Product.objects.filter(pk__in=listed_product_ids)

    history = VariantPriceHistory.objects.filter(
        variant__product__in=listed_product_ids
    ).select_related('variant__product').order_by('-changed_at')

    if product_id:
        history = history.filter(variant__product_id=product_id)

    return render(request, 'distributors/price_history.html', {
        'dist': dist,
        'history': history[:200],
        'products': products,
        'selected_product': product_id,
    })


# ── Password Reset Requests ───────────────────────────────────────────────────

@distributor_required
def reset_requests(request):
    from accounts.models import PasswordResetRequest
    from django.utils import timezone
    dist = request.user.distributor_profile
    requests_qs = PasswordResetRequest.objects.filter(
        user__distributor=dist
    ).select_related('user', 'resolved_by')

    if request.method == 'POST':
        req_id = request.POST.get('req_id')
        new_password = request.POST.get('new_password', '').strip()
        if req_id and new_password and len(new_password) >= 6:
            from accounts.models import PasswordResetRequest
            reset_req = get_object_or_404(PasswordResetRequest, pk=req_id, user__distributor=dist)
            reset_req.user.set_password(new_password)
            reset_req.user.save()
            reset_req.status = 'resolved'
            reset_req.resolved_by = request.user
            reset_req.resolved_at = timezone.now()
            reset_req.save()
            messages.success(request, f'Password reset for {reset_req.user.get_full_name() or reset_req.user.username}.')
        else:
            messages.error(request, 'Password must be at least 6 characters.')
        return redirect('distributors:reset_requests')

    return render(request, 'distributors/reset_requests.html', {'reset_requests': requests_qs})


@distributor_required
def reset_customer_password(request, customer_pk):
    """Distributor directly resets a linked customer's password."""
    from accounts.models import User
    dist = request.user.distributor_profile
    customer = get_object_or_404(User, pk=customer_pk, distributor=dist, is_deleted=False)

    if request.method == 'POST':
        new_password = request.POST.get('new_password', '').strip()
        if len(new_password) >= 6:
            customer.set_password(new_password)
            customer.save()
            messages.success(request, f'Password updated for {customer.get_full_name() or customer.username}.')
        else:
            messages.error(request, 'Password must be at least 6 characters.')
        return redirect('distributors:customer_list')

    return render(request, 'distributors/reset_customer_password.html', {'customer': customer})


@distributor_required
def delivery_slots(request):
    from .models import DeliverySlot
    dist = request.user.distributor_profile
    slots = DeliverySlot.objects.filter(distributor=dist)

    if request.method == 'POST':
        action = request.POST.get('action')
        if action == 'add':
            DeliverySlot.objects.get_or_create(
                distributor=dist,
                day_of_week=request.POST.get('day_of_week'),
                start_time=request.POST.get('start_time'),
                defaults={'end_time': request.POST.get('end_time'), 'is_active': True}
            )
            messages.success(request, 'Slot added.')
        elif action == 'delete':
            DeliverySlot.objects.filter(pk=request.POST.get('slot_id'), distributor=dist).delete()
            messages.success(request, 'Slot removed.')
        return redirect('distributors:delivery_slots')

    return render(request, 'distributors/delivery_slots.html', {
        'slots': slots,
        'day_choices': DeliverySlot.DAY_CHOICES,
    })


@distributor_required
def earnings_summary(request):
    """Distributor earnings summary."""
    from orders.models import Order, OrderItem
    from django.db.models import Sum
    dist = request.user.distributor_profile
    orders = Order.objects.filter(distributor=dist, status='delivered')
    total_delivery = orders.aggregate(t=Sum('delivery_charge'))['t'] or 0
    items = OrderItem.objects.filter(order__distributor=dist, order__status='delivered')
    product_margin = sum(i.distributor_margin() for i in items)
    total_earned = product_margin + total_delivery
    recent = orders.order_by('-created_at')[:20]
    return render(request, 'distributors/earnings_summary.html', {
        'total_earned': total_earned,
        'product_margin': product_margin,
        'total_delivery': total_delivery,
        'recent_orders': recent,
    })


@distributor_required
def claim_customer(request):
    """Distributor searches for unassigned customers by mobile or email and links them."""
    dist = request.user.distributor_profile
    found_user = None
    already_linked = False
    search_query = ''

    if request.method == 'POST':
        action = request.POST.get('action')
        search_query = request.POST.get('identifier', '').strip()

        if action == 'search' and search_query:
            from accounts.models import User
            found_user = User.objects.filter(
                phone=search_query, role='customer', is_deleted=False
            ).first()
            if not found_user:
                found_user = User.objects.filter(
                    email__iexact=search_query, role='customer', is_deleted=False
                ).first()
            if found_user:
                already_linked = found_user.distributor is not None

        elif action == 'claim':
            from accounts.models import User
            user_id = request.POST.get('user_id')
            try:
                customer = User.objects.get(pk=user_id, role='customer', is_deleted=False)
                if customer.distributor is None:
                    customer.distributor = dist
                    customer.save(update_fields=['distributor'])
                    messages.success(request, f'{customer.get_full_name() or customer.username} has been linked to your store.')
                else:
                    messages.warning(request, 'This customer is already linked to a distributor.')
            except User.DoesNotExist:
                messages.error(request, 'Customer not found.')
            return redirect('distributors:claim_customer')

    return render(request, 'distributors/claim_customer.html', {
        'found_user': found_user,
        'already_linked': already_linked,
        'search_query': search_query,
    })


@distributor_required
def my_stock(request):
    """Distributor manages their own inventory."""
    from .models import DistributorStock, DistributorVariantPrice
    from products.models import ProductVariant, Category
    from decimal import Decimal
    dist = request.user.distributor_profile

    # Variants from all listed products (regardless of DVP is_active)
    listed_product_ids = set(DistributorProduct.objects.filter(
        distributor=dist, is_listed=True
    ).values_list('product_id', flat=True))

    listed_variant_ids = set(ProductVariant.objects.filter(
        product_id__in=listed_product_ids, is_active=True
    ).values_list('pk', flat=True))

    # If this distributor is also a supplier, include their own product variants
    own_supplier_variant_ids = set()
    try:
        supplier_profile = request.user.supplier_profile
        own_supplier_variant_ids = set(
            ProductVariant.objects.filter(
                product__supplier=supplier_profile, is_active=True, product__is_deleted=False
            ).values_list('pk', flat=True)
        )
        listed_variant_ids = listed_variant_ids | own_supplier_variant_ids
    except Exception:
        supplier_profile = None

    category_filter = request.GET.get('category', '')
    supplier_filter = request.GET.get('supplier', '')
    sort = request.GET.get('sort', 'category')
    in_stock_only = request.GET.get('in_stock_only', '') == '1'

    SORT_MAP = {
        'category': 'product__category__name',
        'supplier': 'product__supplier__company_name',
        'product': 'product__name',
        'stock': None,
    }
    order_by = SORT_MAP.get(sort, 'product__category__name')

    variants = ProductVariant.objects.filter(
        pk__in=listed_variant_ids, is_active=True
    ).select_related('product__supplier', 'product__category')

    if category_filter:
        variants = variants.filter(product__category_id=category_filter)
    if supplier_filter:
        variants = variants.filter(product__supplier_id=supplier_filter)

    if order_by:
        variants = variants.order_by(order_by, 'product__name', 'label')
    else:
        variants = variants.order_by('product__name', 'label')

    stock_map = {s.variant_id: s for s in DistributorStock.objects.filter(distributor=dist)}
    dvp_map = {dvp.variant_id: dvp for dvp in DistributorVariantPrice.objects.filter(distributor=dist)}

    if request.method == 'POST':
        action = request.POST.get('action', '')
        if action == 'restock':
            from distributors.models import RestockRequest, DistributorLooseStock
            from decimal import Decimal, InvalidOperation
            restock_type = request.POST.get('restock_type', 'packed')  # packed or loose

            if restock_type == 'loose':
                product_id = request.POST.get('product_id')
                loose_kg = request.POST.get('loose_kg', '').strip()
                if product_id and loose_kg:
                    try:
                        from products.models import Product as Prod
                        product_obj = Prod.objects.get(pk=product_id)
                        grams = int(float(loose_kg) * 1000)
                        # Auto cost: use base_price of smallest variant per gram
                        cpg = Decimal('0')
                        from distributors.models import DistributorVariantPrice
                        dvp = DistributorVariantPrice.objects.filter(
                            distributor=dist,
                            variant__product=product_obj,
                            variant__unit_grams__gt=0,
                            is_active=True,
                        ).order_by('variant__unit_grams').first()
                        if dvp and dvp.variant.unit_grams:
                            cpg = dvp.base_price / dvp.variant.unit_grams
                        ls, _ = DistributorLooseStock.objects.get_or_create(
                            distributor=dist, product=product_obj,
                            defaults={'quantity_grams': 0, 'cost_price_per_gram': 0}
                        )
                        ls.quantity_grams += grams
                        ls.cost_price_per_gram = cpg
                        ls.save()
                        messages.success(request, f'Added {loose_kg}kg loose stock for {product_obj.name}.')
                    except Exception as e:
                        messages.error(request, f'Error: {e}')
            else:
                # Packed: one RestockRequest per variant with qty > 0
                # fulfillment_method is decided by stockist, not distributor
                submitted = False
                for key, val in request.POST.items():
                    if key.startswith('qty_') and val.strip() and int(val.strip()) > 0:
                        vid = key[4:]
                        try:
                            variant_obj = ProductVariant.objects.get(pk=vid)
                            RestockRequest.objects.create(
                                distributor=dist,
                                variant=variant_obj,
                                quantity_requested=int(val.strip()),
                                note='Requested from My Stock page',
                            )
                            submitted = True
                        except Exception:
                            pass
                if submitted:
                    messages.success(request, 'Restock request(s) sent.')
                else:
                    messages.warning(request, 'Enter quantity for at least one size.')

        from django.urls import reverse
        base = reverse('distributors:my_stock')
        qs = f'?category={category_filter}&supplier={supplier_filter}&sort={sort}'
        if in_stock_only:
            qs += '&in_stock_only=1'
        return redirect(base + qs)

    stock_data = []
    for v in variants:
        stock_obj = stock_map.get(v.pk)
        dvp = dvp_map.get(v.pk)
        qty = stock_obj.quantity if stock_obj else 0
        if v.pk in own_supplier_variant_ids:
            selling_price = v.selling_price
            source_label = '🏭 Own'
        else:
            selling_price = dvp.selling_price if dvp else v.selling_price
            source_label = ''
        stock_value = Decimal(qty) * selling_price

        # Batch breakdown
        batches = []
        if stock_obj:
            from distributors.models import DistributorStockBatch
            batches = list(stock_obj.batches.filter(quantity__gt=0).order_by('received_at'))

        stock_data.append({
            'variant': v,
            'quantity': qty,
            'selling_price': selling_price,
            'stock_value': stock_value,
            'updated_at': stock_obj.updated_at if stock_obj else None,
            'low_stock': 0 < qty <= 5,
            'source_label': source_label,
            'batches': batches,
            'multi_batch': len(batches) > 1,
        })

    if sort == 'stock':
        stock_data.sort(key=lambda x: x['quantity'])

    if in_stock_only:
        stock_data = [s for s in stock_data if s['quantity'] > 0]

    total_value = sum(s['stock_value'] for s in stock_data)
    in_stock = sum(1 for s in stock_data if s['quantity'] > 0)
    low_stock_count = sum(1 for s in stock_data if s['low_stock'])
    out_of_stock = sum(1 for s in stock_data if s['quantity'] == 0)

    from suppliers.models import Supplier
    categories = Category.objects.filter(
        products__variants__pk__in=listed_variant_ids
    ).distinct().order_by('name')
    suppliers = Supplier.objects.filter(
        products__variants__pk__in=listed_variant_ids
    ).distinct().order_by('company_name')

    # Build product_variants_map for restock modal
    from collections import defaultdict
    from distributors.models import DistributorLooseStock

    loose_map = {
        ls.product_id: ls
        for ls in DistributorLooseStock.objects.filter(distributor=dist)
    }

    # Annotate stock_data with loose availability
    for s in stock_data:
        loose = loose_map.get(s['variant'].product_id)
        s['loose_grams'] = loose.quantity_grams if loose else 0
        s['loose_units'] = loose.available_units(s['variant']) if loose else 0

    # Group stock_data by product AFTER loose annotation
    from collections import OrderedDict as OD
    grouped_stock = OD()
    for s in stock_data:
        pid = s['variant'].product_id
        if pid not in grouped_stock:
            grouped_stock[pid] = {
                'product': s['variant'].product,
                'total_qty': 0,
                'total_value': Decimal('0'),
                'total_loose_grams': s['loose_grams'],
                'variants': [],
                'has_stock': False,
                'low_stock': False,
                'source_label': s['source_label'],
            }
        g = grouped_stock[pid]
        g['total_qty'] += s['quantity']
        g['total_value'] += s['stock_value']
        g['has_stock'] = g['has_stock'] or s['quantity'] > 0
        g['low_stock'] = g['low_stock'] or s['low_stock']
        g['variants'].append(s)
    grouped_stock = list(grouped_stock.values())

    # Build product_variants_map for restock modal
    from collections import defaultdict
    from distributors.models import DistributorLooseStock
    product_variants_map = defaultdict(list)
    for s in stock_data:
        v = s['variant']
        dvp = dvp_map.get(v.pk)
        product_variants_map[v.product_id].append({
            'id': v.pk,
            'label': v.label,
            'stock': s['quantity'],
            'unit_grams': v.unit_grams,
            'base_price': float(dvp.base_price) if dvp else float(v.selling_price),
        })

    products_for_modal = []
    seen = set()
    for s in stock_data:
        v = s['variant']
        pid = v.product_id
        if pid not in seen:
            seen.add(pid)
            loose = loose_map.get(pid)
            products_for_modal.append({
                'id': pid,
                'name': v.product.name,
                'unit': v.product.master_unit,
                'supplier_id': v.product.supplier_id,
                'supplier_name': v.product.supplier.company_name,
                'allow_loose': v.product.allow_loose_distribution,
                'variants': product_variants_map[pid],
                'loose_grams': loose.quantity_grams if loose else 0,
            })

    return render(request, 'distributors/my_stock.html', {
        'stock_data': stock_data,
        'grouped_stock': grouped_stock,
        'categories': categories,
        'suppliers': suppliers,
        'category_filter': category_filter,
        'supplier_filter': supplier_filter,
        'sort': sort,
        'in_stock_only': in_stock_only,
        'total_variants': len(stock_data),
        'in_stock': in_stock,
        'low_stock_count': low_stock_count,
        'out_of_stock': out_of_stock,
        'total_value': total_value,
        'is_also_supplier': bool(own_supplier_variant_ids),
        'products_for_modal': products_for_modal,
    })


@distributor_required
def restock_requests(request):
    """Distributor views all their restock requests and status."""
    from distributors.models import RestockRequest
    dist = request.user.distributor_profile
    status_filter = request.GET.get('status', '')
    requests_qs = RestockRequest.objects.filter(
        distributor=dist
    ).select_related('variant__product__supplier', 'variant__product__category').order_by('-requested_at')
    if status_filter:
        requests_qs = requests_qs.filter(status=status_filter)
    return render(request, 'distributors/restock_requests.html', {
        'requests': requests_qs,
        'status_filter': status_filter,
        'status_choices': RestockRequest.STATUS_CHOICES,
    })


# ── Reward Points ─────────────────────────────────────────────────────────────

@distributor_required
def reward_settings(request):
    """Distributor enables and configures reward points program."""
    from distributors.reward_models import RewardConfig, RewardPoints
    from django.db.models import Sum
    dist = request.user.distributor_profile
    config, _ = RewardConfig.objects.get_or_create(
        distributor=dist,
        defaults={
            'is_enabled': False,
            'min_points_to_redeem': 10,
            'max_redeem_percent': 20,
        }
    )

    if request.method == 'POST':
        config.is_enabled = request.POST.get('is_enabled') == '1'
        config.points_earn_percent = request.POST.get('points_earn_percent', 5)
        config.min_points_to_redeem = request.POST.get('min_points_to_redeem', 10)
        config.max_redeem_percent = request.POST.get('max_redeem_percent', 20)
        config.welcome_bonus_enabled = request.POST.get('welcome_bonus_enabled') == '1'
        config.welcome_bonus_points = int(request.POST.get('welcome_bonus_points', 0))
        config.save()
        messages.success(request, 'Reward settings saved.')
        return redirect('distributors:reward_settings')

    top_customers = RewardPoints.objects.filter(
        distributor=dist
    ).select_related('customer').order_by('-balance')[:20]

    total_points_issued = RewardPoints.objects.filter(
        distributor=dist
    ).aggregate(t=Sum('total_earned'))['t'] or 0

    return render(request, 'distributors/reward_settings.html', {
        'config': config,
        'top_customers': top_customers,
        'total_points_issued': total_points_issued,
    })


@distributor_required
def reward_adjust(request):
    """Distributor manually adjusts a customer's points."""
    from distributors.reward_models import RewardPoints, RewardTransaction
    dist = request.user.distributor_profile
    if request.method == 'POST':
        customer_id = request.POST.get('customer_id')
        points = int(request.POST.get('points', 0))
        note = request.POST.get('note', '').strip()
        try:
            from accounts.models import User
            customer = User.objects.get(pk=customer_id, distributor=dist)
            balance, _ = RewardPoints.objects.get_or_create(
                customer=customer, distributor=dist,
                defaults={'balance': 0, 'total_earned': 0, 'total_redeemed': 0}
            )
            balance.balance = max(0, balance.balance + points)
            if points > 0:
                balance.total_earned += points
            balance.save()
            RewardTransaction.objects.create(
                reward=balance, transaction_type='adjusted',
                points=points, note=note or f'Manual adjustment by distributor'
            )
            messages.success(request, f'Points adjusted for {customer.get_full_name() or customer.username}.')
        except Exception as e:
            messages.error(request, str(e))
    return redirect('distributors:reward_settings')


@distributor_required
def fulfill_backorder(request, order_pk):
    """Distributor marks back-ordered items as shipped when stock arrives."""
    from orders.models import OrderItem
    dist = request.user.distributor_profile
    order = get_object_or_404(Order, pk=order_pk, distributor=dist)

    if request.method == 'POST':
        item_ids = request.POST.getlist('item_ids')
        updated = 0
        for item_id in item_ids:
            updated += OrderItem.objects.filter(
                pk=item_id, order=order, fulfillment_status='backordered'
            ).update(fulfillment_status='shipped')

        # If all items are now shipped/delivered, clear the partial flag
        remaining = order.items.filter(fulfillment_status='backordered').count()
        if remaining == 0 and order.is_partial_shipment:
            order.is_partial_shipment = False
            order.save(update_fields=['is_partial_shipment'])

        messages.success(request, f'{updated} item(s) marked as shipped.')

    return redirect('distributors:order_detail', pk=order_pk)


@distributor_required
def allocate_reward(request, order_pk):
    """Distributor gives reward points to customer from their margin."""
    dist = request.user.distributor_profile
    order = get_object_or_404(Order, pk=order_pk, distributor=dist, status='delivered')

    if request.method == 'POST':
        try:
            points = int(request.POST.get('points', 0))
            note = request.POST.get('note', '').strip()
            if points <= 0:
                messages.error(request, 'Points must be greater than 0.')
            else:
                # Check not already allocated for this order
                existing = order.reward_transactions.filter(
                    reward__distributor=dist, transaction_type='allocated'
                ).exists()
                if existing:
                    messages.warning(request, 'Reward already allocated for this order.')
                else:
                    from distributors.rewards import allocate_points
                    allocate_points(dist, order.customer, points, order=order,
                                    note=note or f'Reward for order #{order.pk}')
                    messages.success(request, f'₹{points} reward points given to {order.customer.get_full_name() or order.customer.username}.')
        except (ValueError, TypeError):
            messages.error(request, 'Invalid points value.')

    return redirect('distributors:order_detail', pk=order_pk)


@distributor_required
def delivery_zones(request):
    """Manage delivery zones and assign customers to zones."""
    from distributors.models import DeliveryZone, CustomerZone
    dist = request.user.distributor_profile
    zones = DeliveryZone.objects.filter(distributor=dist)
    customers = dist.customers.filter(is_active=True, is_deleted=False).order_by('username')

    # Build customer→zone map
    cz_map = {cz.customer_id: cz.zone_id for cz in CustomerZone.objects.filter(distributor=dist)}

    # Attach zone_id to each customer for template
    customers_with_zones = []
    for c in customers:
        customers_with_zones.append({
            'user': c,
            'zone_id': cz_map.get(c.pk),
        })

    if request.method == 'POST':
        action = request.POST.get('action', '')

        if action == 'add_zone':
            name = request.POST.get('zone_name', '').strip()
            charge = request.POST.get('zone_charge', '0').strip()
            free_above = request.POST.get('zone_free_above', '0').strip()
            pincodes = request.POST.get('zone_pincodes', '').strip()
            if name:
                DeliveryZone.objects.get_or_create(
                    distributor=dist, name=name,
                    defaults={
                        'delivery_charge': charge or 0,
                        'free_delivery_above': free_above or 0,
                        'pincodes': pincodes,
                    }
                )
                messages.success(request, f'Zone "{name}" created.')
            else:
                messages.error(request, 'Zone name is required.')

        elif action == 'delete_zone':
            zone_id = request.POST.get('zone_id')
            DeliveryZone.objects.filter(pk=zone_id, distributor=dist).delete()
            messages.success(request, 'Zone deleted.')

        elif action == 'edit_zone':
            zone_id = request.POST.get('zone_id')
            zone = DeliveryZone.objects.filter(pk=zone_id, distributor=dist).first()
            if zone:
                zone.name = request.POST.get('zone_name', zone.name).strip()
                zone.delivery_charge = request.POST.get('zone_charge', zone.delivery_charge) or 0
                zone.free_delivery_above = request.POST.get('zone_free_above', 0) or 0
                zone.pincodes = request.POST.get('zone_pincodes', '').strip()
                zone.save()
                messages.success(request, f'Zone "{zone.name}" updated.')

        elif action == 'assign_customers':
            # Bulk assign customers to zones
            for customer in customers:
                zone_id = request.POST.get(f'zone_{customer.pk}', '').strip()
                if zone_id:
                    zone = DeliveryZone.objects.filter(pk=zone_id, distributor=dist).first()
                    if zone:
                        CustomerZone.objects.update_or_create(
                            customer=customer, distributor=dist,
                            defaults={'zone': zone}
                        )
                else:
                    # Remove zone assignment
                    CustomerZone.objects.filter(customer=customer, distributor=dist).delete()
            messages.success(request, 'Customer zones updated.')

        return redirect('distributors:delivery_zones')

    return render(request, 'distributors/delivery_zones.html', {
        'dist': dist,
        'zones': zones,
        'customers': customers_with_zones,
    })
