from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.db import models, transaction
from cart.models import Cart
from payments.models import Payment, Commission, resolve_commission
from .models import Order, OrderItem


def customer_required(view_func):
    def wrapper(request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect('accounts:login')
        allowed = request.user.get_roles_list()
        if 'customer' not in allowed:
            return redirect('accounts:login')
        request.session['active_role'] = 'customer'
        return view_func(request, *args, **kwargs)
    wrapper.__name__ = view_func.__name__
    return wrapper


@customer_required
def checkout(request):
    distributor = request.user.distributor
    if not distributor:
        messages.error(request, 'You need a distributor to place orders. Please register with a distributor invite code.')
        return redirect('products:home')
    cart_items = Cart.objects.filter(customer=request.user).select_related(
        'variant__product__supplier'
    )
    if not cart_items.exists():
        messages.warning(request, 'Your cart is empty.')
        return redirect('cart:cart')

    # Calculate totals using distributor prices
    # Pre-compute per-item subtotals for template display (templates can't pass args)
    for item in cart_items:
        item.display_subtotal = item.subtotal(distributor)
    subtotal = sum(item.display_subtotal for item in cart_items)

    # Delivery charge — use customer's zone if assigned, else distributor default
    delivery_charge = distributor.delivery_charge if distributor else 0
    free_delivery_above = distributor.free_delivery_above if distributor else 0
    delivery_zone_name = ''

    if distributor and request.user.is_authenticated:
        from distributors.models import CustomerZone
        cz = CustomerZone.objects.filter(
            customer=request.user, distributor=distributor
        ).select_related('zone').first()
        if cz and cz.zone and cz.zone.is_active:
            delivery_charge = cz.zone.delivery_charge
            free_delivery_above = cz.zone.free_delivery_above
            delivery_zone_name = cz.zone.name

    if free_delivery_above and subtotal >= free_delivery_above:
        delivery_charge = 0

    total = subtotal + delivery_charge

    # Saved addresses
    from accounts.models import CustomerAddress
    saved_addresses = CustomerAddress.objects.filter(user=request.user)

    if request.method == 'POST':
        address_id = request.POST.get('address_id', '').strip()
        address = request.POST.get('address', '').strip()
        phone = request.POST.get('phone', '').strip()
        payment_method = request.POST.get('payment_method', 'cod')

        if address_id:
            addr_obj = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
            address = addr_obj.get_full_address()
            if not phone:
                phone = addr_obj.phone
        else:
            door_number = request.POST.get('door_number', '').strip()
            street_details = request.POST.get('street_details', '').strip()
            locality = request.POST.get('locality', '').strip()
            city = request.POST.get('city', '').strip()
            pincode = request.POST.get('pincode', '').strip()
            
            if door_number and street_details and locality and city and pincode:
                # Save as new address
                addr_obj = CustomerAddress.objects.create(
                    user=request.user,
                    label=request.POST.get('label', 'Home'),
                    name=request.POST.get('name', request.user.get_full_name() or request.user.username),
                    phone=phone,
                    door_number=door_number,
                    street_details=street_details,
                    locality=locality,
                    city=city,
                    pincode=pincode,
                    google_map_link=request.POST.get('google_map_link', ''),
                    is_default=True
                )
                address = addr_obj.get_full_address()
        if not address or not phone:
            messages.error(request, 'Address and phone are required.')
            return render(request, 'orders/checkout.html', {
                'cart_items': cart_items, 'subtotal': subtotal,
                'delivery_charge': delivery_charge, 'total': total,
                'distributor': distributor,
                'saved_addresses': saved_addresses,
            })


        try:
            with transaction.atomic():
                # Apply reward redemption if requested
                redeem_pts = int(request.POST.get('redeem_points', 0) or 0)
                reward_discount = 0
                if redeem_pts > 0 and distributor:
                    from distributors.rewards import redeem_points as do_redeem, get_redeemable_info
                    r_info = get_redeemable_info(request.user, distributor, subtotal)
                    if r_info and r_info.get('can_redeem'):
                        redeem_pts = min(redeem_pts, r_info['max_points'])
                        reward_discount = do_redeem(request.user, distributor, redeem_pts)
                        total = max(0, total - reward_discount)

                order = Order.objects.create(
                customer=request.user,
                distributor=distributor,
                subtotal=subtotal,
                delivery_charge=delivery_charge,
                total_amount=total,
                address=address,
                phone=phone,
            )

            # Check distributor stock availability per item
            from distributors.models import DistributorStock
            from distributors.models import DistributorLooseStock

            stock_map = {
                s.variant_id: s
                for s in DistributorStock.objects.select_for_update().filter(
                    distributor=distributor
                )
            }
            loose_map = {
                ls.product_id: ls
                for ls in DistributorLooseStock.objects.select_for_update().filter(
                    distributor=distributor
                )
            }

            def available_qty(item):
                """Total available from packed stock + loose stock."""
                packed = stock_map.get(item.variant_id)
                packed_qty = packed.quantity if packed else 0
                loose = loose_map.get(item.variant.product_id)
                loose_qty = loose.available_units(item.variant) if loose else 0
                return packed_qty + loose_qty

            all_from_dist_stock = all(
                available_qty(item) >= item.quantity for item in cart_items
            )
            any_from_dist_stock = any(
                available_qty(item) > 0 for item in cart_items
            )

            def consume_item(item, qty):
                """Consume qty from packed first, then loose."""
                from distributors.models import consume_stock_fifo
                packed = stock_map.get(item.variant_id)
                packed_qty = packed.quantity if packed else 0
                from_packed = min(packed_qty, qty)
                from_loose = qty - from_packed
                if from_packed > 0:
                    try:
                        consume_stock_fifo(distributor, item.variant, from_packed)
                    except ValueError:
                        pass
                if from_loose > 0:
                    loose = loose_map.get(item.variant.product_id)
                    if loose:
                        loose.deduct(item.variant, from_loose)

            if all_from_dist_stock:
                order.fulfillment_source = 'distributor_stock'
                order.status = 'at_distributor'
                order.save()
                for item in cart_items:
                    consume_item(item, item.quantity)
            elif distributor.allow_partial_shipment and any_from_dist_stock:
                order.fulfillment_source = 'distributor_stock'
                order.status = 'at_distributor'
                order.is_partial_shipment = True
                order.save()
                for item in cart_items:
                    avail = available_qty(item)
                    if avail >= item.quantity:
                        consume_item(item, item.quantity)
                        item._fulfillment_status = 'shipped'
                    elif avail > 0:
                        consume_item(item, avail)
                        item._fulfillment_status = 'shipped'
                    else:
                        item._fulfillment_status = 'backordered'
            else:
                order.fulfillment_source = 'supplier'
                order.save()

            for item in cart_items:
                # Lock the variant row to prevent concurrent stock deduction
                from products.models import ProductVariant, Product
                variant = ProductVariant.objects.select_for_update().get(pk=item.variant_id)
                product = variant.product
                supplier = product.supplier

                # Get distributor price
                unit_price = item.unit_price(distributor)
                # Admin price = base variant price (what admin charges distributor)
                base_price = variant.selling_price
                if distributor:
                    dvp = variant.dist_prices.filter(distributor=distributor, is_active=True).first()
                    if dvp:
                        base_price = dvp.base_price

                # Validate stock is still sufficient
                if variant.stock < item.quantity:
                    raise ValueError(
                        f'Insufficient stock for {variant}. '
                        f'Available: {variant.stock}, requested: {item.quantity}'
                    )

                item_fulfillment = getattr(item, '_fulfillment_status', 'pending')

                order_item = OrderItem.objects.create(
                    order=order,
                    product=product,
                    variant=variant,
                    variant_label=variant.label,
                    quantity=item.quantity,
                    price=unit_price,
                    base_price=base_price,
                    mrp=variant.mrp,
                    fulfillment_status=item_fulfillment,
                )

                # Reduce stock (row is locked, safe from concurrent reads)
                variant.stock = variant.stock - item.quantity
                variant.save(update_fields=['stock'])

                # If product uses master stock, lock product row then deduct
                if variant.unit_grams and product.master_stock_grams:
                    product = Product.objects.select_for_update().get(pk=product.pk)
                    grams_used = item.quantity * variant.unit_grams
                    product.master_stock_grams = max(0, product.master_stock_grams - grams_used)
                    product.save(update_fields=['master_stock_grams'])
                    product.sync_variant_stocks()

                # Commission for supplier
                rate, fixed, rule_type = resolve_commission(product, supplier, variant.selling_price)
                if rate:
                    comm_amount = item.quantity * base_price * rate / 100
                elif fixed:
                    comm_amount = fixed * item.quantity
                else:
                    comm_amount = 0
                Commission.objects.create(
                    supplier=supplier,
                    order_item=order_item,
                    rule_type=rule_type or 'none',
                    commission_rate=rate or 0,
                    fixed_amount=fixed or 0,
                    amount=comm_amount,
                )

            Payment.objects.create(
                order=order,
                amount=total,
                payment_method=payment_method,
                status='pending' if payment_method == 'cod' else 'paid',
            )

            # Link reward transaction to this order if points were redeemed
            if reward_discount > 0:
                from distributors.reward_models import RewardTransaction, RewardPoints
                rp = RewardPoints.objects.filter(customer=request.user, distributor=distributor).first()
                if rp:
                    RewardTransaction.objects.filter(
                        reward=rp, transaction_type='redeemed', order__isnull=True
                    ).order_by('-created_at').first()
                    # Update the latest redeemed transaction with the order
                    tx = rp.transactions.filter(transaction_type='redeemed', order__isnull=True).order_by('-created_at').first()
                    if tx:
                        tx.order = order
                        tx.save(update_fields=['order'])

            cart_items.delete()

        except ValueError as e:
            messages.error(request, f'Could not place order: {e}. Please review your cart and try again.')
            return redirect('cart:cart')

        messages.success(request, f'Order #{order.id} placed successfully!')
        return redirect('orders:order_detail', pk=order.id)

    from distributors.rewards import get_redeemable_info
    reward_info = get_redeemable_info(request.user, distributor, subtotal) if distributor else None
    if reward_info:
        reward_info['rate_num'] = reward_info.get('rate', '10 pts = ₹1').split()[0]

    return render(request, 'orders/checkout.html', {
        'cart_items': cart_items,
        'subtotal': subtotal,
        'delivery_charge': delivery_charge,
        'total': total,
        'distributor': distributor,
        'saved_addresses': saved_addresses,
        'reward_info': reward_info,
        'delivery_zone_name': delivery_zone_name,
    })


@customer_required
def order_list(request):
    from django.core.paginator import Paginator
    from django.conf import settings
    orders = Order.objects.filter(customer=request.user).order_by('-created_at')
    paginator = Paginator(orders, getattr(settings, 'ORDERS_PER_PAGE', 20))
    page = paginator.get_page(request.GET.get('page'))

    # Reward points balance
    reward_balance = None
    if request.user.distributor:
        try:
            from distributors.reward_models import RewardPoints
            reward_balance = RewardPoints.objects.filter(
                customer=request.user, distributor=request.user.distributor
            ).first()
        except Exception:
            pass

    return render(request, 'orders/order_list.html', {
        'orders': page, 'page_obj': page,
        'reward_balance': reward_balance,
    })


@customer_required
def order_detail(request, pk):
    order = get_object_or_404(Order, pk=pk, customer=request.user)
    return render(request, 'orders/order_detail.html', {'order': order})


@customer_required
def reorder(request, pk):
    """Re-add all items from a past order to cart."""
    from cart.models import Cart
    order = get_object_or_404(Order, pk=pk, customer=request.user)
    added = 0
    for item in order.items.all():
        if item.variant and item.variant.is_in_stock():
            Cart.objects.update_or_create(
                customer=request.user, variant=item.variant,
                defaults={'quantity': item.quantity}
            )
            added += 1
    if added:
        messages.success(request, f'{added} item(s) added to cart.')
    else:
        messages.warning(request, 'No items could be added (out of stock).')
    return redirect('cart:cart')



@customer_required
def order_edit(request, pk):
    """Customer can edit a pending order — change qty, remove items, change address."""
    order = get_object_or_404(Order, pk=pk, customer=request.user)
    if order.status != 'pending':
        messages.error(request, 'This order can no longer be edited.')
        return redirect('orders:order_detail', pk=pk)

    from accounts.models import CustomerAddress
    saved_addresses = CustomerAddress.objects.filter(user=request.user)

    if request.method == 'POST':
        action = request.POST.get('action')

        if action == 'update_address':
            address_id = request.POST.get('address_id')
            if address_id:
                addr = get_object_or_404(CustomerAddress, pk=address_id, user=request.user)
                order.address = addr.get_full_address()
                order.phone = addr.phone
            else:
                order.address = request.POST.get('address', order.address).strip()
                order.phone = request.POST.get('phone', order.phone).strip()
            order.save(update_fields=['address', 'phone'])
            messages.success(request, 'Address updated.')

        elif action == 'update_qty':
            item_id = request.POST.get('item_id')
            qty = int(request.POST.get('quantity', 1))
            item = get_object_or_404(OrderItem, pk=item_id, order=order)
            if qty < 1:
                item.delete()
                messages.success(request, 'Item removed.')
            else:
                item.quantity = qty
                item.save(update_fields=['quantity'])
                messages.success(request, 'Quantity updated.')
            _recalculate_order(order)

        elif action == 'remove_item':
            item_id = request.POST.get('item_id')
            item = get_object_or_404(OrderItem, pk=item_id, order=order)
            item.delete()
            messages.success(request, 'Item removed.')
            _recalculate_order(order)
            if not order.items.exists():
                order.status = 'cancelled'
                order.save(update_fields=['status'])
                messages.warning(request, 'Order cancelled — no items remaining.')
                return redirect('orders:order_list')

        return redirect('orders:order_edit', pk=pk)

    return render(request, 'orders/order_edit.html', {
        'order': order,
        'saved_addresses': saved_addresses,
    })


def _recalculate_order(order):
    """Recalculate order subtotal and total after item changes."""
    from decimal import Decimal
    subtotal = sum(item.price * item.quantity for item in order.items.all())
    order.subtotal = subtotal
    order.total_amount = subtotal + order.delivery_charge
    order.save(update_fields=['subtotal', 'total_amount'])
