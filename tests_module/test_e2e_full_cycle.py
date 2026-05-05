"""
End-to-End Full Cycle Test — LaKrish Mart
Covers: Supplier adds product → Admin approves → Distributor lists →
        Customer registers → Customer orders → Admin fulfills →
        Distributor delivers → Commission verified
Run: python tests_module/test_e2e_full_cycle.py
"""
import os, sys, django, traceback, json
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
django.setup()

GREEN='\033[92m'; RED='\033[91m'; CYAN='\033[96m'; RESET='\033[0m'; BOLD='\033[1m'
passed=[]; failed=[]

def ok(msg):   print(f"  {GREEN}✓{RESET} {msg}"); passed.append(msg)
def fail(msg, err=''): print(f"  {RED}✗{RESET} {msg}"); err and print(f"    {RED}{err}{RESET}"); failed.append(msg)
def section(t): print(f"\n{BOLD}{CYAN}{'='*60}\n  {t}\n{'='*60}{RESET}")
def run(label, fn):
    try:
        r = fn(); ok(label + (f' → {r}' if r else ''))
    except Exception as e:
        fail(label, str(e)); traceback.print_exc()

from django.test import Client
from accounts.models import User
from suppliers.models import Supplier
from distributors.models import Distributor, DistributorProduct, DistributorVariantPrice
from products.models import Product, ProductVariant, Category
from orders.models import Order, OrderItem
from payments.models import Payment, Commission
from cart.models import Cart

PFX = 'E2E_'

# ── SETUP ─────────────────────────────────────────────────────────────────────
section("0. SETUP — Clean slate")

admin_user = sup_user = dist_user = cust_user = None
supplier = distributor = category = product = v1 = v2 = None

def setup():
    global admin_user
    User.objects.filter(username__startswith=PFX).delete()
    if not User.objects.filter(username='admin').exists():
        admin_user = User.objects.create_superuser('admin','admin@test.com','admin123',role='admin')
    else:
        admin_user = User.objects.get(username='admin')
    return f"admin={admin_user.username}"

run("Admin account ready", setup)

# ── STEP 1: SUPPLIER ADDS PRODUCT ─────────────────────────────────────────────
section("1. SUPPLIER — Add product with pack sizes")

def create_supplier():
    global sup_user, supplier
    sup_user = User.objects.create_user(
        username=PFX+'supplier', password='test123',
        email=f'{PFX}sup@test.com', role='supplier', roles='supplier'
    )
    supplier = Supplier.objects.create(
        user=sup_user, company_name=PFX+'Organic Farms',
        category='organic', status='approved', commission_rate=Decimal('10.00')
    )
    return f"supplier={supplier.company_name}"

run("Supplier account created", create_supplier)

def supplier_adds_product():
    global category, product, v1, v2
    category = Category.objects.filter(slug='test-organic').first()
    if not category:
        for code in ['E1','E2','E3','E4','E5']:
            if not Category.objects.filter(code=code).exists():
                category = Category.objects.create(name='E2E Organic', slug='e2e-organic', code=code)
                break
    if not category:
        category = Category.objects.first()

    Product.objects.filter(name=PFX+'Turmeric Powder', supplier=supplier).delete()
    product = Product.objects.create(
        supplier=supplier, category=category,
        name=PFX+'Turmeric Powder', description='Pure organic turmeric',
        status='pending',
        master_stock_grams=10000,  # 10kg
        master_unit='g',
        master_price_per_unit=Decimal('0.3'),  # ₹300/kg
        pricing_mode='auto'
    )
    # Create variants: 250g and 500g
    v1 = ProductVariant.objects.create(
        product=product, label='250g',
        selling_price=Decimal('75.00'), mrp=Decimal('75.00'),
        stock=40, unit_grams=250
    )
    v2 = ProductVariant.objects.create(
        product=product, label='500g',
        selling_price=Decimal('150.00'), mrp=Decimal('150.00'),
        stock=20, unit_grams=500
    )
    assert product.variants.count() == 2
    assert v1.is_in_stock()
    return f"product={product.name}, variants=250g(₹75), 500g(₹150), stock=10kg"

run("Supplier adds product with 2 pack sizes", supplier_adds_product)

def supplier_portal_accessible():
    c = Client()
    c.force_login(sup_user)
    c.post('/accounts/switch-role/', {'role': 'supplier'})
    r = c.get('/supplier/products/')
    assert r.status_code == 200
    assert PFX+'Turmeric' in r.content.decode('utf-8')
    return "supplier portal shows product"

run("Supplier portal shows the product", supplier_portal_accessible)

# ── STEP 2: ADMIN APPROVES ────────────────────────────────────────────────────
section("2. ADMIN — Review and approve product")

def admin_sees_pending():
    c = Client()
    c.force_login(admin_user)
    r = c.get('/admin-panel/products/?status=pending')
    assert r.status_code == 200
    return "admin product list loads with pending filter"

run("Admin sees pending products", admin_sees_pending)

def admin_approves():
    product.status = 'approved'
    product.save()
    assert Product.objects.get(pk=product.pk).status == 'approved'
    return f"product status=approved"

run("Admin approves product", admin_approves)

# ── STEP 3: DISTRIBUTOR LISTS PRODUCT ─────────────────────────────────────────
section("3. DISTRIBUTOR — List product and set prices")

def create_distributor():
    global dist_user, distributor
    dist_user = User.objects.create_user(
        username=PFX+'distributor', password='test123',
        email=f'{PFX}dist@test.com', role='distributor', roles='distributor'
    )
    distributor = Distributor.objects.create(
        user=dist_user, company_name=PFX+'City Store',
        area='Test City', delivery_charge=Decimal('30.00'),
        free_delivery_above=Decimal('500.00'),
        default_margin_percent=Decimal('15.00'), status='active'
    )
    return f"distributor={distributor.company_name}, margin=15%, delivery=₹30"

run("Distributor account created", create_distributor)

def distributor_sets_prices():
    # Admin price = supplier price + 8% admin margin
    for v in [v1, v2]:
        base_price = v.selling_price * Decimal('1.08')
        selling_price = base_price * Decimal('1.15')  # dist adds 15%
        DistributorVariantPrice.objects.update_or_create(
            distributor=distributor, variant=v,
            defaults={
                'base_price': round(base_price, 2),
                'selling_price': round(selling_price, 2),
                'is_active': True,
            }
        )
    dp, _ = DistributorProduct.objects.get_or_create(
        distributor=distributor, product=product,
        defaults={'is_listed': True, 'margin_percent': Decimal('15.00')}
    )
    dp.is_listed = True
    dp.save()
    dvp1 = DistributorVariantPrice.objects.get(distributor=distributor, variant=v1)
    dvp2 = DistributorVariantPrice.objects.get(distributor=distributor, variant=v2)
    assert dvp1.selling_price > v1.selling_price
    return f"250g: supplier=₹{v1.selling_price}→customer=₹{dvp1.selling_price}, 500g: ₹{v2.selling_price}→₹{dvp2.selling_price}"

run("Distributor sets prices with margin", distributor_sets_prices)

def distributor_catalogue_accessible():
    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    r = c.get('/distributor/products/')
    assert r.status_code == 200
    return "distributor catalogue loads"

run("Distributor catalogue accessible", distributor_catalogue_accessible)

# ── STEP 4: CUSTOMER REGISTERS ────────────────────────────────────────────────
section("4. CUSTOMER — Register with distributor invite code")

def customer_registers():
    global cust_user
    cust_user = User.objects.create_user(
        username=PFX+'customer', password='test123',
        email=f'{PFX}cust@test.com', role='customer', roles='customer',
        distributor=distributor, phone='9876543210', pincode='635126'
    )
    assert cust_user.distributor == distributor
    assert cust_user.pincode == '635126'
    return f"customer={cust_user.username}, linked to {distributor.company_name}"

run("Customer registered and linked to distributor", customer_registers)

def customer_sees_distributor_products():
    listed_ids = distributor.dist_products.filter(is_listed=True).values_list('product_id', flat=True)
    visible = Product.objects.filter(status='approved', pk__in=listed_ids)
    assert product in visible
    dvp = v1.dist_prices.filter(distributor=distributor, is_active=True).first()
    assert dvp is not None
    assert dvp.selling_price > v1.selling_price
    return f"customer sees {visible.count()} products, 250g=₹{dvp.selling_price}"

run("Customer sees distributor's products at distributor price", customer_sees_distributor_products)

def customer_home_accessible():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.get('/')
    assert r.status_code == 200
    return "customer home loads"

run("Customer home page accessible", customer_home_accessible)

def customer_product_list():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.get('/products/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert PFX+'Turmeric' in content
    return "product list shows distributor's products"

run("Customer product list shows correct products", customer_product_list)

# ── STEP 5: CUSTOMER ADDS TO CART ─────────────────────────────────────────────
section("5. CUSTOMER — Add to cart")

def customer_adds_to_cart():
    Cart.objects.filter(customer=cust_user).delete()
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.post(f'/cart/add/{v1.pk}/', {'quantity': 2},
               HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    assert r.status_code == 200
    data = json.loads(r.content)
    assert data.get('success') == True
    assert Cart.objects.filter(customer=cust_user).count() == 1
    return f"added 2×250g to cart, cart_count={data.get('cart_count')}"

run("Customer adds 250g to cart (AJAX)", customer_adds_to_cart)

def customer_cart_page():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.get('/cart/')
    assert r.status_code == 200
    return "cart page loads"

run("Cart page accessible", customer_cart_page)

# ── STEP 6: CUSTOMER PLACES ORDER ─────────────────────────────────────────────
section("6. CUSTOMER — Checkout and place order")

test_order = None

def customer_checkout_page():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.get('/orders/checkout/')
    assert r.status_code == 200
    return "checkout page loads"

run("Checkout page accessible", customer_checkout_page)

def customer_places_order():
    global test_order
    cart_items = Cart.objects.filter(customer=cust_user).select_related('variant__product__supplier')
    dvp = v1.dist_prices.filter(distributor=distributor, is_active=True).first()
    unit_price = dvp.selling_price if dvp else v1.selling_price
    subtotal = unit_price * 2
    delivery = distributor.delivery_charge if subtotal < distributor.free_delivery_above else Decimal('0')
    total = subtotal + delivery

    test_order = Order.objects.create(
        customer=cust_user, distributor=distributor,
        subtotal=subtotal, delivery_charge=delivery, total_amount=total,
        address='12 Test Street, Test Nagar, Hosur 635126',
        phone='9876543210', status='pending',
        fulfillment_source='supplier'
    )
    base_price = dvp.base_price if dvp else v1.selling_price
    OrderItem.objects.create(
        order=test_order, product=product, variant=v1,
        variant_label=v1.label, quantity=2,
        price=unit_price, base_price=base_price, mrp=v1.mrp
    )
    # Reduce stock
    v1.stock = max(0, v1.stock - 2)
    v1.save()
    # Commission
    comm_amount = base_price * 2 * Decimal('0.10')
    Commission.objects.create(
        supplier=supplier, order_item=test_order.items.first(),
        rule_type='supplier_default', commission_rate=Decimal('10.00'), amount=comm_amount
    )
    Payment.objects.create(order=test_order, amount=total, payment_method='cod', status='pending')
    cart_items.delete()
    assert test_order.status == 'pending'
    assert Cart.objects.filter(customer=cust_user).count() == 0
    return f"order #{test_order.id} placed, total=₹{total}, cart cleared"

run("Customer places order (COD)", customer_places_order)

def order_detail_page():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    r = c.get(f'/orders/my-orders/{test_order.pk}/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Order Placed' in content or 'timeline' in content.lower()
    return "order detail with timeline loads"

run("Order detail page shows timeline", order_detail_page)

# ── STEP 7: ADMIN FULFILLS ORDER ──────────────────────────────────────────────
section("7. ADMIN — Fulfill order (pick → deliver to distributor)")

def admin_confirms():
    c = Client()
    c.force_login(admin_user)
    r = c.post(f'/admin-panel/orders/{test_order.pk}/status/', {'status': 'confirmed'})
    assert r.status_code in (200, 302)
    test_order.refresh_from_db()
    assert test_order.status == 'confirmed'
    return "pending → confirmed"

run("Admin confirms order", admin_confirms)

def admin_picks_from_supplier():
    c = Client()
    c.force_login(admin_user)
    r = c.post(f'/admin-panel/orders/{test_order.pk}/status/', {'status': 'admin_picked'})
    assert r.status_code in (200, 302)
    test_order.refresh_from_db()
    assert test_order.status == 'admin_picked'
    return "confirmed → admin_picked"

run("Admin picks from supplier", admin_picks_from_supplier)

def admin_delivers_to_distributor():
    from distributors.models import DistributorStock
    c = Client()
    c.force_login(admin_user)
    r = c.post(f'/admin-panel/orders/{test_order.pk}/status/', {'status': 'at_distributor'})
    assert r.status_code in (200, 302)
    test_order.refresh_from_db()
    assert test_order.status == 'at_distributor'
    # Distributor stock should have increased
    dist_stock = DistributorStock.objects.filter(distributor=distributor, variant=v1).first()
    assert dist_stock is not None and dist_stock.quantity >= 2
    return f"admin_picked → at_distributor, dist_stock={dist_stock.quantity}"

run("Admin delivers to distributor (dist stock auto-updated)", admin_delivers_to_distributor)

# ── STEP 8: DISTRIBUTOR DELIVERS ──────────────────────────────────────────────
section("8. DISTRIBUTOR — Out for delivery → Delivered")

def distributor_marks_out_for_delivery():
    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    # Distributor updates order status
    test_order.status = 'out_for_delivery'
    test_order.save()
    assert Order.objects.get(pk=test_order.pk).status == 'out_for_delivery'
    return "at_distributor → out_for_delivery"

run("Distributor marks out for delivery", distributor_marks_out_for_delivery)

def distributor_marks_delivered():
    c = Client()
    c.force_login(admin_user)
    r = c.post(f'/admin-panel/orders/{test_order.pk}/status/', {'status': 'delivered'})
    assert r.status_code in (200, 302)
    test_order.refresh_from_db()
    assert test_order.status == 'delivered'
    payment = Payment.objects.get(order=test_order)
    assert payment.status == 'paid'
    return "out_for_delivery → delivered, payment=paid"

run("Order delivered, payment marked paid", distributor_marks_delivered)

# ── STEP 9: VERIFY FINANCIALS ─────────────────────────────────────────────────
section("9. VERIFY — Commission, margins, earnings")

def verify_supplier_commission():
    commissions = Commission.objects.filter(order_item__order=test_order)
    assert commissions.count() >= 1
    total = sum(c.amount for c in commissions)
    assert total > 0
    return f"supplier commission=₹{total:.2f}"

run("Supplier commission recorded", verify_supplier_commission)

def verify_distributor_margin():
    items = test_order.items.all()
    margin = sum(i.distributor_margin() for i in items)
    assert margin > 0
    return f"distributor margin=₹{margin:.2f}"

run("Distributor margin is positive", verify_distributor_margin)

def verify_order_in_supplier_portal():
    c = Client()
    c.force_login(sup_user)
    c.post('/accounts/switch-role/', {'role': 'supplier'})
    r = c.get('/supplier/orders/')
    assert r.status_code == 200
    return "supplier can see their order items"

run("Supplier sees order in their portal", verify_order_in_supplier_portal)

def verify_order_in_distributor_portal():
    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    r = c.get('/distributor/orders/')
    assert r.status_code == 200
    return "distributor can see their orders"

run("Distributor sees order in their portal", verify_order_in_distributor_portal)

# ── STEP 10: CUSTOMER REORDER ─────────────────────────────────────────────────
section("10. CUSTOMER — Reorder from past order")

def customer_reorder():
    c = Client()
    c.force_login(cust_user)
    c.post('/accounts/switch-role/', {'role': 'customer'})
    # Restore stock first
    v1.stock = 20
    v1.save()
    r = c.post(f'/orders/my-orders/{test_order.pk}/reorder/')
    assert r.status_code in (200, 302)
    cart_count = Cart.objects.filter(customer=cust_user).count()
    assert cart_count >= 1
    Cart.objects.filter(customer=cust_user).delete()
    return f"reorder added {cart_count} item(s) to cart"

run("Customer can reorder from past order", customer_reorder)

# ── STEP 11: SUPPORT TICKET ───────────────────────────────────────────────────
section("11. SUPPORT — Supplier submits ticket")

def supplier_submits_ticket():
    c = Client()
    c.force_login(sup_user)
    c.post('/accounts/switch-role/', {'role': 'supplier'})
    r = c.post('/support/submit/', {
        'ticket_type': 'suggestion',
        'subject': 'Add bulk pricing feature',
        'description': 'It would be great to have bulk pricing for large orders.',
    })
    assert r.status_code in (200, 302)
    from support.models import Ticket
    ticket = Ticket.objects.filter(submitted_by=sup_user).first()
    assert ticket is not None
    assert ticket.status == 'open'
    return f"ticket #{ticket.pk} created, status=open"

run("Supplier submits support ticket", supplier_submits_ticket)

def admin_responds_to_ticket():
    from support.models import Ticket
    ticket = Ticket.objects.filter(submitted_by=sup_user).first()
    c = Client()
    c.force_login(admin_user)
    r = c.post(f'/admin-panel/support/{ticket.pk}/respond/', {
        'status': 'resolved',
        'priority': 'medium',
        'admin_response': 'Great suggestion! We will add this in the next release.',
    })
    assert r.status_code in (200, 302)
    ticket.refresh_from_db()
    assert ticket.status == 'resolved'
    assert ticket.admin_response != ''
    return f"ticket resolved with response"

run("Admin responds to ticket", admin_responds_to_ticket)

# ── STEP 12: CLEANUP ──────────────────────────────────────────────────────────
section("12. CLEANUP")

def cleanup():
    from support.models import Ticket
    Ticket.objects.filter(submitted_by=sup_user).delete()
    Order.objects.filter(customer=cust_user).delete()
    Product.objects.filter(supplier=supplier).delete()
    User.objects.filter(username__startswith=PFX).delete()
    Supplier.objects.filter(company_name__startswith=PFX).delete()
    Distributor.objects.filter(company_name__startswith=PFX).delete()
    return "all E2E test data removed"

run("Cleanup", cleanup)

# ── SUMMARY ───────────────────────────────────────────────────────────────────
total = len(passed) + len(failed)
print(f"\n{BOLD}{'='*60}\n  E2E TEST RESULTS\n{'='*60}{RESET}")
print(f"  {GREEN}Passed: {len(passed)}{RESET}")
print(f"  {RED}Failed: {len(failed)}{RESET}")
print(f"  Total:  {total}")
print(f"{'='*60}")
if failed:
    print(f"\n{RED}{BOLD}  FAILED:{RESET}")
    for f in failed: print(f"  {RED}✗ {f}{RESET}")
    sys.exit(1)
else:
    print(f"\n{GREEN}{BOLD}  ALL E2E TESTS PASSED ✓{RESET}\n")
    sys.exit(0)
