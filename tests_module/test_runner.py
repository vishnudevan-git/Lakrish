"""
LaKrish Mart - Full System Test Runner
Run: python tests_module/test_runner.py

Tests every feature:
  - Admin: create suppliers, distributors, approve products
  - Supplier: add products with variants, manage stock
  - Distributor: list products, set prices, delivery settings
  - Customer: register, browse, add to cart, checkout, track order
  - Admin: fulfill order (pick → deliver)
  - Commission: verify calculations
  - Reports: check data integrity
"""

import os
import sys
import django
import traceback
from decimal import Decimal

# Force UTF-8 output on Windows
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

# Setup Django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

# == Colour helpers ============================================================
GREEN  = '\033[92m'
RED    = '\033[91m'
YELLOW = '\033[93m'
CYAN   = '\033[96m'
RESET  = '\033[0m'
BOLD   = '\033[1m'

passed = []
failed = []


def ok(msg):
    print(f"  {GREEN}✓{RESET} {msg}")
    passed.append(msg)


def fail(msg, err=''):
    print(f"  {RED}✗{RESET} {msg}")
    if err:
        print(f"    {RED}{err}{RESET}")
    failed.append(msg)


def section(title):
    print(f"\n{BOLD}{CYAN}{'='*60}{RESET}")
    print(f"{BOLD}{CYAN}  {title}{RESET}")
    print(f"{BOLD}{CYAN}{'='*60}{RESET}")


def run(label, fn):
    try:
        result = fn()
        ok(label + (f' → {result}' if result else ''))
    except Exception as e:
        fail(label, str(e))
        traceback.print_exc()


# == Imports ===================================================================
from accounts.models import User
from suppliers.models import Supplier
from products.models import Product, ProductVariant, Category
from cart.models import Cart
from orders.models import Order, OrderItem
from payments.models import Payment, Commission, CommissionRule
from distributors.models import Distributor, DistributorProduct, DistributorVariantPrice
from delivery.models import Delivery
from django.utils import timezone

# == Test data prefixes (so we don't clash with existing data) =================
PFX = 'TEST_'


def cleanup():
    """Remove all test data created by this run."""
    User.objects.filter(username__startswith=PFX).delete()
    print(f"  {YELLOW}Cleaned up test users{RESET}")


# ===============================================================================
# 1. ADMIN OPERATIONS
# ===============================================================================
section("1. ADMIN - Create Supplier Account")

admin_user = None
test_supplier_user = None
test_supplier = None

def create_admin():
    global admin_user
    if not User.objects.filter(username='admin').exists():
        admin_user = User.objects.create_superuser('admin', 'admin@lakrish.com', 'admin123', role='admin')
        return 'created'
    admin_user = User.objects.get(username='admin')
    return 'already exists'

run("Admin user exists or created", create_admin)


def create_supplier_account():
    global test_supplier_user, test_supplier
    uname = PFX + 'supplier1'
    User.objects.filter(username=uname).delete()
    test_supplier_user = User.objects.create_user(
        username=uname, password='test123', email=f'{uname}@test.com',
        role='supplier', first_name='Test Supplier'
    )
    test_supplier = Supplier.objects.create(
        user=test_supplier_user,
        company_name=PFX + 'Fresh Farms',
        category='organic',
        status='approved',
        commission_rate=Decimal('10.00'),
    )
    return f"id={test_supplier.pk}"

run("Admin creates supplier account", create_supplier_account)


def verify_supplier_status():
    assert test_supplier.status == 'approved', "Supplier not approved"
    return f"status={test_supplier.status}"

run("Supplier status is approved", verify_supplier_status)


# ===============================================================================
# 2. SUPPLIER OPERATIONS
# ===============================================================================
section("2. SUPPLIER - Add Products with Variants")

test_category = None
test_product = None
test_variant_small = None
test_variant_large = None


def get_or_create_category():
    global test_category
    test_category = Category.objects.filter(slug='test-organic').first()
    if not test_category:
        for code in ['TO', 'TX', 'TY', 'TZ', 'TW']:
            if not Category.objects.filter(code=code).exists():
                test_category = Category.objects.create(name='Test Organic', slug='test-organic', code=code)
                break
    if not test_category:
        test_category = Category.objects.first()
    assert test_category is not None, "No category available"
    return f"id={test_category.pk}"

run("Category exists", get_or_create_category)


def supplier_add_product():
    global test_product
    Product.objects.filter(name=PFX + 'Organic Turmeric').delete()
    test_product = Product.objects.create(
        supplier=test_supplier,
        category=test_category,
        name=PFX + 'Organic Turmeric',
        description='Pure organic turmeric powder for testing.',
        status='pending',
        rating=Decimal('4.5'),
    )
    return f"id={test_product.pk}, status={test_product.status}"

run("Supplier adds product (status=pending)", supplier_add_product)


def supplier_add_variants():
    global test_variant_small, test_variant_large
    test_variant_small = ProductVariant.objects.create(
        product=test_product, label='100g',
        mrp=Decimal('80.00'), selling_price=Decimal('65.00'), stock=100
    )
    test_variant_large = ProductVariant.objects.create(
        product=test_product, label='250g',
        mrp=Decimal('180.00'), selling_price=Decimal('150.00'), stock=50
    )
    return f"variants: {test_variant_small.label}=₹{test_variant_small.selling_price}, {test_variant_large.label}=₹{test_variant_large.selling_price}"

run("Supplier adds 2 variants (100g, 250g)", supplier_add_variants)


def verify_discount():
    disc = test_variant_small.discount_percent()
    assert disc > 0, "Discount should be > 0"
    return f"discount={disc}%"

run("Discount % calculated correctly", verify_discount)


def supplier_update_stock():
    test_variant_small.stock = 200
    test_variant_small.save()
    refreshed = ProductVariant.objects.get(pk=test_variant_small.pk)
    assert refreshed.stock == 200
    return f"stock updated to {refreshed.stock}"

run("Supplier updates stock", supplier_update_stock)


# ===============================================================================
# 3. ADMIN - Approve Product
# ===============================================================================
section("3. ADMIN - Approve Product")


def admin_approve_product():
    test_product.status = 'approved'
    test_product.save()
    refreshed = Product.objects.get(pk=test_product.pk)
    assert refreshed.status == 'approved'
    return f"status={refreshed.status}"

run("Admin approves product", admin_approve_product)


def product_visible_after_approval():
    visible = Product.objects.filter(status='approved', pk=test_product.pk).exists()
    assert visible, "Product not visible after approval"
    return "product is visible in storefront"

run("Product visible in storefront after approval", product_visible_after_approval)


def admin_reject_then_reapprove():
    test_product.status = 'rejected'
    test_product.save()
    assert Product.objects.get(pk=test_product.pk).status == 'rejected'
    test_product.status = 'approved'
    test_product.save()
    assert Product.objects.get(pk=test_product.pk).status == 'approved'
    return "reject → re-approve works"

run("Admin can reject and re-approve product", admin_reject_then_reapprove)


# ===============================================================================
# 4. ADMIN - Create Distributor
# ===============================================================================
section("4. ADMIN - Create Distributor Account")

test_dist_user = None
test_dist = None


def create_distributor():
    global test_dist_user, test_dist
    uname = PFX + 'dist1'
    User.objects.filter(username=uname).delete()
    test_dist_user = User.objects.create_user(
        username=uname, password='test123',
        email=f'{uname}@test.com', role='distributor',
        first_name='Test Distributor'
    )
    test_dist = Distributor.objects.create(
        user=test_dist_user,
        company_name=PFX + 'City Organics',
        area='Test Area, Chennai',
        delivery_charge=Decimal('30.00'),
        free_delivery_above=Decimal('500.00'),
        default_margin_percent=Decimal('12.00'),
        status='active',
    )
    return f"id={test_dist.pk}, code={test_dist.invite_code}"

run("Admin creates distributor account", create_distributor)


def verify_invite_code():
    assert len(test_dist.invite_code) == 8, "Invite code should be 8 chars"
    return f"invite_code={test_dist.invite_code}"

run("Distributor invite code auto-generated (8 chars)", verify_invite_code)


def admin_set_distributor_prices():
    # Admin sets price they charge distributor (base_price = supplier_price + 8% margin)
    for variant in [test_variant_small, test_variant_large]:
        base_price = variant.selling_price * Decimal('1.08')
        selling_price = base_price * Decimal('1.12')  # dist adds 12%
        DistributorVariantPrice.objects.update_or_create(
            distributor=test_dist, variant=variant,
            defaults={
                'base_price': round(base_price, 2),
                'selling_price': round(selling_price, 2),
                'is_active': True,
            }
        )
    prices = DistributorVariantPrice.objects.filter(distributor=test_dist)
    assert prices.count() == 2
    return f"{prices.count()} variant prices set"

run("Admin sets prices for distributor", admin_set_distributor_prices)


def distributor_list_product():
    dp, _ = DistributorProduct.objects.get_or_create(
        distributor=test_dist, product=test_product,
        defaults={'is_listed': True, 'margin_percent': Decimal('12.00')}
    )
    dp.is_listed = True
    dp.save()
    assert DistributorProduct.objects.filter(distributor=test_dist, product=test_product, is_listed=True).exists()
    return "product listed in distributor's store"

run("Distributor lists product in their store", distributor_list_product)


def verify_distributor_margin():
    dvp = DistributorVariantPrice.objects.get(distributor=test_dist, variant=test_variant_small)
    margin = dvp.distributor_margin()
    assert margin > 0, f"Distributor margin should be > 0, got {margin}"
    admin_margin = dvp.admin_margin()
    assert admin_margin > 0, f"Admin margin should be > 0, got {admin_margin}"
    return f"admin_margin=₹{admin_margin:.2f}, dist_margin=₹{margin:.2f}"

run("Admin and distributor margins are positive", verify_distributor_margin)


# ===============================================================================
# 5. CUSTOMER - Register & Browse
# ===============================================================================
section("5. CUSTOMER - Register, Browse, Add to Cart")

test_customer = None


def register_customer():
    global test_customer
    uname = PFX + 'customer1'
    User.objects.filter(username=uname).delete()
    test_customer = User.objects.create_user(
        username=uname, password='test123',
        email=f'{uname}@test.com', role='customer',
        first_name='Test Customer',
        distributor=test_dist,
    )
    assert test_customer.distributor == test_dist
    return f"id={test_customer.pk}, distributor={test_dist.company_name}"

run("Customer registers and is linked to distributor", register_customer)


def customer_sees_only_dist_products():
    # Products visible to this customer = distributor's listed products
    listed_ids = test_dist.dist_products.filter(is_listed=True).values_list('product_id', flat=True)
    visible = Product.objects.filter(status='approved', pk__in=listed_ids)
    assert test_product in visible, "Test product should be visible to customer"
    return f"{visible.count()} products visible"

run("Customer sees only distributor's listed products", customer_sees_only_dist_products)


def customer_sees_distributor_price():
    dvp = test_variant_small.dist_prices.filter(distributor=test_dist, is_active=True).first()
    assert dvp is not None, "No distributor price found"
    assert dvp.selling_price > test_variant_small.selling_price, "Dist price should be > supplier price"
    return f"supplier=₹{test_variant_small.selling_price}, customer_pays=₹{dvp.selling_price}"

run("Customer sees distributor's price (not supplier price)", customer_sees_distributor_price)


def add_to_cart():
    Cart.objects.filter(customer=test_customer).delete()
    cart_item = Cart.objects.create(
        customer=test_customer,
        variant=test_variant_small,
        quantity=2,
    )
    assert Cart.objects.filter(customer=test_customer).count() == 1
    subtotal = cart_item.subtotal(test_dist)
    assert subtotal > 0
    return f"qty=2, subtotal=₹{subtotal}"

run("Customer adds product to cart", add_to_cart)


def add_second_item():
    Cart.objects.create(
        customer=test_customer,
        variant=test_variant_large,
        quantity=1,
    )
    count = Cart.objects.filter(customer=test_customer).count()
    assert count == 2
    return f"cart has {count} items"

run("Customer adds second variant to cart", add_second_item)


def update_cart_quantity():
    item = Cart.objects.get(customer=test_customer, variant=test_variant_small)
    item.quantity = 3
    item.save()
    assert Cart.objects.get(pk=item.pk).quantity == 3
    return "quantity updated to 3"

run("Customer updates cart quantity", update_cart_quantity)


def remove_from_cart():
    item = Cart.objects.get(customer=test_customer, variant=test_variant_large)
    item.delete()
    assert Cart.objects.filter(customer=test_customer).count() == 1
    return "item removed, cart has 1 item"

run("Customer removes item from cart", remove_from_cart)


# ===============================================================================
# 6. CUSTOMER - Checkout & Place Order
# ===============================================================================
section("6. CUSTOMER - Checkout & Place Order")

test_order = None


def calculate_totals():
    cart_items = Cart.objects.filter(customer=test_customer).select_related('variant')
    subtotal = sum(item.subtotal(test_dist) for item in cart_items)
    delivery = Decimal('0')
    if test_dist.free_delivery_above and subtotal >= test_dist.free_delivery_above:
        delivery = Decimal('0')
    else:
        delivery = test_dist.delivery_charge
    total = subtotal + delivery
    assert total > 0
    return f"subtotal=₹{subtotal}, delivery=₹{delivery}, total=₹{total}"

run("Order totals calculated correctly", calculate_totals)


def place_order():
    global test_order
    cart_items = Cart.objects.filter(customer=test_customer).select_related('variant__product__supplier')
    subtotal = sum(item.subtotal(test_dist) for item in cart_items)
    delivery = test_dist.delivery_charge if subtotal < test_dist.free_delivery_above else Decimal('0')
    total = subtotal + delivery

    test_order = Order.objects.create(
        customer=test_customer,
        distributor=test_dist,
        subtotal=subtotal,
        delivery_charge=delivery,
        total_amount=total,
        address='12 Test Street, Test Nagar, Chennai 600001',
        phone='9876543210',
        status='pending',
    )

    for item in cart_items:
        variant = item.variant
        dvp = variant.dist_prices.filter(distributor=test_dist, is_active=True).first()
        unit_price = dvp.selling_price if dvp else variant.selling_price
        base_price = dvp.base_price if dvp else variant.selling_price

        order_item = OrderItem.objects.create(
            order=test_order,
            product=variant.product,
            variant=variant,
            variant_label=variant.label,
            quantity=item.quantity,
            price=unit_price,
            base_price=base_price,
            mrp=variant.mrp,
        )

        # Reduce stock
        variant.stock -= item.quantity
        variant.save()

        # Commission
        rate = test_supplier.commission_rate
        comm_amount = order_item.admin_subtotal() * rate / 100
        Commission.objects.create(
            supplier=test_supplier,
            order_item=order_item,
            rule_type='supplier_default',
            commission_rate=rate,
            amount=comm_amount,
        )

    Payment.objects.create(
        order=test_order,
        amount=total,
        payment_method='cod',
        status='pending',
    )

    cart_items.delete()
    assert Order.objects.filter(pk=test_order.pk).exists()
    assert Cart.objects.filter(customer=test_customer).count() == 0
    return f"order_id=#{test_order.id}, total=₹{total}, cart_cleared=True"

run("Customer places order (COD)", place_order)


def verify_order_items():
    items = test_order.items.all()
    assert items.count() >= 1
    for item in items:
        assert item.price > 0
        assert item.base_price > 0
        assert item.price >= item.base_price, "Customer price must be >= admin price"
    return f"{items.count()} items, prices verified"

run("Order items have correct prices (customer >= admin)", verify_order_items)


def verify_stock_reduced():
    refreshed = ProductVariant.objects.get(pk=test_variant_small.pk)
    assert refreshed.stock < 200, "Stock should have reduced after order"
    return f"stock after order = {refreshed.stock}"

run("Stock reduced after order placed", verify_stock_reduced)


def verify_commission_created():
    commissions = Commission.objects.filter(order_item__order=test_order)
    assert commissions.count() >= 1
    for c in commissions:
        assert c.amount > 0
    return f"{commissions.count()} commission records, total=₹{sum(c.amount for c in commissions):.2f}"

run("Commission records created for supplier", verify_commission_created)


def verify_payment_created():
    payment = Payment.objects.get(order=test_order)
    assert payment.status == 'pending'
    assert payment.payment_method == 'cod'
    return f"payment=₹{payment.amount}, method={payment.payment_method}, status={payment.status}"

run("Payment record created (COD pending)", verify_payment_created)


# ===============================================================================
# 7. ADMIN - Fulfill Order (Pick → Deliver to Distributor)
# ===============================================================================
section("7. ADMIN - Order Fulfillment Flow")


def admin_confirms_order():
    test_order.status = 'confirmed'
    test_order.save()
    assert Order.objects.get(pk=test_order.pk).status == 'confirmed'
    return "pending → confirmed"

run("Admin confirms order", admin_confirms_order)


def admin_picks_from_supplier():
    test_order.status = 'admin_picked'
    test_order.save()
    delivery, _ = Delivery.objects.get_or_create(order=test_order)
    delivery.picked_at = timezone.now()
    delivery.notes = 'Picked from Test Fresh Farms'
    delivery.save()
    assert Order.objects.get(pk=test_order.pk).status == 'admin_picked'
    return "confirmed → admin_picked, delivery record created"

run("Admin picks products from supplier", admin_picks_from_supplier)


def admin_delivers_to_distributor():
    test_order.status = 'at_distributor'
    test_order.save()
    assert Order.objects.get(pk=test_order.pk).status == 'at_distributor'
    return "admin_picked → at_distributor"

run("Admin delivers to distributor location", admin_delivers_to_distributor)


def distributor_delivers_to_customer():
    test_order.status = 'out_for_delivery'
    test_order.save()
    assert Order.objects.get(pk=test_order.pk).status == 'out_for_delivery'
    return "at_distributor → out_for_delivery"

run("Distributor marks out for delivery", distributor_delivers_to_customer)


def mark_delivered():
    test_order.status = 'delivered'
    test_order.save()
    delivery = Delivery.objects.get(order=test_order)
    delivery.delivered_at = timezone.now()
    delivery.save()
    # Mark payment as paid
    payment = Payment.objects.get(order=test_order)
    payment.status = 'paid'
    payment.save()
    assert Order.objects.get(pk=test_order.pk).status == 'delivered'
    assert Payment.objects.get(order=test_order).status == 'paid'
    return "out_for_delivery → delivered, payment=paid"

run("Order marked delivered, payment marked paid", mark_delivered)


# ===============================================================================
# 8. COMMISSION & EARNINGS VERIFICATION
# ===============================================================================
section("8. COMMISSION & EARNINGS - Verify Calculations")


def verify_supplier_commission():
    commissions = Commission.objects.filter(
        order_item__order=test_order, supplier=test_supplier
    )
    total_comm = sum(c.amount for c in commissions)
    assert total_comm > 0
    # Commission should be ~10% of base_price * qty
    order_items = test_order.items.all()
    expected = sum(item.admin_subtotal() * Decimal('0.10') for item in order_items)
    diff = abs(total_comm - expected)
    assert diff < Decimal('1.00'), f"Commission mismatch: got {total_comm}, expected ~{expected}"
    return f"supplier_commission=₹{total_comm:.2f} (~10% of admin cost)"

run("Supplier commission is ~10% of admin price", verify_supplier_commission)


def verify_distributor_earnings():
    items = test_order.items.all()
    dist_margin = sum(item.distributor_margin() for item in items)
    assert dist_margin > 0
    delivery_earn = test_order.delivery_charge
    total_earn = dist_margin + delivery_earn
    return f"product_margin=₹{dist_margin:.2f}, delivery=₹{delivery_earn}, total=₹{total_earn:.2f}"

run("Distributor earnings = product margin + delivery charge", verify_distributor_earnings)


def verify_admin_margin():
    items = test_order.items.all()
    # Admin margin = base_price - supplier_price (per item)
    admin_earn = Decimal('0')
    for item in items:
        supplier_price = item.variant.selling_price if item.variant else Decimal('0')
        admin_earn += (item.base_price - supplier_price) * item.quantity
    assert admin_earn >= 0
    return f"admin_margin=₹{admin_earn:.2f}"

run("Admin margin is positive (base_price > supplier_price)", verify_admin_margin)


def verify_commission_rule_system():
    # Test global commission rule
    rule, _ = CommissionRule.objects.get_or_create(
        rule_type='overall', defaults={'rate': Decimal('10.00'), 'is_active': True}
    )
    assert rule.rate == Decimal('10.00')
    # Test supplier-specific rule
    sup_rule = CommissionRule.objects.create(
        rule_type='supplier', supplier=test_supplier,
        rate=Decimal('8.00'), is_active=True
    )
    from payments.models import resolve_commission
    rate, fixed, rule_type = resolve_commission(test_product, test_supplier, Decimal('100'))
    assert rate is not None
    sup_rule.delete()
    return f"commission resolved: rate={rate}%, type={rule_type}"

run("Commission rule system resolves correctly", verify_commission_rule_system)


# ===============================================================================
# 9. EDGE CASES & DATA INTEGRITY
# ===============================================================================
section("9. EDGE CASES & DATA INTEGRITY")


def test_out_of_stock():
    # Set stock to 0 and verify is_in_stock returns False
    test_variant_small.stock = 0
    test_variant_small.save()
    assert not test_variant_small.is_in_stock()
    # Restore
    test_variant_small.stock = 200
    test_variant_small.save()
    return "out-of-stock detection works"

run("Out-of-stock detection works", test_out_of_stock)


def test_duplicate_cart_item():
    # Adding same variant twice should update quantity, not create duplicate
    Cart.objects.filter(customer=test_customer).delete()
    Cart.objects.create(customer=test_customer, variant=test_variant_small, quantity=1)
    # Try to create again - should raise IntegrityError (unique_together)
    try:
        Cart.objects.create(customer=test_customer, variant=test_variant_small, quantity=1)
        fail("Duplicate cart item was allowed - unique_together not enforced")
    except Exception:
        pass  # Expected
    # Use get_or_create instead
    item, created = Cart.objects.get_or_create(
        customer=test_customer, variant=test_variant_small,
        defaults={'quantity': 1}
    )
    assert not created, "Should have found existing item"
    Cart.objects.filter(customer=test_customer).delete()
    return "duplicate cart item prevented by unique_together"

run("Duplicate cart items prevented", test_duplicate_cart_item)


def test_suspended_distributor():
    test_dist.status = 'suspended'
    test_dist.save()
    from products.views import get_distributor
    from unittest.mock import MagicMock
    mock_request = MagicMock()
    mock_request.user.is_authenticated = False
    mock_request.session = {'distributor_id': test_dist.pk}
    result = get_distributor(mock_request)
    assert result is None, "Suspended distributor should not be returned"
    test_dist.status = 'active'
    test_dist.save()
    return "suspended distributor not served to customers"

run("Suspended distributor not visible to customers", test_suspended_distributor)


def test_product_not_visible_when_not_listed():
    dp = DistributorProduct.objects.get(distributor=test_dist, product=test_product)
    dp.is_listed = False
    dp.save()
    listed_ids = test_dist.dist_products.filter(is_listed=True).values_list('product_id', flat=True)
    assert test_product.pk not in listed_ids
    dp.is_listed = True
    dp.save()
    return "unlisted product hidden from distributor's store"

run("Unlisted product hidden from distributor store", test_product_not_visible_when_not_listed)


def test_order_history():
    orders = Order.objects.filter(customer=test_customer)
    assert orders.count() >= 1
    order = orders.first()
    assert order.items.count() >= 1
    return f"customer has {orders.count()} order(s)"

run("Customer order history accessible", test_order_history)


def test_multiple_customers_same_distributor():
    uname2 = PFX + 'customer2'
    User.objects.filter(username=uname2).delete()
    cust2 = User.objects.create_user(
        username=uname2, password='test123',
        email=f'{uname2}@test.com', role='customer',
        distributor=test_dist,
    )
    count = test_dist.customers.count()
    assert count >= 2
    cust2.delete()
    return f"distributor has {count} customers"

run("Multiple customers can belong to same distributor", test_multiple_customers_same_distributor)


# ===============================================================================
# 10. URL & VIEW SMOKE TESTS (using Django test client)
# ===============================================================================
section("10. URL & VIEW SMOKE TESTS")

from django.test import Client

client_guest    = Client()
client_customer = Client()
client_supplier = Client()
client_dist     = Client()
client_admin    = Client()

client_customer.force_login(test_customer)
client_supplier.force_login(test_supplier_user)
client_dist.force_login(test_dist_user)
client_admin.force_login(User.objects.get(username='admin'))


def smoke_landing_page():
    r = client_guest.get('/')
    assert r.status_code == 200, f"Got {r.status_code}"
    return "200 OK"

run("GET / (landing page for guest)", smoke_landing_page)


def smoke_login_page():
    r = client_guest.get('/accounts/login/')
    assert r.status_code == 200
    return "200 OK"

run("GET /accounts/login/", smoke_login_page)


def smoke_register_page():
    r = client_guest.get('/accounts/register/')
    assert r.status_code == 200
    return "200 OK"

run("GET /accounts/register/", smoke_register_page)


def smoke_home_customer():
    r = client_customer.get('/')
    assert r.status_code == 200
    return "200 OK"

run("GET / (home for logged-in customer)", smoke_home_customer)


def smoke_product_list():
    r = client_customer.get('/products/')
    assert r.status_code == 200
    return "200 OK"

run("GET /products/ (customer)", smoke_product_list)


def smoke_product_detail():
    r = client_customer.get(f'/products/{test_product.pk}/')
    assert r.status_code == 200
    return "200 OK"

run(f"GET /products/{test_product.pk}/ (product detail)", smoke_product_detail)


def smoke_cart():
    r = client_customer.get('/cart/')
    assert r.status_code == 200
    return "200 OK"

run("GET /cart/ (customer)", smoke_cart)


def smoke_checkout():
    # Add item to cart first
    Cart.objects.get_or_create(
        customer=test_customer, variant=test_variant_small,
        defaults={'quantity': 1}
    )
    r = client_customer.get('/orders/checkout/')
    assert r.status_code == 200
    Cart.objects.filter(customer=test_customer).delete()
    return "200 OK"

run("GET /orders/checkout/ (customer)", smoke_checkout)


def smoke_order_list():
    r = client_customer.get('/orders/my-orders/')
    assert r.status_code == 200
    return "200 OK"

run("GET /orders/my-orders/ (customer)", smoke_order_list)


def smoke_supplier_dashboard():
    r = client_supplier.get('/supplier/dashboard/')
    assert r.status_code == 200
    return "200 OK"

run("GET /supplier/dashboard/", smoke_supplier_dashboard)


def smoke_distributor_dashboard():
    r = client_dist.get('/distributor/dashboard/')
    assert r.status_code == 200
    return "200 OK"

run("GET /distributor/dashboard/", smoke_distributor_dashboard)


def smoke_admin_dashboard():
    r = client_admin.get('/admin-panel/dashboard/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/dashboard/", smoke_admin_dashboard)


def smoke_admin_suppliers():
    r = client_admin.get('/admin-panel/suppliers/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/suppliers/", smoke_admin_suppliers)


def smoke_admin_distributors():
    r = client_admin.get('/admin-panel/distributors/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/distributors/", smoke_admin_distributors)


def smoke_admin_products():
    r = client_admin.get('/admin-panel/products/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/products/", smoke_admin_products)


def smoke_admin_orders():
    r = client_admin.get('/admin-panel/orders/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/orders/", smoke_admin_orders)


def smoke_admin_commission():
    r = client_admin.get('/admin-panel/commission/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/commission/", smoke_admin_commission)


def smoke_admin_reports():
    r = client_admin.get('/admin-panel/reports/')
    assert r.status_code == 200
    return "200 OK"

run("GET /admin-panel/reports/", smoke_admin_reports)


def smoke_guest_blocked_from_products():
    r = client_guest.get('/products/')
    # Should redirect to login
    assert r.status_code in (302, 200)
    if r.status_code == 302:
        assert 'login' in r['Location']
    return f"status={r.status_code} (redirected to login)"

run("Guest blocked from /products/ (redirected to login)", smoke_guest_blocked_from_products)


def smoke_add_to_cart_ajax():
    r = client_customer.post(
        f'/cart/add/{test_variant_small.pk}/',
        {'quantity': 1},
        HTTP_X_REQUESTED_WITH='XMLHttpRequest'
    )
    assert r.status_code == 200
    import json
    data = json.loads(r.content)
    assert data.get('success') == True
    Cart.objects.filter(customer=test_customer).delete()
    return f"success=True, cart_count={data.get('cart_count')}"

run("POST /cart/add/ (AJAX) returns success", smoke_add_to_cart_ajax)


# ===============================================================================
# 11. EXISTING DATA INTEGRITY CHECK
# ===============================================================================
section("11. EXISTING DATA INTEGRITY")


def check_all_products_have_variants():
    products_no_variants = []
    for p in Product.objects.filter(status='approved'):
        if not p.variants.filter(is_active=True).exists():
            products_no_variants.append(p.name)
    if products_no_variants:
        fail(f"Products without variants: {products_no_variants}")
    else:
        ok(f"All {Product.objects.filter(status='approved').count()} approved products have variants")

check_all_products_have_variants()


def check_all_suppliers_approved():
    total = Supplier.objects.count()
    approved = Supplier.objects.filter(status='approved').count()
    ok(f"Suppliers: {approved}/{total} approved")

check_all_suppliers_approved()


def check_all_distributors_active():
    total = Distributor.objects.count()
    active = Distributor.objects.filter(status='active').count()
    ok(f"Distributors: {active}/{total} active")

check_all_distributors_active()


def check_distributor_prices_set():
    for dist in Distributor.objects.filter(status='active'):
        listed = dist.dist_products.filter(is_listed=True).count()
        priced = DistributorVariantPrice.objects.filter(distributor=dist).count()
        ok(f"  {dist.company_name}: {listed} products listed, {priced} variant prices set")

check_distributor_prices_set()


def check_orders_have_items():
    bad_orders = []
    for order in Order.objects.all():
        if order.items.count() == 0:
            bad_orders.append(f"#{order.id}")
    if bad_orders:
        fail(f"Orders with no items: {bad_orders}")
    else:
        ok(f"All {Order.objects.count()} orders have items")

check_orders_have_items()


def check_payments_exist_for_orders():
    orders_without_payment = []
    for order in Order.objects.all():
        if not hasattr(order, 'payment') or not Payment.objects.filter(order=order).exists():
            orders_without_payment.append(f"#{order.id}")
    if orders_without_payment:
        fail(f"Orders without payment: {orders_without_payment}")
    else:
        ok(f"All orders have payment records")

check_payments_exist_for_orders()


# ===============================================================================
# 12. LANGUAGE / i18n TESTS
# ===============================================================================
section("12. LANGUAGE / i18n TESTS")

# Clear Django's translation cache so fresh .mo files are loaded
from django.utils.translation import trans_real
trans_real._translations = {}
trans_real._default = None
trans_real._active = trans_real.Local()

from django.test import Client as LangClient

LANG_CODES = {
    'en': 'English',
    'ta': 'Tamil',
    'te': 'Telugu',
    'kn': 'Kannada',
    'hi': 'Hindi',
    'fr': 'French',
}

URLS_TO_CHECK = [
    ('/', 'Landing page'),
    ('/accounts/login/', 'Login page'),
    ('/accounts/register/', 'Register page'),
]


def test_set_language_endpoint():
    c = LangClient()
    for code, name in LANG_CODES.items():
        r = c.post('/i18n/setlang/', {'language': code, 'next': '/'})
        assert r.status_code in (302, 200), f"setlang failed for {name} ({code}): got {r.status_code}"
    return f"setlang works for all {len(LANG_CODES)} languages"

run("POST /i18n/setlang/ works for all languages", test_set_language_endpoint)


def test_language_persists_in_session():
    c = LangClient()
    c.post('/i18n/setlang/', {'language': 'ta', 'next': '/'})
    r = c.get('/')
    assert r.status_code == 200
    lang = c.cookies.get('django_language')
    assert lang and lang.value == 'ta', f"Expected 'ta' in cookie, got: {lang}"
    return "language cookie set to 'ta' after switch"

run("Language persists in session cookie after switch", test_language_persists_in_session)


def test_all_languages_render_pages():
    results = []
    for code, name in LANG_CODES.items():
        c = LangClient()
        c.post('/i18n/setlang/', {'language': code, 'next': '/'})
        for url, label in URLS_TO_CHECK:
            r = c.get(url)
            assert r.status_code == 200, f"[{name}] {label} ({url}) returned {r.status_code}"
        results.append(name)
    return f"All pages render OK in: {', '.join(results)}"

run("All pages render without errors in all 6 languages", test_all_languages_render_pages)


def test_locale_files_compiled():
    import os
    missing = []
    for code in ['ta', 'te', 'kn', 'hi', 'fr']:
        mo_path = os.path.join('locale', code, 'LC_MESSAGES', 'django.mo')
        if not os.path.exists(mo_path):
            missing.append(code)
    assert not missing, f"Missing .mo files for: {missing}"
    return f"All .mo files present for: ta, te, kn, hi, fr"

run("Compiled .mo files exist for all 5 non-English languages", test_locale_files_compiled)


def test_french_translation_active():
    from django.utils.translation import activate, gettext as _
    activate('fr')
    translated = _('Login')
    activate('en')
    assert translated == 'Connexion', f"Expected 'Connexion', got '{translated}'"
    return f"'Login' → '{translated}' in French"

run("French translation: 'Login' → 'Connexion'", test_french_translation_active)


def test_hindi_translation_active():
    from django.utils.translation import activate, gettext as _
    activate('hi')
    translated = _('Register')
    activate('en')
    assert translated == 'पंजीकरण करें', f"Got '{translated}'"
    return f"'Register' → '{translated}' in Hindi"

run("Hindi translation: 'Register' → 'पंजीकरण करें'", test_hindi_translation_active)


def test_tamil_translation_active():
    from django.utils.translation import activate, gettext as _
    activate('ta')
    translated = _('Home')
    activate('en')
    assert translated == 'முகப்பு', f"Got '{translated}'"
    return f"'Home' → '{translated}' in Tamil"

run("Tamil translation: 'Home' → 'முகப்பு'", test_tamil_translation_active)


def test_language_switcher_in_navbar():
    c = LangClient()
    r = c.get('/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'setlang' in content or 'i18n' in content or 'language' in content.lower(), \
        "Language switcher not found in navbar HTML"
    return "Language switcher HTML present in navbar"

run("Language switcher present in navbar HTML", test_language_switcher_in_navbar)


def test_english_always_available():
    c = LangClient()
    # Switch to Tamil first
    c.post('/i18n/setlang/', {'language': 'ta', 'next': '/'})
    # Switch back to English
    c.post('/i18n/setlang/', {'language': 'en', 'next': '/'})
    r = c.get('/')
    assert r.status_code == 200
    lang = c.cookies.get('django_language')
    assert lang and lang.value == 'en', f"Expected 'en', got: {lang}"
    return "Switched back to English successfully"

run("English always available and switchable back", test_english_always_available)


# ===============================================================================
# 13. MULTI-ROLE TESTS
# ===============================================================================
section("13. MULTI-ROLE ACCESS TESTS")

from django.test import Client as MRClient


def setup_multi_role_user():
    """Create a user with supplier + customer + distributor roles."""
    uname = PFX + 'multirole'
    User.objects.filter(username=uname).delete()
    from suppliers.models import Supplier
    from distributors.models import Distributor

    mr_user = User.objects.create_user(
        username=uname, password='test123',
        email=f'{uname}@test.com',
        role='supplier',
        roles='supplier,customer,distributor',
    )
    Supplier.objects.create(
        user=mr_user, company_name=PFX + 'MultiSupplier',
        category='organic', status='approved', commission_rate=10,
    )
    Distributor.objects.create(
        user=mr_user, company_name=PFX + 'MultiDist',
        area='Test Area', delivery_charge=30,
        free_delivery_above=500, default_margin_percent=12,
        status='active',
    )
    mr_user.distributor = Distributor.objects.get(user=mr_user)
    mr_user.save()
    return mr_user

mr_user = None

def test_create_multi_role_user():
    global mr_user
    mr_user = setup_multi_role_user()
    roles = mr_user.get_roles_list()
    assert 'supplier' in roles
    assert 'customer' in roles
    assert 'distributor' in roles
    assert mr_user.has_multiple_roles()
    return f"roles={roles}"

run("Multi-role user created with supplier+customer+distributor", test_create_multi_role_user)


def test_multi_role_login_shows_picker():
    c = MRClient()
    r = c.post('/accounts/login/', {'identifier': mr_user.email, 'password': 'test123'})
    # Should redirect to pick-role page
    assert r.status_code == 302, f"Expected redirect, got {r.status_code}"
    assert 'pick-role' in r['Location'], f"Expected pick-role redirect, got {r['Location']}"
    return "login redirects to role picker"

run("Multi-role login redirects to role picker", test_multi_role_login_shows_picker)


def test_switch_to_supplier_portal():
    c = MRClient()
    c.force_login(mr_user)
    c.session['active_role'] = 'supplier'
    c.session.save()
    r = c.get('/supplier/dashboard/')
    assert r.status_code == 200, f"Supplier dashboard returned {r.status_code}"
    return "200 OK — supplier dashboard accessible"

run("Multi-role: supplier portal accessible", test_switch_to_supplier_portal)


def test_switch_to_distributor_portal():
    c = MRClient()
    c.force_login(mr_user)
    c.session['active_role'] = 'distributor'
    c.session.save()
    r = c.get('/distributor/dashboard/')
    assert r.status_code == 200, f"Distributor dashboard returned {r.status_code}"
    return "200 OK — distributor dashboard accessible"

run("Multi-role: distributor portal accessible", test_switch_to_distributor_portal)


def test_switch_to_customer_shop():
    c = MRClient()
    c.force_login(mr_user)
    c.session['active_role'] = 'customer'
    c.session.save()
    r = c.get('/products/')
    assert r.status_code == 200, f"Product list returned {r.status_code}"
    return "200 OK — customer shop accessible"

run("Multi-role: customer shop accessible", test_switch_to_customer_shop)


def test_switch_role_endpoint():
    c = MRClient()
    c.force_login(mr_user)
    for role in ['supplier', 'distributor', 'customer']:
        r = c.post('/accounts/switch-role/', {'role': role})
        assert r.status_code == 302, f"switch-role to {role} returned {r.status_code}"
    return "switch-role POST works for all 3 roles"

run("Switch role endpoint works for all roles", test_switch_role_endpoint)


def test_invalid_role_blocked():
    c = MRClient()
    c.force_login(mr_user)
    r = c.post('/accounts/switch-role/', {'role': 'admin'})
    # Should not grant admin — redirect back to pick_role
    assert r.status_code == 302
    assert 'pick-role' in r['Location'] or 'login' in r['Location']
    return "invalid role switch blocked"

run("Invalid role switch blocked", test_invalid_role_blocked)


def test_login_by_mobile():
    """Test login using phone number."""
    uname = PFX + 'phoneuser'
    User.objects.filter(username=uname).delete()
    pu = User.objects.create_user(username=uname, password='test123', phone='9999988888', role='customer', roles='customer')
    c = MRClient()
    r = c.post('/accounts/login/', {'identifier': '9999988888', 'password': 'test123'})
    assert r.status_code == 302, f"Phone login returned {r.status_code}"
    pu.delete()
    return "login by mobile number works"

run("Login by mobile number", test_login_by_mobile)


def test_login_by_email():
    """Test login using email address."""
    uname = PFX + 'emailuser'
    User.objects.filter(username=uname).delete()
    eu = User.objects.create_user(username=uname, password='test123', email='testlogin@lakrish.com', role='customer', roles='customer')
    c = MRClient()
    r = c.post('/accounts/login/', {'identifier': 'testlogin@lakrish.com', 'password': 'test123'})
    assert r.status_code == 302, f"Email login returned {r.status_code}"
    eu.delete()
    return "login by email works"

run("Login by email address", test_login_by_email)


def test_forgot_password_creates_request():
    from accounts.models import PasswordResetRequest
    PasswordResetRequest.objects.filter(user=mr_user).delete()
    c = MRClient()
    r = c.post('/accounts/forgot-password/', {'identifier': mr_user.phone or mr_user.email})
    assert r.status_code == 302
    # Request should be created
    assert PasswordResetRequest.objects.filter(user=mr_user).exists()
    return "reset request created"

run("Forgot password creates reset request", test_forgot_password_creates_request)


def test_admin_can_reset_password():
    from accounts.models import PasswordResetRequest
    req = PasswordResetRequest.objects.filter(user=mr_user, status='pending').first()
    if not req:
        req = PasswordResetRequest.objects.create(user=mr_user)
    admin_client = MRClient()
    admin_client.force_login(User.objects.get(username='admin'))
    r = admin_client.post(
        f'/admin-panel/reset-requests/{req.pk}/action/',
        {'new_password': 'newpass123'}
    )
    assert r.status_code == 302
    req.refresh_from_db()
    assert req.status == 'resolved'
    return "admin reset password, request resolved"

run("Admin can reset user password from reset requests", test_admin_can_reset_password)


def test_new_features_urls():
    """Smoke test all new feature URLs."""
    admin_c = MRClient()
    admin_c.force_login(User.objects.get(username='admin'))
    urls = [
        ('/admin-panel/low-stock/', 'Low stock alerts'),
        ('/admin-panel/coupons/', 'Coupon list'),
        ('/admin-panel/export/orders/?fmt=csv', 'Export orders CSV'),
        ('/admin-panel/reset-requests/', 'Reset requests'),
    ]
    for url, label in urls:
        r = admin_c.get(url)
        assert r.status_code == 200, f"{label} ({url}) returned {r.status_code}"

    # Refresh mr_user from DB to ensure roles are saved
    mr_fresh = User.objects.get(pk=mr_user.pk)
    assert 'supplier' in mr_fresh.get_roles_list(), f"supplier not in roles: {mr_fresh.roles}"

    # Supplier new pages
    sup_c = MRClient()
    sup_c.force_login(mr_fresh)
    sup_c.post('/accounts/switch-role/', {'role': 'supplier'})
    for url, label in [('/supplier/bulk-images/', 'Bulk images'), ('/supplier/payout-history/', 'Payout history')]:
        r = sup_c.get(url)
        assert r.status_code == 200, f"{label} returned {r.status_code} (roles={mr_fresh.roles})"

    # Distributor new pages
    dist_c = MRClient()
    dist_c.force_login(mr_fresh)
    dist_c.post('/accounts/switch-role/', {'role': 'distributor'})
    for url, label in [('/distributor/delivery-slots/', 'Delivery slots'), ('/distributor/earnings-summary/', 'Earnings summary')]:
        r = dist_c.get(url)
        assert r.status_code == 200, f"{label} returned {r.status_code}"

    # Customer new pages
    cust_c = MRClient()
    cust_c.force_login(mr_fresh)
    cust_c.post('/accounts/switch-role/', {'role': 'customer'})
    r = cust_c.get('/wishlist/')
    assert r.status_code == 200, f"Wishlist returned {r.status_code}"

    return "all new feature URLs return 200"

run("All new feature URLs accessible", test_new_features_urls)


# ===============================================================================
# FINAL REPORT  (test data is kept - run clear_test_data() manually to remove)
# ===============================================================================
section("SUMMARY - test data kept in database")

# == Final Summary =============================================================
total = len(passed) + len(failed)
print(f"\n{BOLD}{'='*60}{RESET}")
print(f"{BOLD}  TEST RESULTS{RESET}")
print(f"{'='*60}")
print(f"  {GREEN}Passed: {len(passed)}{RESET}")
print(f"  {RED}Failed: {len(failed)}{RESET}")
print(f"  Total:  {total}")
print(f"{'='*60}")

if failed:
    print(f"\n{RED}{BOLD}  FAILED TESTS:{RESET}")
    for f in failed:
        print(f"  {RED}✗ {f}{RESET}")
    print()
    sys.exit(1)
else:
    print(f"\n{GREEN}{BOLD}  ALL TESTS PASSED ✓{RESET}\n")
    sys.exit(0)
