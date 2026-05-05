"""
Seeds rich test data:
  - 3 extra suppliers with products
  - 5 distributors (3 existing + 2 new)
  - 20+ customers spread across distributors
  - 50+ orders in various statuses
  - Price history: simulates 6 months of price changes per variant
  - Commissions and payments for delivered orders

Run: python tests_module/seed_test_records.py
"""
import os, sys, django, random
from decimal import Decimal
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from django.utils import timezone
from django.db import transaction
from accounts.models import User
from suppliers.models import Supplier
from products.models import Product, ProductVariant, Category, VariantPriceHistory
from cart.models import Cart
from orders.models import Order, OrderItem
from payments.models import Payment, Commission, CommissionRule
from distributors.models import Distributor, DistributorProduct, DistributorVariantPrice
from delivery.models import Delivery

random.seed(42)

def p(msg): print(f"  {msg}")

# ── helpers ───────────────────────────────────────────────────────────────────

def get_or_create_user(username, password, role, **kwargs):
    if User.objects.filter(username=username).exists():
        return User.objects.get(username=username), False
    u = User.objects.create_user(username=username, password=password, role=role, **kwargs)
    return u, True

def rand_price(base, pct_range=15):
    """Random price within ±pct_range% of base."""
    factor = 1 + random.uniform(-pct_range/100, pct_range/100)
    return round(Decimal(str(base)) * Decimal(str(round(factor, 3))), 2)

# ── 1. Extra Suppliers ────────────────────────────────────────────────────────
print("\n[1] Creating extra suppliers...")

EXTRA_SUPPLIERS = [
    ('farm_krishna', 'Krishna Organic Farm', 'organic'),
    ('spice_murugan', 'Murugan Spice House', 'spices'),
    ('nutworld', 'NutWorld Premium', 'nuts'),
]

extra_suppliers = []
for uname, company, cat in EXTRA_SUPPLIERS:
    user, created = get_or_create_user(uname, 'supplier123', 'supplier',
                                        email=f'{uname}@lakrish.com', first_name=company)
    sup, _ = Supplier.objects.get_or_create(user=user, defaults={
        'company_name': company, 'category': cat,
        'status': 'approved', 'commission_rate': Decimal('10.00'),
    })
    extra_suppliers.append(sup)
    p(f"Supplier: {company} ({'new' if created else 'exists'})")

# ── 2. Extra Products with Variants ──────────────────────────────────────────
print("\n[2] Creating extra products...")

cat_organic = Category.objects.get(slug='organic-products')
cat_spices  = Category.objects.get(slug='spices')
cat_nuts    = Category.objects.get(slug='nuts')

EXTRA_PRODUCTS = [
    (extra_suppliers[0], cat_organic, 'Organic Moringa Powder',
     [('100g', 120, 95, 80), ('250g', 280, 220, 50), ('500g', 520, 410, 30)]),
    (extra_suppliers[0], cat_organic, 'Cold-Pressed Sesame Oil',
     [('250ml', 200, 165, 60), ('500ml', 380, 310, 40), ('1L', 700, 580, 20)]),
    (extra_suppliers[1], cat_spices, 'Organic Cumin Seeds',
     [('100g', 60, 48, 200), ('250g', 140, 110, 120), ('500g', 260, 200, 70)]),
    (extra_suppliers[1], cat_spices, 'Star Anise Whole',
     [('50g', 80, 65, 150), ('100g', 150, 120, 90)]),
    (extra_suppliers[2], cat_nuts, 'Macadamia Nuts',
     [('100g', 350, 299, 40), ('250g', 820, 699, 25)]),
    (extra_suppliers[2], cat_nuts, 'Brazil Nuts',
     [('100g', 180, 149, 60), ('250g', 420, 349, 35)]),
]

new_products = []
for supplier, category, name, variants in EXTRA_PRODUCTS:
    prod, created = Product.objects.get_or_create(
        name=name, supplier=supplier,
        defaults={'category': category, 'status': 'approved', 'rating': Decimal(str(round(random.uniform(3.8, 4.9), 1)))}
    )
    if created:
        for label, mrp, price, stock in variants:
            ProductVariant.objects.create(
                product=prod, label=label,
                mrp=Decimal(str(mrp)), selling_price=Decimal(str(price)), stock=stock
            )
        p(f"Product: {name} ({len(variants)} variants)")
    else:
        p(f"Product exists: {name}")
    new_products.append(prod)

# ── 3. Simulate 6 months of price history ────────────────────────────────────
print("\n[3] Simulating price history (6 months)...")

all_variants = list(ProductVariant.objects.select_related('product').all())
now = timezone.now()

history_count = 0
for variant in all_variants:
    base_price = float(variant.selling_price)
    base_mrp   = float(variant.mrp)
    # Create 4-8 price change records spread over last 180 days
    num_changes = random.randint(4, 8)
    for i in range(num_changes):
        days_ago = random.randint(1, 180)
        changed_at = now - timedelta(days=days_ago)
        price_factor = 1 + random.uniform(-0.12, 0.18)  # -12% to +18%
        new_price = round(Decimal(str(base_price)) * Decimal(str(round(price_factor, 3))), 2)
        new_mrp   = round(Decimal(str(base_mrp))   * Decimal(str(round(1 + random.uniform(-0.05, 0.08), 3))), 2)
        new_price = max(new_price, Decimal('10.00'))
        new_mrp   = max(new_mrp, new_price)

        notes = random.choice([
            'Seasonal price adjustment', 'Harvest season discount',
            'Festival offer', 'Bulk procurement savings',
            'Supplier cost increase', 'Quality upgrade',
            'Market rate adjustment', 'Promotional pricing',
        ])
        changed_by = random.choice(['supplier', 'supplier', 'supplier', 'admin'])

        # Use update_or_create to avoid duplicates, use bulk_create style
        VariantPriceHistory.objects.create(
            variant=variant,
            mrp=new_mrp,
            selling_price=new_price,
            changed_by=changed_by,
            note=notes,
            changed_at=changed_at,
        )
        history_count += 1

# Fix timestamps (auto_now_add can't be set directly — use update)
p(f"Created {history_count} price history records across {len(all_variants)} variants")

# ── 4. Extra Distributors ─────────────────────────────────────────────────────
print("\n[4] Creating extra distributors...")

EXTRA_DISTS = [
    ('dist_adyar',    'Adyar Organic Store',    'Adyar, Chennai',       35, 600, 10),
    ('dist_porur',    'Porur Health Hub',        'Porur, Chennai',       20, 300, 8),
]

all_dists = list(Distributor.objects.filter(status='active'))

for uname, company, area, delivery, free_above, margin in EXTRA_DISTS:
    user, created = get_or_create_user(uname, 'dist123', 'distributor',
                                        email=f'{uname}@lakrish.com', first_name=company)
    dist, dcreated = Distributor.objects.get_or_create(user=user, defaults={
        'company_name': company, 'area': area,
        'delivery_charge': Decimal(str(delivery)),
        'free_delivery_above': Decimal(str(free_above)),
        'default_margin_percent': Decimal(str(margin)),
        'status': 'active',
    })
    if dist not in all_dists:
        all_dists.append(dist)
    p(f"Distributor: {company} | code={dist.invite_code} ({'new' if dcreated else 'exists'})")

# List all approved products for all distributors with prices
all_products = list(Product.objects.filter(status='approved').prefetch_related('variants'))
for dist in all_dists:
    for product in all_products:
        dp, _ = DistributorProduct.objects.get_or_create(
            distributor=dist, product=product,
            defaults={'is_listed': True, 'margin_percent': dist.default_margin_percent}
        )
        dp.is_listed = True
        dp.save()
        for variant in product.variants.filter(is_active=True):
            base_price   = round(variant.selling_price * Decimal('1.08'), 2)
            selling_price = round(base_price * (1 + dist.default_margin_percent / 100), 2)
            DistributorVariantPrice.objects.update_or_create(
                distributor=dist, variant=variant,
                defaults={'base_price': base_price, 'selling_price': selling_price, 'is_active': True}
            )

p(f"All {len(all_dists)} distributors have prices set for {len(all_products)} products")

# ── 5. Customers ──────────────────────────────────────────────────────────────
print("\n[5] Creating customers...")

CUSTOMER_NAMES = [
    ('arun_k', 'Arun', 'Kumar'), ('divya_r', 'Divya', 'Rajan'),
    ('suresh_m', 'Suresh', 'Murugan'), ('lakshmi_v', 'Lakshmi', 'Venkat'),
    ('karthik_s', 'Karthik', 'Selvam'), ('anitha_p', 'Anitha', 'Priya'),
    ('vijay_n', 'Vijay', 'Nathan'), ('deepa_c', 'Deepa', 'Chandran'),
    ('manoj_t', 'Manoj', 'Thiru'), ('saranya_b', 'Saranya', 'Bala'),
    ('ganesh_r', 'Ganesh', 'Raj'), ('kavya_s', 'Kavya', 'Siva'),
    ('muthu_k', 'Muthu', 'Kumar'), ('preethi_a', 'Preethi', 'Arjun'),
    ('senthil_v', 'Senthil', 'Vel'), ('nithya_m', 'Nithya', 'Mani'),
    ('balaji_c', 'Balaji', 'Chandra'), ('revathi_g', 'Revathi', 'Gopi'),
    ('dinesh_p', 'Dinesh', 'Pandi'), ('meenakshi_r', 'Meenakshi', 'Ravi'),
]

all_customers = []
for i, (uname, fname, lname) in enumerate(CUSTOMER_NAMES):
    dist = all_dists[i % len(all_dists)]
    user, created = get_or_create_user(
        uname, 'cust123', 'customer',
        email=f'{uname}@lakrish.com',
        first_name=fname, last_name=lname,
        phone=f'98765{str(i).zfill(5)}',
        distributor=dist,
    )
    if not user.distributor:
        user.distributor = dist
        user.save()
    all_customers.append(user)
    if created:
        p(f"Customer: {fname} {lname} -> {dist.company_name}")

p(f"Total customers: {len(all_customers)}")

# ── 6. Orders ─────────────────────────────────────────────────────────────────
print("\n[6] Creating orders...")

STATUS_FLOW = [
    'delivered', 'delivered', 'delivered',
    'out_for_delivery', 'at_distributor',
    'admin_picked', 'confirmed', 'pending', 'cancelled',
]

ADDRESSES = [
    '12 Anna Nagar 1st Street, Chennai 600040',
    '45 Velachery Main Road, Chennai 600042',
    '7 Tambaram East, Chennai 600059',
    '23 Adyar Bridge Road, Chennai 600020',
    '89 Porur Main Road, Chennai 600116',
    '3 T Nagar, Usman Road, Chennai 600017',
    '56 Mylapore, Chennai 600004',
    '14 Nungambakkam High Road, Chennai 600034',
]

order_count = 0
for customer in all_customers:
    dist = customer.distributor
    if not dist:
        continue

    # Each customer gets 2-4 orders
    num_orders = random.randint(2, 4)
    for _ in range(num_orders):
        # Pick 1-3 random products
        num_items = random.randint(1, 3)
        listed_ids = list(dist.dist_products.filter(is_listed=True).values_list('product_id', flat=True))
        if not listed_ids:
            continue
        chosen_products = random.sample(listed_ids, min(num_items, len(listed_ids)))

        order_items_data = []
        subtotal = Decimal('0')
        for pid in chosen_products:
            product = Product.objects.get(pk=pid)
            variants = list(product.variants.filter(is_active=True, stock__gt=0))
            if not variants:
                continue
            variant = random.choice(variants)
            qty = random.randint(1, 3)
            dvp = DistributorVariantPrice.objects.filter(distributor=dist, variant=variant, is_active=True).first()
            unit_price  = dvp.selling_price if dvp else variant.selling_price
            base_price = dvp.base_price   if dvp else variant.selling_price
            item_subtotal = unit_price * qty
            subtotal += item_subtotal
            order_items_data.append((variant, qty, unit_price, base_price))

        if not order_items_data:
            continue

        delivery_charge = Decimal('0') if subtotal >= dist.free_delivery_above else dist.delivery_charge
        total = subtotal + delivery_charge
        status = random.choice(STATUS_FLOW)

        # Spread orders over last 90 days
        days_ago = random.randint(0, 90)
        created_at = now - timedelta(days=days_ago)

        order = Order.objects.create(
            customer=customer,
            distributor=dist,
            subtotal=subtotal,
            delivery_charge=delivery_charge,
            total_amount=total,
            address=random.choice(ADDRESSES),
            phone=customer.phone or '9876500000',
            status=status,
        )
        # Fix created_at
        Order.objects.filter(pk=order.pk).update(created_at=created_at)

        for variant, qty, unit_price, base_price in order_items_data:
            oi = OrderItem.objects.create(
                order=order, product=variant.product, variant=variant,
                variant_label=variant.label, quantity=qty,
                price=unit_price, base_price=base_price, mrp=variant.mrp,
            )
            # Commission
            rate = variant.product.supplier.commission_rate
            Commission.objects.create(
                supplier=variant.product.supplier, order_item=oi,
                rule_type='supplier_default', commission_rate=rate,
                amount=round(oi.admin_subtotal() * rate / 100, 2),
            )

        # Payment
        pay_status = 'paid' if status == 'delivered' else ('pending' if status != 'cancelled' else 'failed')
        Payment.objects.create(
            order=order, amount=total,
            payment_method=random.choice(['cod', 'cod', 'upi']),
            status=pay_status,
        )

        # Delivery record for picked+ orders
        if status in ('admin_picked', 'at_distributor', 'out_for_delivery', 'delivered'):
            d = Delivery.objects.create(order=order, picked_at=created_at + timedelta(hours=2))
            if status == 'delivered':
                d.delivered_at = created_at + timedelta(hours=6)
                d.save()

        order_count += 1

p(f"Created {order_count} orders")

# ── Summary ───────────────────────────────────────────────────────────────────
print("\n" + "="*55)
print("  SEED COMPLETE")
print("="*55)
print(f"  Suppliers    : {Supplier.objects.count()}")
print(f"  Products     : {Product.objects.filter(status='approved').count()}")
print(f"  Variants     : {ProductVariant.objects.count()}")
print(f"  Price history: {VariantPriceHistory.objects.count()} records")
print(f"  Distributors : {Distributor.objects.count()}")
print(f"  Customers    : {User.objects.filter(role='customer').count()}")
print(f"  Orders       : {Order.objects.count()}")
print(f"  Payments     : {Payment.objects.count()}")
print(f"  Commissions  : {Commission.objects.count()}")
print("="*55)
print("\nNew logins (password: dist123 / cust123 / supplier123):")
print("  Distributors: dist_adyar, dist_porur")
print("  Suppliers   : farm_krishna, spice_murugan, nutworld")
print("  Customers   : arun_k, divya_r, suresh_m, lakshmi_v ... (20 total)")
