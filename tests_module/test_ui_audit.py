"""
UI Audit — Tests every page for 200 OK, no template errors, no broken context.
Run: python tests_module/test_ui_audit.py
"""
import os, sys, django, traceback
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
django.setup()

GREEN='\033[92m'; RED='\033[91m'; CYAN='\033[96m'; RESET='\033[0m'; BOLD='\033[1m'
passed=[]; failed=[]
def ok(m): print(f"  {GREEN}✓{RESET} {m}"); passed.append(m)
def fail(m,e=''): print(f"  {RED}✗{RESET} {m}"); e and print(f"    {RED}{e}{RESET}"); failed.append(m)
def section(t): print(f"\n{BOLD}{CYAN}{'='*55}\n  {t}\n{'='*55}{RESET}")
def run(label, fn):
    try: r=fn(); ok(label+(f' → {r}' if r else ''))
    except Exception as e: fail(label, str(e)); traceback.print_exc()

from django.test import Client
from accounts.models import User
from suppliers.models import Supplier
from distributors.models import Distributor
from products.models import Product, ProductVariant, Category

PFX = 'UI_'

section("0. SETUP")
admin = sup_user = dist_user = cust_user = None
supplier = distributor = product = v1 = None

def setup():
    global admin, sup_user, dist_user, cust_user, supplier, distributor, product, v1
    User.objects.filter(username__startswith=PFX).delete()
    admin = User.objects.filter(username='admin').first()
    if not admin:
        admin = User.objects.create_superuser('admin','a@a.com','admin123',role='admin')

    sup_user = User.objects.create_user(username=PFX+'sup',password='test123',role='supplier',roles='supplier')
    supplier = Supplier.objects.create(user=sup_user,company_name=PFX+'Farms',category='organic',status='approved',commission_rate=10)

    dist_user = User.objects.create_user(username=PFX+'dist',password='test123',role='distributor',roles='distributor')
    distributor = Distributor.objects.create(user=dist_user,company_name=PFX+'Store',
        delivery_charge=30,free_delivery_above=500,default_margin_percent=15,status='active')

    cust_user = User.objects.create_user(username=PFX+'cust',password='test123',role='customer',roles='customer',distributor=distributor)

    cat = Category.objects.filter(slug='test-organic').first()
    if not cat:
        for code in ['U1','U2','U3','U4','U5']:
            if not Category.objects.filter(code=code).exists():
                cat = Category.objects.create(name='UI Test',slug='ui-test',code=code); break
    if not cat: cat = Category.objects.first()

    Product.objects.filter(name=PFX+'Product',supplier=supplier).delete()
    product = Product.objects.create(supplier=supplier,category=cat,name=PFX+'Product',
        status='approved',master_stock_grams=10000,master_unit='g',
        master_price_per_unit=0.2,pricing_mode='auto')
    v1 = ProductVariant.objects.create(product=product,label='250g',selling_price=50,mrp=50,stock=40,unit_grams=250)

    from distributors.models import DistributorProduct, DistributorVariantPrice
    dp,_ = DistributorProduct.objects.get_or_create(distributor=distributor,product=product,defaults={'is_listed':True})
    dp.is_listed=True; dp.save()
    DistributorVariantPrice.objects.update_or_create(distributor=distributor,variant=v1,
        defaults={'base_price':54,'selling_price':62,'is_active':True})
    return "setup complete"

run("Setup test data", setup)

# ── PUBLIC PAGES ──────────────────────────────────────────────────────────────
section("1. PUBLIC PAGES")
guest = Client()

def check(label, url, client=None, method='get', data=None, expect=200):
    c = client or guest
    r = getattr(c, method)(url, data or {})
    assert r.status_code == expect, f"Got {r.status_code}"
    content = r.content.decode('utf-8','replace')
    assert 'TemplateSyntaxError' not in content, "Template syntax error"
    assert 'Exception Value' not in content or 'DEBUG' not in content, "Django error page"
    return f"{r.status_code} OK"

for url,label in [
    ('/','Landing page'),('/accounts/login/','Login'),
    ('/accounts/register/','Register'),('/accounts/forgot-password/','Forgot password'),
    ('/robots.txt','Robots.txt'),
]:
    run(label, lambda u=url,l=label: check(l,u))

# ── ADMIN PANEL ───────────────────────────────────────────────────────────────
section("2. ADMIN PANEL")
ac = Client(); ac.force_login(admin); ac.post('/accounts/switch-role/',{'role':'admin'})

admin_urls = [
    ('/admin-panel/dashboard/','Dashboard'),
    ('/admin-panel/users/','Users'),
    ('/admin-panel/users/?unlinked=1','Unlinked users'),
    ('/admin-panel/users/?deleted=1','Deleted users'),
    ('/admin-panel/suppliers/','Suppliers'),
    ('/admin-panel/distributors/','Distributors'),
    ('/admin-panel/products/','Products'),
    ('/admin-panel/products/?status=pending','Pending products'),
    ('/admin-panel/products/?status=approved','Approved products'),
    ('/admin-panel/products/?status=rejected','Rejected products'),
    ('/admin-panel/orders/','Orders'),
    ('/admin-panel/categories/','Categories'),
    ('/admin-panel/commission/','Commission'),
    ('/admin-panel/stock/','Stock adjust'),
    ('/admin-panel/reports/','Reports'),
    ('/admin-panel/low-stock/','Low stock'),
    ('/admin-panel/coupons/','Coupons'),
    ('/admin-panel/coupons/create/','Coupon create form'),
    ('/admin-panel/reset-requests/','Reset requests'),
    ('/admin-panel/support/','Support tickets'),
    ('/admin-panel/stockist/create/','Stockist create'),
    ('/admin-panel/stockist/restock/','Stockist restock'),
    ('/admin-panel/export/orders/?fmt=csv','Export CSV'),
    (f'/admin-panel/users/{cust_user.pk}/' if cust_user else '/admin-panel/users/','User detail'),
    (f'/admin-panel/users/{cust_user.pk}/edit/' if cust_user else '/admin-panel/users/','User edit'),
]
for url,label in admin_urls:
    run(label, lambda u=url,l=label: check(l,u,ac))

# ── SUPPLIER PORTAL ───────────────────────────────────────────────────────────
section("3. SUPPLIER PORTAL")
sc = Client(); sc.force_login(sup_user); sc.post('/accounts/switch-role/',{'role':'supplier'})

sup_urls = [
    ('/supplier/dashboard/','Dashboard'),
    ('/supplier/products/','Products'),
    ('/supplier/products/add/','Add product form'),
    (f'/supplier/products/{product.pk}/edit/','Edit product'),
    ('/supplier/stock/','Stock manage'),
    ('/supplier/orders/','Orders'),
    ('/supplier/earnings/','Earnings'),
    ('/supplier/price-history/','Price history'),
    ('/supplier/bulk-images/','Bulk images'),
    ('/supplier/payout-history/','Payout history'),
    ('/supplier/telegram/','Telegram link page'),
]
for url,label in sup_urls:
    run(label, lambda u=url,l=label: check(l,u,sc))

# ── DISTRIBUTOR PORTAL ────────────────────────────────────────────────────────
section("4. DISTRIBUTOR PORTAL")
dc = Client(); dc.force_login(dist_user)
dc.post('/accounts/switch-role/',{'role':'distributor'})
# Verify session is set
dc.get('/distributor/dashboard/')  # warm up session

dist_urls = [
    ('/distributor/dashboard/','Dashboard'),
    ('/distributor/products/','Product catalogue'),
    ('/distributor/products/?status=listed','Listed products'),
    ('/distributor/products/?status=unlisted','Unlisted products'),
    ('/distributor/orders/','Orders'),
    ('/distributor/customers/','Customers'),
    ('/distributor/claim-customer/','Claim customer'),
    ('/distributor/my-stock/','My stock'),
    ('/distributor/earnings/','Earnings'),
    ('/distributor/earnings-summary/','Earnings summary'),
    ('/distributor/delivery-slots/','Delivery slots'),
    ('/distributor/reset-requests/','Reset requests'),
    ('/distributor/rewards/','Reward settings'),
    ('/distributor/settings/','Settings'),
]
for url,label in dist_urls:
    run(label, lambda u=url,l=label: check(l,u,dc))

# ── CUSTOMER PORTAL ───────────────────────────────────────────────────────────
section("5. CUSTOMER PORTAL")
cc = Client(); cc.force_login(cust_user); cc.post('/accounts/switch-role/',{'role':'customer'})

cust_urls = [
    ('/','Home'),
    ('/products/','Product list'),
    (f'/products/{product.pk}/','Product detail'),
    ('/cart/','Cart'),
    ('/orders/my-orders/','My orders'),
    ('/wishlist/','Wishlist'),
    ('/accounts/profile/','Profile'),
    ('/accounts/addresses/','Addresses'),
]
for url,label in cust_urls:
    run(label, lambda u=url,l=label: check(l,u,cc))

# Support pages need supplier/distributor role
for url,label in [('/support/submit/','Support submit'),('/support/my-tickets/','My tickets')]:
    run(label, lambda u=url,l=label: check(l,u,sc))

# ── TRANSACTION TESTS ─────────────────────────────────────────────────────────
section("6. TRANSACTION TESTS")

def test_add_to_cart():
    r = cc.post(f'/cart/add/{v1.pk}/',{'quantity':2},HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    assert r.status_code == 200
    import json; d=json.loads(r.content)
    assert d.get('success')==True
    return f"cart_count={d.get('cart_count')}"

run("Add to cart AJAX", test_add_to_cart)

def test_checkout_page():
    r = cc.get('/orders/checkout/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Delivery Details' in content or 'checkout' in content.lower()
    return "checkout loads with address form"

run("Checkout page loads", test_checkout_page)

def test_apply_coupon_invalid():
    import json
    r = cc.post('/orders/apply-coupon/',{'code':'INVALID999','amount':'500'})
    assert r.status_code == 200
    d = json.loads(r.content)
    assert d.get('success') == False
    return "invalid coupon rejected correctly"

run("Invalid coupon rejected", test_apply_coupon_invalid)

def test_wishlist_toggle():
    import json
    r = cc.post(f'/wishlist/toggle/{product.pk}/',HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    assert r.status_code == 200
    d = json.loads(r.content)
    assert 'wishlisted' in d
    # Toggle back
    cc.post(f'/wishlist/toggle/{product.pk}/',HTTP_X_REQUESTED_WITH='XMLHttpRequest')
    return f"wishlisted={d['wishlisted']}"

run("Wishlist toggle works", test_wishlist_toggle)

def test_product_review():
    r = cc.post(f'/products/{product.pk}/review/',{'rating':'5','comment':'Great product!'})
    assert r.status_code in (200,302)
    return "review submitted"

run("Product review submission", test_product_review)

def test_language_switch():
    for lang in ['ta','hi','fr','en']:
        r = cc.post('/i18n/setlang/',{'language':lang,'next':'/'})
        assert r.status_code in (200,302), f"setlang {lang} failed"
    return "all 4 languages switched"

run("Language switching works", test_language_switch)

def test_dark_mode_toggle():
    r = cc.get('/accounts/toggle-dark/')
    assert r.status_code in (200,302)
    return "dark mode toggled"

run("Dark mode toggle", test_dark_mode_toggle)

def test_pincode_lookup_field_present():
    r = cc.get('/orders/checkout/')
    content = r.content.decode('utf-8')
    assert 'pincodeField' in content or 'pincode' in content
    assert 'pincode_lookup.js' in content
    return "pincode field and JS present"

run("Pincode lookup field in checkout", test_pincode_lookup_field_present)

def test_reward_info_in_checkout():
    # Enable rewards first
    from distributors.reward_models import RewardConfig
    config,_ = RewardConfig.objects.get_or_create(distributor=distributor,
        defaults={'is_enabled':True,'min_points_to_redeem':10,'max_redeem_percent':20})
    config.is_enabled=True; config.save()
    # Give some points
    from distributors.rewards import allocate_points
    allocate_points(distributor,cust_user,100,note='Test')
    r = cc.get('/orders/checkout/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Reward' in content or 'reward' in content
    return "reward points section visible at checkout"

run("Reward points shown at checkout", test_reward_info_in_checkout)

def test_support_ticket_submit():
    r = sc.post('/support/submit/',{
        'ticket_type':'suggestion','subject':'Test UI','description':'Testing from UI audit'
    })
    assert r.status_code in (200,302)
    from support.models import Ticket
    t = Ticket.objects.filter(submitted_by=sup_user).first()
    assert t is not None
    t.delete()
    return "ticket submitted and verified"

run("Support ticket submission", test_support_ticket_submit)

def test_order_timeline_page():
    from orders.models import Order
    from payments.models import Payment
    o = Order.objects.create(customer=cust_user,distributor=distributor,
        subtotal=100,delivery_charge=30,total_amount=130,
        address='Test',phone='9999999999',status='out_for_delivery')
    Payment.objects.create(order=o,amount=130,payment_method='cod',status='pending')
    r = cc.get(f'/orders/my-orders/{o.pk}/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'timeline' in content.lower() or 'tl-step' in content
    o.delete()
    return "order timeline renders correctly"

run("Order detail timeline renders", test_order_timeline_page)

def test_no_distributor_page():
    # Customer without distributor should see no_distributor page
    no_dist_user = User.objects.create_user(username=PFX+'nodist',password='test123',role='customer',roles='customer')
    nc = Client(); nc.force_login(no_dist_user); nc.post('/accounts/switch-role/',{'role':'customer'})
    r = nc.get('/products/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'distributor' in content.lower() or 'invite' in content.lower()
    no_dist_user.delete()
    return "no-distributor page shown correctly"

run("Customer without distributor sees invite page", test_no_distributor_page)

# ── CLEANUP ───────────────────────────────────────────────────────────────────
section("7. CLEANUP")

def cleanup():
    from cart.models import Cart
    Cart.objects.filter(customer=cust_user).delete()
    Product.objects.filter(supplier=supplier).delete()
    User.objects.filter(username__startswith=PFX).delete()
    Supplier.objects.filter(company_name__startswith=PFX).delete()
    Distributor.objects.filter(company_name__startswith=PFX).delete()
    return "done"

run("Cleanup", cleanup)

# ── SUMMARY ───────────────────────────────────────────────────────────────────
total=len(passed)+len(failed)
print(f"\n{BOLD}{'='*55}\n  UI AUDIT RESULTS\n{'='*55}{RESET}")
print(f"  {GREEN}Passed: {len(passed)}{RESET}  {RED}Failed: {len(failed)}{RESET}  Total: {total}")
if failed:
    print(f"\n{RED}{BOLD}  FAILED:{RESET}")
    for f in failed: print(f"  {RED}✗ {f}{RESET}")
    sys.exit(1)
else:
    print(f"\n{GREEN}{BOLD}  ALL UI TESTS PASSED ✓{RESET}\n")
    sys.exit(0)
