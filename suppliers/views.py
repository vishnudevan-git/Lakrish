from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db.models import Sum
from products.models import Product, ProductVariant
from products.forms import ProductForm, VariantFormSet
from orders.models import OrderItem
from .models import Supplier


def supplier_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        allowed = request.user.get_roles_list()
        if 'supplier' not in allowed:
            return redirect('accounts:login')
        request.session['active_role'] = 'supplier'
        try:
            supplier = request.user.supplier_profile
            if supplier.status != 'approved':
                return render(request, 'suppliers/pending.html', {'supplier': supplier})
        except Supplier.DoesNotExist:
            messages.error(request, 'Your supplier profile is missing. Please contact admin to create it.')
            return redirect('accounts:pick_role')
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


def _save_image_from_url(product, url):
    """Download image from URL and save to product."""
    try:
        import urllib.request
        from django.core.files.base import ContentFile
        import os
        with urllib.request.urlopen(url, timeout=5) as resp:
            data = resp.read()
        ext = '.jpg'
        fname = f"{product.name.replace(' ', '_').lower()[:30]}{ext}"
        product.image.save(fname, ContentFile(data), save=True)
    except Exception:
        pass  # silently skip if image fetch fails


@supplier_required
def update_address(request):
    if request.method == 'POST':
        supplier = request.user.supplier_profile
        supplier.address = request.POST.get('address', '').strip()
        supplier.save(update_fields=['address'])
        messages.success(request, 'Pickup address updated.')
    return redirect('suppliers:dashboard')


@supplier_required
def dashboard(request):
    supplier = request.user.supplier_profile
    products = Product.objects.filter(supplier=supplier, is_deleted=False).prefetch_related('variants')
    recent_orders = OrderItem.objects.filter(
        product__supplier=supplier
    ).select_related('order', 'product', 'variant').order_by('-order__created_at')[:10]
    total_earnings = OrderItem.objects.filter(
        product__supplier=supplier, order__status='delivered'
    ).aggregate(total=Sum('price'))['total'] or 0
    return render(request, 'suppliers/dashboard.html', {
        'supplier': supplier,
        'products': products,
        'recent_orders': recent_orders,
        'total_earnings': total_earnings,
        'product_count': products.count(),
    })


@supplier_required
def product_list(request):
    supplier = request.user.supplier_profile
    category_filter = request.GET.get('category', '')
    status_filter = request.GET.get('status', '')
    products = Product.objects.filter(supplier=supplier, is_deleted=False).prefetch_related('variants').order_by('-created_at')
    if category_filter:
        products = products.filter(category_id=category_filter)
    if status_filter:
        products = products.filter(status=status_filter)

    # Deduplicate variants per product (keep latest by label)
    from products.models import Category
    categories = Category.objects.filter(products__supplier=supplier).distinct().order_by('name')

    # Build deduplicated variant display per product
    products_with_variants = []
    for p in products:
        seen_labels = {}
        for v in p.variants.filter(is_active=True).order_by('unit_grams', 'selling_price'):
            if v.label not in seen_labels:
                seen_labels[v.label] = v
        # Use stored pricing_mode field directly
        p.display_variants = list(seen_labels.values())
        # pricing_mode is now stored on the model — no need to guess
        products_with_variants.append(p)

    return render(request, 'suppliers/product_list.html', {
        'products': products_with_variants,
        'categories': categories,
        'category_filter': category_filter,
        'status_filter': status_filter,
        'status_choices': Product.STATUS_CHOICES,
    })


@supplier_required
def product_add(request):
    supplier = request.user.supplier_profile
    form = ProductForm(request.POST or None, request.FILES or None)
    formset = VariantFormSet(request.POST or None, prefix='variants')
    if request.method == 'POST' and form.is_valid():
        product = form.save(commit=False)
        product.supplier = supplier

        # Auto-approve only if this supplier has their OWN distributor profile
        own_distributor = None
        try:
            if 'distributor' in request.user.get_roles_list():
                own_distributor = request.user.distributor_profile
        except Exception:
            own_distributor = None

        if own_distributor:
            product.status = 'pending'  # still needs admin approval for other distributors
            product.charges_confirmed = True  # skip stockist step
        else:
            product.status = 'pending'

        product.show_mrp = request.POST.get('show_mrp_field') == 'true'
        product.allow_loose_distribution = request.POST.get('allow_loose_distribution') == '1'
        product.save()
        # Handle web image URL if no file uploaded
        if not request.FILES.get('image'):
            image_url = request.POST.get('image_url', '').strip()
            if image_url:
                _save_image_from_url(product, image_url)
        # Save variants from formset (generated by JS)
        if formset.is_valid():
            formset.instance = product
            formset.save()
        # Sync stocks from master
        if product.master_stock_grams:
            product.sync_variant_stocks()

        if own_distributor:
            # List only in their own distributor store — other distributors need admin approval
            try:
                from admin_panel.views import _auto_list_product_for_single_distributor
                _auto_list_product_for_single_distributor(product, own_distributor)
            except Exception:
                pass
            messages.success(request, 'Product added and listed in your distributor store.')
        else:
            messages.success(request, 'Product submitted for admin approval.')
        return redirect('suppliers:product_list')
    return render(request, 'suppliers/product_form.html', {
        'form': form, 'formset': formset, 'title': 'Add Product',
        'existing_variants_json': '[]',
    })


@supplier_required
def product_edit(request, pk):
    supplier = request.user.supplier_profile
    product = get_object_or_404(Product, pk=pk, supplier=supplier)
    form = ProductForm(request.POST or None, request.FILES or None, instance=product)
    formset = VariantFormSet(request.POST or None, instance=product, prefix='variants')
    if request.method == 'POST' and form.is_valid():
        product = form.save()
        product.show_mrp = request.POST.get('show_mrp_field') == 'true'
        product.allow_loose_distribution = request.POST.get('allow_loose_distribution') == '1'
        product.save(update_fields=['show_mrp', 'allow_loose_distribution'])
        # Handle web image URL if no file uploaded
        if not request.FILES.get('image'):
            image_url = request.POST.get('image_url', '').strip()
            if image_url:
                _save_image_from_url(product, image_url)
        from products.models import ProductVariant
        # Delete ALL existing variants first to prevent stale/duplicate data
        ProductVariant.objects.filter(product=product).delete()
        # Rebuild POST data treating all variants as new (INITIAL_FORMS=0)
        post_data = request.POST.copy()
        post_data['variants-INITIAL_FORMS'] = '0'
        # Remove any DELETE fields and id fields so formset treats all as new
        total = int(post_data.get('variants-TOTAL_FORMS', 0))
        for i in range(total):
            post_data[f'variants-{i}-id'] = ''
        clean_formset = VariantFormSet(post_data, instance=product, prefix='variants')
        if clean_formset.is_valid():
            clean_formset.save()
        if product.master_stock_grams and product.pricing_mode == 'auto':
            product.sync_variant_stocks()
        messages.success(request, 'Product updated.')
        return redirect('suppliers:product_list')

    import json
    existing_variants = json.dumps(list(
        product.variants.filter(is_active=True, unit_grams__gt=0)
        .values('label', 'unit_grams', 'selling_price', 'mrp')
    ), default=str)

    return render(request, 'suppliers/product_form.html', {
        'form': form, 'formset': formset, 'title': 'Edit Product',
        'existing_variants_json': existing_variants,
        'product': product,
    })


@supplier_required
def product_delete(request, pk):
    supplier = request.user.supplier_profile
    product = get_object_or_404(Product, pk=pk, supplier=supplier, is_deleted=False)
    if request.method == 'POST':
        product.soft_delete()
        messages.success(request, f'"{product.name}" removed from your catalogue.')
        return redirect('suppliers:product_list')
    return render(request, 'suppliers/product_confirm_delete.html', {'product': product})


@supplier_required
def stock_manage(request):
    """Supplier can update stock for all their variants from one page."""
    supplier = request.user.supplier_profile
    variants = ProductVariant.objects.filter(
        product__supplier=supplier, is_active=True
    ).select_related('product').order_by('product__name', 'selling_price')

    if request.method == 'POST':
        for variant in variants:
            key = f'stock_{variant.pk}'
            if key in request.POST:
                try:
                    new_stock = int(request.POST[key])
                    if new_stock >= 0:
                        variant.stock = new_stock
                        variant.save(update_fields=['stock'])
                except ValueError:
                    pass
        messages.success(request, 'Stock updated.')
        return redirect('suppliers:stock_manage')

    return render(request, 'suppliers/stock_manage.html', {'variants': variants})


@supplier_required
def orders(request):
    supplier = request.user.supplier_profile
    order_items = OrderItem.objects.filter(
        product__supplier=supplier
    ).select_related('order', 'product', 'variant').order_by('-order__created_at')
    return render(request, 'suppliers/orders.html', {'order_items': order_items})


@supplier_required
def earnings(request):
    supplier = request.user.supplier_profile
    from payments.models import Commission
    commissions = Commission.objects.filter(
        supplier=supplier
    ).select_related('order_item__product', 'order_item__variant').order_by('-id')
    total = commissions.aggregate(total=Sum('amount'))['total'] or 0
    return render(request, 'suppliers/earnings.html', {'commissions': commissions, 'total': total})


@supplier_required
def price_history(request):
    """Supplier sees price history for all their variants."""
    supplier = request.user.supplier_profile
    from products.models import VariantPriceHistory
    product_id = request.GET.get('product')
    products = Product.objects.filter(supplier=supplier, status='approved')

    history = VariantPriceHistory.objects.filter(
        variant__product__supplier=supplier
    ).select_related('variant__product').order_by('-changed_at')

    if product_id:
        history = history.filter(variant__product_id=product_id)

    return render(request, 'suppliers/price_history.html', {
        'history': history,
        'products': products,
        'selected_product': product_id,
    })


@supplier_required
def bulk_image_upload(request):
    """Supplier uploads images for multiple products at once."""
    supplier = request.user.supplier_profile
    products = Product.objects.filter(supplier=supplier, is_deleted=False).order_by('name')
    if request.method == 'POST':
        updated = 0
        for product in products:
            key = f'image_{product.pk}'
            if key in request.FILES:
                product.image = request.FILES[key]
                product.save(update_fields=['image'])
                updated += 1
        messages.success(request, f'{updated} product image(s) updated.')
        return redirect('suppliers:bulk_image_upload')
    return render(request, 'suppliers/bulk_image_upload.html', {'products': products})


@supplier_required
def payout_history(request):
    """Supplier sees their commission payout history."""
    from payments.models import Commission
    supplier = request.user.supplier_profile
    commissions = Commission.objects.filter(
        supplier=supplier
    ).select_related('order_item__order', 'order_item__product').order_by('-id')
    total_earned = commissions.aggregate(t=Sum('amount'))['t'] or 0
    paid = commissions.filter(order_item__order__status='delivered').aggregate(t=Sum('amount'))['t'] or 0
    return render(request, 'suppliers/payout_history.html', {
        'commissions': commissions,
        'total_earned': total_earned,
        'paid': paid,
        'pending': total_earned - paid,
    })


@supplier_required
def bulk_upload(request):
    supplier = request.user.supplier_profile
    if request.method == 'POST' and 'excel_file' in request.FILES:
        excel_file = request.FILES['excel_file']
        if not excel_file.name.endswith(('.xlsx', '.xls')):
            messages.error(request, 'Please upload a valid Excel file.')
            return redirect('suppliers:bulk_upload')
        
        try:
            import openpyxl
            wb = openpyxl.load_workbook(excel_file)
            sheet = wb.active
            
            from products.models import Product, ProductVariant, Category
            
            # Skip header row (row 1), start from row 2
            count = 0
            for row in sheet.iter_rows(min_row=2, values_only=True):
                if not row[0]: # Skip empty rows
                    continue
                    
                # Expected columns: Category Slug, Product Name, Description, Variant Label, MRP, Selling Price, Stock
                cat_slug = str(row[0]).strip()
                name = str(row[1]).strip()
                description = str(row[2] or '').strip()
                variant_label = str(row[3]).strip()
                
                try:
                    mrp = float(row[4] or 0)
                    selling_price = float(row[5] or 0)
                    stock = int(row[6] or 0)
                except (ValueError, TypeError):
                    continue # Skip row on invalid number
                
                try:
                    category = Category.objects.get(slug=cat_slug)
                except Category.DoesNotExist:
                    continue # Skip if category not found
                
                # Create or get Product
                product, created = Product.objects.get_or_create(
                    supplier=supplier,
                    name=name,
                    category=category,
                    defaults={'description': description, 'status': 'pending'}
                )
                
                # Create Variant
                ProductVariant.objects.create(
                    product=product,
                    label=variant_label,
                    mrp=mrp,
                    selling_price=selling_price,
                    stock=stock
                )
                count += 1
                
            messages.success(request, f'Successfully imported {count} product variants!')
            return redirect('suppliers:product_list')
            
        except Exception as e:
            messages.error(request, f'Error processing file: {str(e)}')
            return redirect('suppliers:bulk_upload')
            
    return render(request, 'suppliers/bulk_upload.html')


@supplier_required
def download_bulk_template(request):
    import openpyxl
    from django.http import HttpResponse
    
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Bulk Upload Template"
    
    headers = ['Category Slug', 'Product Name', 'Description', 'Variant Label (e.g. 1kg)', 'MRP', 'Selling Price', 'Initial Stock']
    ws.append(headers)
    ws.append(['dry-fruits', 'Premium Almonds', 'High quality almonds', '500g', 800, 650, 50])
    
    response = HttpResponse(content_type='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    response['Content-Disposition'] = 'attachment; filename="lakrish_bulk_template.xlsx"'
    wb.save(response)
    return response


@supplier_required
def toggle_pricing_mode(request, pk):
    from django.http import JsonResponse
    supplier = request.user.supplier_profile
    product = get_object_or_404(Product, pk=pk, supplier=supplier)
    if request.method == 'POST':
        new_mode = 'manual' if product.pricing_mode == 'auto' else 'auto'
        product.pricing_mode = new_mode
        product.save(update_fields=['pricing_mode'])
        # If switching to auto, recalculate prices from master
        if new_mode == 'auto' and product.master_stock_grams:
            product.sync_variant_stocks()
        return JsonResponse({'mode': new_mode})
    return JsonResponse({'error': 'POST required'}, status=405)


@supplier_required
def telegram_link(request):
    """Show Telegram bot link instructions and current status."""
    user = request.user
    return render(request, 'suppliers/telegram_link.html', {
        'linked': bool(user.telegram_id),
        'telegram_id': user.telegram_id,
    })


@supplier_required
def storefront(request):
    """Supplier sees a customer-style view of only their own approved products."""
    supplier = request.user.supplier_profile
    products = Product.objects.filter(
        supplier=supplier, status='approved', is_deleted=False
    ).prefetch_related('variants').order_by('name')
    return render(request, 'suppliers/storefront.html', {
        'supplier': supplier,
        'products': products,
    })


@supplier_required
def search_images(request):
    """Search product images using DuckDuckGo + Wikimedia fallback. No API key needed."""
    from django.http import JsonResponse
    import urllib.request, urllib.parse, json as _json, re

    q = request.GET.get('q', '').strip()
    if not q:
        return JsonResponse([], safe=False)

    results = []
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'Accept-Language': 'en-US,en;q=0.9',
    }

    # 1. DuckDuckGo image search (unofficial, no key needed)
    try:
        # First get vqd token
        search_url = f'https://duckduckgo.com/?q={urllib.parse.quote(q)}&iax=images&ia=images'
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=6) as resp:
            html = resp.read().decode('utf-8', errors='ignore')
        vqd_match = re.search(r'vqd=(["\'])([^"\']+)\1', html)
        if not vqd_match:
            vqd_match = re.search(r'vqd=([\d-]+)', html)
        if vqd_match:
            vqd = vqd_match.group(2) if vqd_match.lastindex >= 2 else vqd_match.group(1)
            img_params = urllib.parse.urlencode({
                'l': 'us-en', 'o': 'json', 'q': q, 'vqd': vqd,
                'f': ',,,,,', 'p': '1',
            })
            img_url = f'https://duckduckgo.com/i.js?{img_params}'
            req2 = urllib.request.Request(img_url, headers={**headers, 'Referer': 'https://duckduckgo.com/'})
            with urllib.request.urlopen(req2, timeout=6) as resp2:
                data = _json.loads(resp2.read())
            for item in data.get('results', [])[:8]:
                thumb = item.get('thumbnail') or item.get('image', '')
                full  = item.get('image', thumb)
                title = item.get('title', q)
                if thumb:
                    results.append({'url': full, 'thumb': thumb, 'title': title})
    except Exception:
        pass

    # 2. Fallback: Wikimedia Commons
    if not results:
        try:
            params = urllib.parse.urlencode({
                'action': 'query', 'generator': 'search',
                'gsrnamespace': 6, 'gsrsearch': f'File:{q} food',
                'gsrlimit': 8, 'prop': 'imageinfo',
                'iiprop': 'url', 'iiurlwidth': 300,
                'format': 'json', 'origin': '*',
            })
            req = urllib.request.Request(
                f'https://commons.wikimedia.org/w/api.php?{params}',
                headers={'User-Agent': 'LaKrishMart/1.0'}
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                data = _json.loads(resp.read())
            for page in data.get('query', {}).get('pages', {}).values():
                info = page.get('imageinfo', [{}])[0]
                url  = info.get('url', '')
                if url and any(url.lower().endswith(ext) for ext in ('.jpg', '.jpeg', '.png', '.webp')):
                    results.append({
                        'url': url, 'thumb': url,
                        'title': page.get('title', '').replace('File:', ''),
                    })
        except Exception:
            pass

    return JsonResponse(results[:8], safe=False)


@supplier_required
def restock_requests(request):
    """Supplier sees restock requests from distributors for their products."""
    from distributors.models import RestockRequest
    supplier = request.user.supplier_profile
    status_filter = request.GET.get('status', 'pending')

    requests_qs = RestockRequest.objects.filter(
        variant__product__supplier=supplier
    ).select_related(
        'variant__product', 'distributor'
    ).order_by('-requested_at')

    if status_filter:
        requests_qs = requests_qs.filter(status=status_filter)

    if request.method == 'POST':
        req_id = request.POST.get('req_id')
        action = request.POST.get('action')
        try:
            r = RestockRequest.objects.get(pk=req_id, variant__product__supplier=supplier)
            if action == 'dispatch':
                tracking = request.POST.get('tracking_info', '').strip()
                r.status = 'in_transit'
                r.tracking_info = tracking
                r.save()
                messages.success(request, f'Request #{req_id} marked as dispatched. Tracking: {tracking or "—"}')
            elif action == 'reject':
                r.status = 'rejected'
                r.save()
                messages.warning(request, f'Request #{req_id} rejected.')
        except RestockRequest.DoesNotExist:
            messages.error(request, 'Request not found.')
        return redirect('suppliers:restock_requests')

    pending_count = RestockRequest.objects.filter(
        variant__product__supplier=supplier, status='pending'
    ).count()

    return render(request, 'suppliers/restock_requests.html', {
        'requests': requests_qs,
        'status_filter': status_filter,
        'status_choices': RestockRequest.STATUS_CHOICES,
        'pending_count': pending_count,
    })
