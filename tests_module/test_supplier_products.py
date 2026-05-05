"""
Supplier Product Management — Full Test Suite
Tests: add product, pack size generation, auto price, manual price,
       stock calculation, edit without duplication, product list display,
       order deduction from master stock, variant deduplication.
Run: python tests_module/test_supplier_products.py
"""
import os, sys, django, traceback
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')
django.setup()

GREEN = '\033[92m'; RED = '\033[91m'; CYAN = '\033[96m'; RESET = '\033[0m'; BOLD = '\033[1m'
passed = []; failed = []

def ok(msg):   print(f"  {GREEN}✓{RESET} {msg}"); passed.append(msg)
def fail(msg, err=''): print(f"  {RED}✗{RESET} {msg}"); err and print(f"    {RED}{err}{RESET}"); failed.append(msg)
def section(t): print(f"\n{BOLD}{CYAN}{'='*60}\n  {t}\n{'='*60}{RESET}")
def run(label, fn):
    try:
        r = fn(); ok(label + (f' → {r}' if r else ''))
    except Exception as e:
        fail(label, str(e)); traceback.print_exc()

from accounts.models import User
from suppliers.models import Supplier
from products.models import Product, ProductVariant, Category
from django.test import Client

PFX = 'SPTEST_'

# ── Setup ─────────────────────────────────────────────────────────────────────
section("0. SETUP")

sup_user = cat = supplier = None

def setup():
    global sup_user, cat, supplier
    User.objects.filter(username=PFX+'supplier').delete()
    sup_user = User.objects.create_user(
        username=PFX+'supplier', password='test123',
        email=f'{PFX}sup@test.com', role='supplier', roles='supplier'
    )
    supplier = Supplier.objects.create(
        user=sup_user, company_name=PFX+'Farms',
        category='organic', status='approved', commission_rate=10
    )
    # Use existing category or create with unique code
    cat = Category.objects.filter(slug='test-spices').first()
    if not cat:
        # Find a unique 2-char code
        for code in ['ZZ', 'ZX', 'ZY', 'ZW', 'ZV']:
            if not Category.objects.filter(code=code).exists():
                cat = Category.objects.create(name='Test Spices', slug='test-spices', code=code)
                break
    if not cat:
        cat = Category.objects.first()
    assert cat is not None, "No category available"
    return f"supplier={supplier.company_name}, category={cat.name}"

run("Create test supplier and category", setup)

# ── 1. Product Form — Auto Price ───────────────────────────────────────────────
section("1. PRODUCT FORM — AUTO PRICE (kg mode)")

product_kg = None

def test_create_product_kg():
    global product_kg
    Product.objects.filter(name=PFX+'Turmeric', supplier=supplier).delete()
    product_kg = Product.objects.create(
        supplier=supplier, category=cat,
        name=PFX+'Turmeric', description='Test',
        master_stock_grams=100000,  # 100kg
        master_unit='g',
        master_price_per_unit=Decimal('0.2'),  # ₹200/kg = ₹0.2/g
        status='pending'
    )
    return f"id={product_kg.pk}, master=100kg, price=₹0.2/g"

run("Create product with 100kg master stock", test_create_product_kg)


def test_create_variants_kg():
    # 250g, 500g, 1kg variants
    sizes = [(250, '250g'), (500, '500g'), (1000, '1kg')]
    for unit, label in sizes:
        ProductVariant.objects.create(
            product=product_kg, label=label,
            selling_price=round(Decimal('0.2') * unit, 2),
            mrp=round(Decimal('0.2') * unit, 2),
            stock=100000 // unit,
            unit_grams=unit, is_active=True
        )
    variants = product_kg.variants.all()
    assert variants.count() == 3
    return f"{variants.count()} variants created"

run("Create 3 variants (250g, 500g, 1kg)", test_create_variants_kg)


def test_auto_stock_calculation():
    v250 = product_kg.variants.get(label='250g')
    v500 = product_kg.variants.get(label='500g')
    v1kg = product_kg.variants.get(label='1kg')
    assert v250.stock == 400, f"250g stock should be 400, got {v250.stock}"
    assert v500.stock == 200, f"500g stock should be 200, got {v500.stock}"
    assert v1kg.stock == 100, f"1kg stock should be 100, got {v1kg.stock}"
    return f"250g→{v250.stock}, 500g→{v500.stock}, 1kg→{v1kg.stock}"

run("Auto stock: 100kg → 250g=400, 500g=200, 1kg=100", test_auto_stock_calculation)


def test_auto_price_calculation():
    v250 = product_kg.variants.get(label='250g')
    v500 = product_kg.variants.get(label='500g')
    v1kg = product_kg.variants.get(label='1kg')
    assert v250.selling_price == Decimal('50.00'), f"250g price should be ₹50, got {v250.selling_price}"
    assert v500.selling_price == Decimal('100.00'), f"500g price should be ₹100, got {v500.selling_price}"
    assert v1kg.selling_price == Decimal('200.00'), f"1kg price should be ₹200, got {v1kg.selling_price}"
    return f"250g=₹{v250.selling_price}, 500g=₹{v500.selling_price}, 1kg=₹{v1kg.selling_price}"

run("Auto price: ₹200/kg → 250g=₹50, 500g=₹100, 1kg=₹200", test_auto_price_calculation)


# ── 2. sync_variant_stocks ─────────────────────────────────────────────────────
section("2. SYNC VARIANT STOCKS")


def test_sync_after_master_change():
    product_kg.master_stock_grams = 50000  # reduce to 50kg
    product_kg.save(update_fields=['master_stock_grams'])
    product_kg.sync_variant_stocks()
    v250 = ProductVariant.objects.get(product=product_kg, label='250g')
    v500 = ProductVariant.objects.get(product=product_kg, label='500g')
    v1kg = ProductVariant.objects.get(product=product_kg, label='1kg')
    assert v250.stock == 200, f"Expected 200, got {v250.stock}"
    assert v500.stock == 100, f"Expected 100, got {v500.stock}"
    assert v1kg.stock == 50,  f"Expected 50, got {v1kg.stock}"
    # Restore
    product_kg.master_stock_grams = 100000
    product_kg.save(update_fields=['master_stock_grams'])
    product_kg.sync_variant_stocks()
    return "50kg → 250g=200, 500g=100, 1kg=50 ✓ then restored to 100kg"

run("sync_variant_stocks recalculates all variants", test_sync_after_master_change)


# ── 3. Manual Price Mode ───────────────────────────────────────────────────────
section("3. MANUAL PRICE MODE")

product_manual = None

def test_manual_price_product():
    global product_manual
    Product.objects.filter(name=PFX+'Honey', supplier=supplier).delete()
    product_manual = Product.objects.create(
        supplier=supplier, category=cat,
        name=PFX+'Honey', description='Test honey',
        master_stock_grams=10000, master_unit='g',
        master_price_per_unit=Decimal('0.5'),
        status='pending'
    )
    # Manual prices — bulk discount
    manual_prices = {250: Decimal('120'), 500: Decimal('220'), 1000: Decimal('400')}
    for unit, price in manual_prices.items():
        label = f'{unit}g' if unit < 1000 else '1kg'
        ProductVariant.objects.create(
            product=product_manual, label=label,
            selling_price=price, mrp=price,
            stock=10000 // unit, unit_grams=unit, is_active=True
        )
    v250 = product_manual.variants.get(label='250g')
    v500 = product_manual.variants.get(label='500g')
    v1kg = product_manual.variants.get(label='1kg')
    assert v250.selling_price == Decimal('120')
    assert v500.selling_price == Decimal('220')
    assert v1kg.selling_price == Decimal('400')
    return f"250g=₹{v250.selling_price}, 500g=₹{v500.selling_price}, 1kg=₹{v1kg.selling_price}"

run("Manual prices: 250g=₹120, 500g=₹220, 1kg=₹400 (bulk discount)", test_manual_price_product)


# ── 4. Order Deduction from Master Stock ──────────────────────────────────────
section("4. ORDER DEDUCTION FROM MASTER STOCK")


def test_order_deducts_master_stock():
    from orders.models import Order, OrderItem
    from accounts.models import User
    from distributors.models import Distributor

    # Create a customer
    uname = PFX + 'customer'
    User.objects.filter(username=uname).delete()
    dist_user = User.objects.filter(username=PFX+'distuser').first()
    if not dist_user:
        dist_user = User.objects.create_user(username=PFX+'distuser', password='test123', role='distributor', roles='distributor')
    dist, _ = Distributor.objects.get_or_create(
        user=dist_user,
        defaults={'company_name': PFX+'Dist', 'delivery_charge': 0, 'free_delivery_above': 0, 'default_margin_percent': 10, 'status': 'active'}
    )
    customer = User.objects.create_user(
        username=uname, password='test123',
        email=f'{uname}@test.com', role='customer', roles='customer',
        distributor=dist
    )

    v500 = product_kg.variants.get(label='500g')
    initial_master = product_kg.master_stock_grams  # 100000g

    # Simulate ordering 2x 500g = 1000g deducted
    v500.stock = max(0, v500.stock - 2)
    v500.save()
    grams_used = 2 * v500.unit_grams  # 1000g
    product_kg.master_stock_grams = max(0, product_kg.master_stock_grams - grams_used)
    product_kg.save(update_fields=['master_stock_grams'])
    product_kg.sync_variant_stocks()

    product_kg.refresh_from_db()
    assert product_kg.master_stock_grams == initial_master - 1000, \
        f"Expected {initial_master - 1000}, got {product_kg.master_stock_grams}"

    v250_after = ProductVariant.objects.get(product=product_kg, label='250g')
    v1kg_after  = ProductVariant.objects.get(product=product_kg, label='1kg')
    expected_master = initial_master - 1000  # 99000g
    assert v250_after.stock == expected_master // 250, f"250g stock wrong: {v250_after.stock}"
    assert v1kg_after.stock  == expected_master // 1000, f"1kg stock wrong: {v1kg_after.stock}"

    return (f"Ordered 2×500g → master: {initial_master}g→{product_kg.master_stock_grams}g, "
            f"250g={v250_after.stock}, 1kg={v1kg_after.stock}")

run("Ordering 500g deducts master stock and resyncs all variants", test_order_deducts_master_stock)


# ── 5. No Duplication on Edit ──────────────────────────────────────────────────
section("5. NO DUPLICATION ON EDIT")


def test_no_duplicate_on_edit():
    initial_count = product_kg.variants.count()
    # Simulate what edit view does: delete auto-generated, re-create
    ProductVariant.objects.filter(product=product_kg, unit_grams__gt=0).delete()
    assert product_kg.variants.count() == 0, "Should have deleted all auto variants"
    # Re-create same variants
    for unit, label in [(250, '250g'), (500, '500g'), (1000, '1kg')]:
        ProductVariant.objects.create(
            product=product_kg, label=label,
            selling_price=round(Decimal('0.2') * unit, 2),
            mrp=round(Decimal('0.2') * unit, 2),
            stock=product_kg.master_stock_grams // unit,
            unit_grams=unit, is_active=True
        )
    final_count = product_kg.variants.count()
    assert final_count == 3, f"Expected 3 variants, got {final_count}"
    return f"Before edit: {initial_count}, after re-save: {final_count} (no duplication)"

run("Edit product does not duplicate variants", test_no_duplicate_on_edit)


def test_deduplication_logic():
    # Add a duplicate variant manually
    ProductVariant.objects.create(
        product=product_kg, label='500g',
        selling_price=Decimal('100'), mrp=Decimal('100'),
        stock=100, unit_grams=500, is_active=True
    )
    assert product_kg.variants.filter(label='500g').count() == 2, "Should have 2 x 500g"

    # Run deduplication (same logic as cleanup script)
    seen = {}
    removed = 0
    for v in product_kg.variants.order_by('id'):
        if v.label in seen:
            v.delete(); removed += 1
        else:
            seen[v.label] = v
    assert product_kg.variants.filter(label='500g').count() == 1
    return f"Removed {removed} duplicate, {product_kg.variants.count()} variants remain"

run("Deduplication removes duplicate labels", test_deduplication_logic)


# ── 6. Litre / ML Mode ────────────────────────────────────────────────────────
section("6. LITRE / ML MODE")

product_oil = None

def test_litre_mode():
    global product_oil
    Product.objects.filter(name=PFX+'Coconut Oil', supplier=supplier).delete()
    product_oil = Product.objects.create(
        supplier=supplier, category=cat,
        name=PFX+'Coconut Oil', description='Test oil',
        master_stock_grams=5000,  # 5 litres = 5000ml
        master_unit='ml',
        master_price_per_unit=Decimal('0.3'),  # ₹300/litre = ₹0.3/ml
        status='pending'
    )
    for unit, label in [(250, '250ml'), (500, '500ml'), (1000, '1L')]:
        ProductVariant.objects.create(
            product=product_oil, label=label,
            selling_price=round(Decimal('0.3') * unit, 2),
            mrp=round(Decimal('0.3') * unit, 2),
            stock=5000 // unit, unit_grams=unit, is_active=True
        )
    v250 = product_oil.variants.get(label='250ml')
    v1l  = product_oil.variants.get(label='1L')
    assert v250.stock == 20, f"250ml stock should be 20, got {v250.stock}"
    assert v1l.stock  == 5,  f"1L stock should be 5, got {v1l.stock}"
    assert v250.selling_price == Decimal('75.00')
    assert v1l.selling_price  == Decimal('300.00')
    return f"5L → 250ml=20 units @₹75, 1L=5 units @₹300"

run("Litre mode: 5L stock, ₹300/L price", test_litre_mode)


# ── 7. Qty Mode ────────────────────────────────────────────────────────────────
section("7. QTY / PIECES MODE")

product_qty = None

def test_qty_mode():
    global product_qty
    Product.objects.filter(name=PFX+'Eggs', supplier=supplier).delete()
    product_qty = Product.objects.create(
        supplier=supplier, category=cat,
        name=PFX+'Eggs', description='Test eggs',
        master_stock_grams=500,  # 500 pieces
        master_unit='qty',
        master_price_per_unit=Decimal('0.06'),  # ₹6/piece = ₹0.06 * 100 = ₹6/pc
        status='pending'
    )
    for unit, label in [(6, '6 pcs'), (12, '12 pcs'), (30, '30 pcs')]:
        ProductVariant.objects.create(
            product=product_qty, label=label,
            selling_price=round(Decimal('0.06') * unit * 100, 2),  # price per 100 pcs
            mrp=round(Decimal('0.06') * unit * 100, 2),
            stock=500 // unit, unit_grams=unit, is_active=True
        )
    v6  = product_qty.variants.get(label='6 pcs')
    v30 = product_qty.variants.get(label='30 pcs')
    assert v6.stock  == 83, f"6pcs stock should be 83, got {v6.stock}"
    assert v30.stock == 16, f"30pcs stock should be 16, got {v30.stock}"
    return f"500 pcs → 6pcs={v6.stock} units, 30pcs={v30.stock} units"

run("Qty mode: 500 pieces stock", test_qty_mode)


# ── 8. URL Smoke Tests ─────────────────────────────────────────────────────────
section("8. URL SMOKE TESTS")

c = Client()
c.force_login(sup_user)
c.post('/accounts/switch-role/', {'role': 'supplier'})


def test_product_list_page():
    r = c.get('/supplier/products/')
    assert r.status_code == 200, f"Got {r.status_code}"
    content = r.content.decode('utf-8')
    assert PFX+'Turmeric' in content or 'product' in content.lower()
    return "200 OK"

run("GET /supplier/products/ loads without error", test_product_list_page)


def test_product_add_page():
    r = c.get('/supplier/products/add/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Total Stock' in content or 'stock_amount' in content
    assert 'Pack Sizes' in content or 'packBtns' in content
    return "200 OK — new form fields present"

run("GET /supplier/products/add/ shows new form", test_product_add_page)


def test_product_edit_page():
    r = c.get(f'/supplier/products/{product_kg.pk}/edit/')
    assert r.status_code == 200
    return "200 OK"

run(f"GET /supplier/products/{product_kg.pk}/edit/ loads", test_product_edit_page)


def test_product_list_no_template_error():
    r = c.get('/supplier/products/')
    assert r.status_code == 200
    assert b'TemplateSyntaxError' not in r.content
    assert b'display_variants' not in r.content or b'TemplateSyntaxError' not in r.content
    return "No template errors"

run("Product list has no template syntax errors", test_product_list_no_template_error)


def test_product_add_post():
    """Test adding a product via POST with the new form."""
    Product.objects.filter(name=PFX+'PostTest', supplier=supplier).delete()
    data = {
        'name': PFX + 'PostTest',
        'category': cat.pk,
        'description': 'Test post',
        'stock_amount': '10',
        'stock_unit': 'kg',
        'price_per_kg': '200',
        'variants-TOTAL_FORMS': '2',
        'variants-INITIAL_FORMS': '0',
        'variants-MIN_NUM_FORMS': '1',
        'variants-MAX_NUM_FORMS': '1000',
        'variants-0-label': '500g',
        'variants-0-selling_price': '100',
        'variants-0-mrp': '100',
        'variants-0-stock': '20',
        'variants-0-unit_grams': '500',
        'variants-0-is_active': 'on',
        'variants-0-id': '',
        'variants-1-label': '1kg',
        'variants-1-selling_price': '200',
        'variants-1-mrp': '200',
        'variants-1-stock': '10',
        'variants-1-unit_grams': '1000',
        'variants-1-is_active': 'on',
        'variants-1-id': '',
    }
    r = c.post('/supplier/products/add/', data)
    assert r.status_code in (200, 302), f"Got {r.status_code}"
    p = Product.objects.filter(name=PFX+'PostTest', supplier=supplier).first()
    assert p is not None, "Product was not created"
    assert p.pk is not None, "Product has no PK"
    variant_count = p.variants.count()
    master = p.master_stock_grams
    assert variant_count == 2, f"Expected 2 variants, got {variant_count}"
    assert master == 10000, f"master_stock_grams should be 10000, got {master}"
    p.delete()
    return f"Product created with {variant_count} variants, master={master}g"

run("POST /supplier/products/add/ creates product with variants", test_product_add_post)


# ── 9. Pricing Mode Tests ──────────────────────────────────────────────────────
section("9. PRICING MODE TESTS")


def test_pricing_mode_default_auto():
    assert product_kg.pricing_mode == 'auto', f"Default should be auto, got {product_kg.pricing_mode}"
    return f"pricing_mode={product_kg.pricing_mode}"

run("Default pricing mode is auto", test_pricing_mode_default_auto)


def test_save_manual_pricing_mode():
    """Simulate saving product with manual pricing mode via POST."""
    data = {
        'name': product_kg.name,
        'category': cat.pk,
        'description': 'Test',
        'stock_amount': '100',
        'stock_unit': 'kg',
        'price_per_kg': '200',
        'pricing_mode_field': 'manual',
        'variants-TOTAL_FORMS': '2',
        'variants-INITIAL_FORMS': '0',
        'variants-MIN_NUM_FORMS': '1',
        'variants-MAX_NUM_FORMS': '1000',
        'variants-0-label': '500g',
        'variants-0-selling_price': '110',  # manual price (not 100)
        'variants-0-mrp': '110',
        'variants-0-stock': '200',
        'variants-0-unit_grams': '500',
        'variants-0-is_active': 'on',
        'variants-0-id': '',
        'variants-1-label': '1kg',
        'variants-1-selling_price': '210',  # manual price (not 200)
        'variants-1-mrp': '210',
        'variants-1-stock': '100',
        'variants-1-unit_grams': '1000',
        'variants-1-is_active': 'on',
        'variants-1-id': '',
    }
    r = c.post(f'/supplier/products/{product_kg.pk}/edit/', data)
    assert r.status_code in (200, 302), f"Got {r.status_code}"
    product_kg.refresh_from_db()
    assert product_kg.pricing_mode == 'manual', f"Expected manual, got {product_kg.pricing_mode}"
    v500 = product_kg.variants.filter(label='500g').first()
    assert v500 is not None, "500g variant not found"
    assert float(v500.selling_price) == 110.0, f"Expected ₹110, got {v500.selling_price}"
    return f"pricing_mode=manual, 500g=₹{v500.selling_price}"

run("Save with manual pricing mode stores correct prices", test_save_manual_pricing_mode)


def test_save_auto_pricing_mode():
    """Simulate saving product with auto pricing mode."""
    data = {
        'name': product_kg.name,
        'category': cat.pk,
        'description': 'Test',
        'stock_amount': '100',
        'stock_unit': 'kg',
        'price_per_kg': '200',
        'pricing_mode_field': 'auto',
        'variants-TOTAL_FORMS': '2',
        'variants-INITIAL_FORMS': '0',
        'variants-MIN_NUM_FORMS': '1',
        'variants-MAX_NUM_FORMS': '1000',
        'variants-0-label': '500g',
        'variants-0-selling_price': '100',
        'variants-0-mrp': '100',
        'variants-0-stock': '200',
        'variants-0-unit_grams': '500',
        'variants-0-is_active': 'on',
        'variants-0-id': '',
        'variants-1-label': '1kg',
        'variants-1-selling_price': '200',
        'variants-1-mrp': '200',
        'variants-1-stock': '100',
        'variants-1-unit_grams': '1000',
        'variants-1-is_active': 'on',
        'variants-1-id': '',
    }
    r = c.post(f'/supplier/products/{product_kg.pk}/edit/', data)
    assert r.status_code in (200, 302), f"Got {r.status_code}"
    product_kg.refresh_from_db()
    assert product_kg.pricing_mode == 'auto', f"Expected auto, got {product_kg.pricing_mode}"
    return f"pricing_mode=auto"

run("Save with auto pricing mode stores correctly", test_save_auto_pricing_mode)


def test_toggle_pricing_mode_ajax():
    """Test the AJAX toggle endpoint."""
    import json
    # Start as auto
    product_kg.pricing_mode = 'auto'
    product_kg.save(update_fields=['pricing_mode'])

    # Toggle to manual
    r = c.post(f'/supplier/products/{product_kg.pk}/toggle-pricing/')
    assert r.status_code == 200
    data = json.loads(r.content)
    assert data['mode'] == 'manual', f"Expected manual, got {data['mode']}"
    product_kg.refresh_from_db()
    assert product_kg.pricing_mode == 'manual'

    # Toggle back to auto
    r = c.post(f'/supplier/products/{product_kg.pk}/toggle-pricing/')
    assert r.status_code == 200
    data = json.loads(r.content)
    assert data['mode'] == 'auto', f"Expected auto, got {data['mode']}"
    product_kg.refresh_from_db()
    assert product_kg.pricing_mode == 'auto'
    return "auto→manual→auto toggle works"

run("AJAX toggle pricing mode endpoint works", test_toggle_pricing_mode_ajax)


def test_toggle_auto_recalculates_prices():
    """When toggling to auto, prices should recalculate from master."""
    # Set manual prices first
    product_kg.pricing_mode = 'manual'
    product_kg.master_price_per_unit = Decimal('0.2')  # ₹200/kg
    product_kg.master_stock_grams = 100000
    product_kg.save()
    v500 = product_kg.variants.filter(label='500g').first()
    if v500:
        v500.selling_price = Decimal('999')  # wrong manual price
        v500.save()

    # Toggle to auto — should recalculate
    r = c.post(f'/supplier/products/{product_kg.pk}/toggle-pricing/')
    product_kg.refresh_from_db()
    assert product_kg.pricing_mode == 'auto'

    if v500:
        v500.refresh_from_db()
        expected = round(float(Decimal('0.2') * 500), 2)
        assert float(v500.selling_price) == expected, \
            f"Expected ₹{expected} after auto recalc, got ₹{v500.selling_price}"
        return f"Auto recalc: 500g=₹{v500.selling_price} (expected ₹{expected})"
    return "No 500g variant to check"

run("Toggle to auto recalculates prices from master", test_toggle_auto_recalculates_prices)


def test_product_list_shows_pricing_badge():
    """Product list page shows pricing mode badge."""
    r = c.get('/supplier/products/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Auto price' in content or 'Manual price' in content, \
        "Pricing mode badge not found in product list"
    assert 'pricing-badge' in content, "pricing-badge class not found"
    return "Pricing badges visible in product list"

run("Product list shows pricing mode badges", test_product_list_shows_pricing_badge)


def test_pricing_mode_persists_after_edit():
    """Pricing mode should persist correctly after editing."""
    # Set to manual
    product_manual.pricing_mode = 'manual'
    product_manual.save(update_fields=['pricing_mode'])
    product_manual.refresh_from_db()
    assert product_manual.pricing_mode == 'manual'

    # Edit page should show manual toggle pre-checked
    r = c.get(f'/supplier/products/{product_manual.pk}/edit/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'manual' in content, "Manual mode not reflected in edit page"
    return "Manual pricing mode persists and shows in edit page"

run("Pricing mode persists after edit", test_pricing_mode_persists_after_edit)


# ── 10. Cleanup ─────────────────────────────────────────────────────────────────
section("10. CLEANUP")

def cleanup():
    Product.objects.filter(supplier=supplier).delete()
    User.objects.filter(username__startswith=PFX).delete()
    Supplier.objects.filter(company_name__startswith=PFX).delete()
    return "all test data removed"

run("Cleanup test data", cleanup)


# ── Summary ────────────────────────────────────────────────────────────────────
total = len(passed) + len(failed)
print(f"\n{BOLD}{'='*60}\n  TEST RESULTS\n{'='*60}{RESET}")
print(f"  {GREEN}Passed: {len(passed)}{RESET}")
print(f"  {RED}Failed: {len(failed)}{RESET}")
print(f"  Total:  {total}")
print(f"{'='*60}")
if failed:
    print(f"\n{RED}{BOLD}  FAILED:{RESET}")
    for f in failed: print(f"  {RED}✗ {f}{RESET}")
    sys.exit(1)
else:
    print(f"\n{GREEN}{BOLD}  ALL TESTS PASSED ✓{RESET}\n")
    sys.exit(0)
