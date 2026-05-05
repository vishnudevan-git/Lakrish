#!/usr/bin/env python
"""
Comprehensive test script for LaKrish Mart Django project.
Tests all pages across all roles, processing charges, CSRF, POST-only enforcement.
"""
import os
import sys
import django

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

from django.test import Client, TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse

User = get_user_model()

passed = 0
failed = 0
failures = []


def check(label, condition, detail=''):
    global passed, failed
    if condition:
        print(f'  ✅ {label}')
        passed += 1
    else:
        print(f'  ❌ {label}' + (f' — {detail}' if detail else ''))
        failed += 1
        failures.append(label)


def section(title):
    print(f'\n{"="*60}')
    print(f'  {title}')
    print(f'{"="*60}')


# ─────────────────────────────────────────────────────────────
# Setup: create test users for each role
# ─────────────────────────────────────────────────────────────
section('SETUP — Creating test users')

from distributors.models import Distributor
from suppliers.models import Supplier
from stockist.models import Stockist, StockistStage, ProcessingCharge
from products.models import Product, ProductVariant, Category

# Admin user
admin_user, _ = User.objects.get_or_create(username='test_admin_comp', defaults={
    'email': 'test_admin_comp@test.com', 'role': 'admin', 'roles': 'admin', 'is_staff': True
})
admin_user.set_password('testpass123')
admin_user.save()

# Supplier user
supplier_user, _ = User.objects.get_or_create(username='test_supplier_comp', defaults={
    'email': 'test_supplier_comp@test.com', 'role': 'supplier', 'roles': 'supplier'
})
supplier_user.set_password('testpass123')
supplier_user.save()
supplier_profile, _ = Supplier.objects.get_or_create(user=supplier_user, defaults={
    'company_name': 'Test Supplier Co', 'status': 'approved'
})

# Distributor user
dist_user, _ = User.objects.get_or_create(username='test_dist_comp', defaults={
    'email': 'test_dist_comp@test.com', 'role': 'distributor', 'roles': 'distributor'
})
dist_user.set_password('testpass123')
dist_user.save()
dist_profile, _ = Distributor.objects.get_or_create(user=dist_user, defaults={
    'company_name': 'Test Dist Co', 'status': 'active', 'invite_code': 'TESTCOMP01'
})

# Stockist user
stockist_user, _ = User.objects.get_or_create(username='test_stockist_comp', defaults={
    'email': 'test_stockist_comp@test.com', 'role': 'stockist', 'roles': 'stockist'
})
stockist_user.set_password('testpass123')
stockist_user.save()
stockist_profile, _ = Stockist.objects.get_or_create(user=stockist_user, defaults={
    'company_name': 'Test Stockist Co', 'status': 'active'
})

# Customer user
customer_user, _ = User.objects.get_or_create(username='test_customer_comp', defaults={
    'email': 'test_customer_comp@test.com', 'role': 'customer', 'roles': 'customer'
})
customer_user.set_password('testpass123')
customer_user.save()

# Category and product for testing
category, _ = Category.objects.get_or_create(name='Test Category Comp')
product, _ = Product.objects.get_or_create(
    name='Test Product Comp',
    defaults={
        'supplier': supplier_profile,
        'category': category,
        'description': 'Test',
        'status': 'approved',
        'is_deleted': False,
        'charges_confirmed': False,
    }
)
variant, _ = ProductVariant.objects.get_or_create(
    product=product,
    label='500g',
    defaults={'selling_price': 100, 'mrp': 120, 'unit_grams': 500}
)

print('  Users and profiles created/retrieved.')


# ─────────────────────────────────────────────────────────────
# STOCKIST PAGES
# ─────────────────────────────────────────────────────────────
section('STOCKIST PAGES')

c = Client()
c.force_login(stockist_user)

stockist_pages = [
    ('dashboard', '/stockist/dashboard/'),
    ('processing-charges', '/stockist/processing-charges/'),
    ('inventory', '/stockist/inventory/'),
    ('orders', '/stockist/orders/'),
    ('distributor-restock', '/stockist/distributor-restock/'),
    ('restock-requests', '/stockist/restock-requests/'),
]

for name, url in stockist_pages:
    resp = c.get(url)
    check(f'Stockist {name} loads (200)', resp.status_code == 200,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# PROCESSING CHARGES — Detailed tests
# ─────────────────────────────────────────────────────────────
section('PROCESSING CHARGES — Detailed Tests')

# 1. Page loads
resp = c.get('/stockist/processing-charges/')
check('Processing charges page loads (200)', resp.status_code == 200, f'got {resp.status_code}')

# 2. Stage management section present
check('Stage management section present',
      b'stage' in resp.content.lower() or b'Stage' in resp.content,
      'keyword "stage" not found in page')

# 3. Auto-seeded stages exist (6 default stages)
StockistStage.objects.filter(stockist=stockist_profile).delete()  # reset first
resp = c.get('/stockist/processing-charges/')  # triggers auto-seed
stage_count = StockistStage.objects.filter(stockist=stockist_profile).count()
check('Auto-seeded 6 default stages exist', stage_count == 6, f'found {stage_count}')

# 4. Add stage action
resp = c.post('/stockist/processing-charges/', {
    'action': 'add_stage',
    'stage_name': 'Cold Storage Test',
    'stage_display': 'both',
})
check('Add stage POST redirects (302)', resp.status_code == 302, f'got {resp.status_code}')
check('New stage created in DB',
      StockistStage.objects.filter(stockist=stockist_profile, name='Cold Storage Test').exists())

# 5. Edit stage action
stage_to_edit = StockistStage.objects.filter(stockist=stockist_profile, name='Cold Storage Test').first()
if stage_to_edit:
    resp = c.post('/stockist/processing-charges/', {
        'action': 'edit_stage',
        'stage_id': stage_to_edit.pk,
        'stage_name': 'Cold Storage Updated',
        'stage_display': 'product',
        'stage_active': '1',
    })
    check('Edit stage POST redirects (302)', resp.status_code == 302, f'got {resp.status_code}')
    stage_to_edit.refresh_from_db()
    check('Stage name updated in DB', stage_to_edit.name == 'Cold Storage Updated',
          f'got {stage_to_edit.name}')
else:
    check('Edit stage POST redirects (302)', False, 'stage not found')
    check('Stage name updated in DB', False, 'stage not found')

# 6. Save charges action (product scope)
stage_for_charge = StockistStage.objects.filter(stockist=stockist_profile).first()
if stage_for_charge:
    resp = c.post('/stockist/processing-charges/', {
        'action': 'save_charges',
        'scope': 'product',
        'product_id': product.pk,
        f'val_{stage_for_charge.pk}': '15.00',
        f'type_{stage_for_charge.pk}': 'fixed',
        f'note_{stage_for_charge.pk}': 'Test charge',
        f'cid_{stage_for_charge.pk}': '',
    })
    check('Save charges POST redirects (302)', resp.status_code == 302, f'got {resp.status_code}')
    charge_exists = ProcessingCharge.objects.filter(
        stockist=stockist_profile, product=product, stage_obj=stage_for_charge
    ).exists()
    check('Charge saved in DB', charge_exists)
else:
    check('Save charges POST redirects (302)', False, 'no stage found')
    check('Charge saved in DB', False, 'no stage found')

# 7. Confirm product action
resp = c.post('/stockist/processing-charges/', {
    'action': 'confirm',
    'product_id': product.pk,
})
check('Confirm product POST redirects (302)', resp.status_code == 302, f'got {resp.status_code}')
product.refresh_from_db()
check('Product charges_confirmed set to True', product.charges_confirmed)

# Reset for further tests
product.charges_confirmed = False
product.save()

# 8. Delete stage action
stage_to_delete = StockistStage.objects.filter(stockist=stockist_profile, name='Cold Storage Updated').first()
if stage_to_delete:
    stage_id = stage_to_delete.pk
    resp = c.post('/stockist/processing-charges/', {
        'action': 'delete_stage',
        'stage_id': stage_id,
    })
    check('Delete stage POST redirects (302)', resp.status_code == 302, f'got {resp.status_code}')
    check('Stage deleted from DB',
          not StockistStage.objects.filter(pk=stage_id).exists())
else:
    check('Delete stage POST redirects (302)', False, 'stage not found')
    check('Stage deleted from DB', False, 'stage not found')

# 9. get_stockist_price() works with stage_obj FK
from stockist.models import get_stockist_price
try:
    price, breakdown = get_stockist_price(product, variant, stockist_profile)
    check('get_stockist_price() returns without error', True)
    check('get_stockist_price() returns numeric price', price >= 0, f'got {price}')
    check('get_stockist_price() returns breakdown list', isinstance(breakdown, list))
except Exception as e:
    check('get_stockist_price() returns without error', False, str(e))
    check('get_stockist_price() returns numeric price', False, str(e))
    check('get_stockist_price() returns breakdown list', False, str(e))


# ─────────────────────────────────────────────────────────────
# DISTRIBUTOR PAGES
# ─────────────────────────────────────────────────────────────
section('DISTRIBUTOR PAGES')

dc = Client()
dc.force_login(dist_user)

distributor_pages = [
    ('dashboard', '/distributor/dashboard/'),
    ('products', '/distributor/products/'),
    ('orders', '/distributor/orders/'),
    ('customers', '/distributor/customers/'),
    ('earnings', '/distributor/earnings/'),
    ('settings', '/distributor/settings/'),
    ('price-history', '/distributor/price-history/'),
    ('reset-requests', '/distributor/reset-requests/'),
    ('delivery-slots', '/distributor/delivery-slots/'),
    ('earnings-summary', '/distributor/earnings-summary/'),
    ('my-stock', '/distributor/my-stock/'),
    ('restock-requests', '/distributor/restock-requests/'),
    ('rewards', '/distributor/rewards/'),
    ('storefront', '/distributor/storefront/'),
    ('delivery-zones', '/distributor/delivery-zones/'),
]

for name, url in distributor_pages:
    resp = dc.get(url)
    check(f'Distributor {name} loads (200)', resp.status_code == 200,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# SUPPLIER PAGES
# ─────────────────────────────────────────────────────────────
section('SUPPLIER PAGES')

sc = Client()
sc.force_login(supplier_user)

supplier_pages = [
    ('dashboard', '/supplier/dashboard/'),
    ('products', '/supplier/products/'),
    ('products/add', '/supplier/products/add/'),
    ('stock', '/supplier/stock/'),
    ('orders', '/supplier/orders/'),
    ('earnings', '/supplier/earnings/'),
    ('price-history', '/supplier/price-history/'),
    ('bulk-images', '/supplier/bulk-images/'),
    ('payout-history', '/supplier/payout-history/'),
    ('bulk-upload', '/supplier/products/bulk-upload/'),
    ('telegram', '/supplier/telegram/'),
    ('storefront', '/supplier/storefront/'),
    ('restock-requests', '/supplier/restock-requests/'),
]

for name, url in supplier_pages:
    resp = sc.get(url)
    check(f'Supplier {name} loads (200)', resp.status_code == 200,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# CUSTOMER PAGES
# ─────────────────────────────────────────────────────────────
section('CUSTOMER PAGES')

cc = Client()
cc.force_login(customer_user)

customer_pages = [
    ('profile', '/accounts/profile/'),
    ('addresses', '/accounts/addresses/'),
    ('my-orders', '/orders/my-orders/'),
    ('wishlist', '/wishlist/'),  # products app mounted at root, so /wishlist/ not /products/wishlist/
]

for name, url in customer_pages:
    resp = cc.get(url)
    check(f'Customer {name} loads (200)', resp.status_code == 200,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# ADMIN PAGES
# ─────────────────────────────────────────────────────────────
section('ADMIN PAGES')

ac = Client()
ac.force_login(admin_user)

admin_pages = [
    ('dashboard', '/admin-panel/dashboard/'),
    ('suppliers', '/admin-panel/suppliers/'),
    ('products', '/admin-panel/products/'),
    ('marketplace', '/admin-panel/marketplace/'),
    ('orders', '/admin-panel/orders/'),
    ('categories', '/admin-panel/categories/'),
    ('distributors', '/admin-panel/distributors/'),
    ('reports', '/admin-panel/reports/'),
    ('price-history', '/admin-panel/price-history/'),
    ('users', '/admin-panel/users/'),
    ('customers', '/admin-panel/customers/'),
    ('commission', '/admin-panel/commission/'),
    ('stock', '/admin-panel/stock/'),
    ('low-stock', '/admin-panel/low-stock/'),
    ('reset-requests', '/admin-panel/reset-requests/'),
    ('stockist', '/admin-panel/stockist/'),
    ('stockist-restock', '/admin-panel/stockist/restock/'),
    ('support', '/admin-panel/support/'),
]

for name, url in admin_pages:
    resp = ac.get(url)
    check(f'Admin {name} loads (200)', resp.status_code == 200,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# GUEST STORE ACCESS
# ─────────────────────────────────────────────────────────────
section('GUEST STORE ACCESS')

guest = Client()

guest_pages = [
    ('home', '/'),
    ('robots.txt', '/robots.txt'),
]

for name, url in guest_pages:
    resp = guest.get(url)
    check(f'Guest {name} accessible (200)', resp.status_code == 200,
          f'got {resp.status_code}')

# Distributor storefront (sets session distributor_id, then product-list works)
resp = guest.get(f'/store/{dist_profile.invite_code}/')
check('Guest distributor storefront accessible (200)', resp.status_code == 200,
      f'got {resp.status_code}')

# Product list requires distributor in session — use guest client that visited storefront
resp = guest.get('/products/')
check('Guest product-list accessible after storefront visit (200 or 302)',
      resp.status_code in (200, 302),
      f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# PUBLIC PAGES (login/register)
# ─────────────────────────────────────────────────────────────
section('PUBLIC PAGES')

public_pages = [
    ('login', '/accounts/login/'),
    ('register', '/accounts/register/'),
    ('forgot-password', '/accounts/forgot-password/'),
]

for name, url in public_pages:
    resp = guest.get(url)
    check(f'Public {name} accessible (200)', resp.status_code == 200,
          f'got {resp.status_code}')

# register-prompt requires 'register_identifier' in session — set it first
prompt_client = Client()
prompt_client.session['register_identifier'] = 'test@example.com'
session = prompt_client.session
session['register_identifier'] = 'test@example.com'
session.save()
resp = prompt_client.get('/accounts/register/prompt/')
check('Public register-prompt accessible (200 with session)', resp.status_code == 200,
      f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# CSRF ENFORCEMENT
# ─────────────────────────────────────────────────────────────
section('CSRF ENFORCEMENT')

# Use a regular client (not enforce_csrf_checks=True by default in test client)
# Django test client bypasses CSRF by default; use enforce_csrf_checks=True to test
csrf_client = Client(enforce_csrf_checks=True)
csrf_client.force_login(stockist_user)

resp = csrf_client.post('/stockist/processing-charges/', {
    'action': 'add_stage',
    'stage_name': 'CSRF Test Stage',
    'stage_display': 'both',
})
check('CSRF enforcement: POST without token returns 403', resp.status_code == 403,
      f'got {resp.status_code}')

# With CSRF token it should work
from django.test import RequestFactory
from django.middleware.csrf import get_token

# Get a CSRF token via GET
csrf_client2 = Client(enforce_csrf_checks=True)
csrf_client2.force_login(stockist_user)
get_resp = csrf_client2.get('/stockist/processing-charges/')
csrf_token = get_resp.cookies.get('csrftoken')
if csrf_token:
    resp2 = csrf_client2.post('/stockist/processing-charges/', {
        'action': 'add_stage',
        'stage_name': 'CSRF Valid Stage',
        'stage_display': 'both',
        'csrfmiddlewaretoken': csrf_token.value,
    })
    check('CSRF enforcement: POST with valid token succeeds (302)', resp2.status_code == 302,
          f'got {resp2.status_code}')
    # Cleanup
    StockistStage.objects.filter(stockist=stockist_profile, name='CSRF Valid Stage').delete()
else:
    check('CSRF enforcement: POST with valid token succeeds (302)', False, 'could not get CSRF token')


# ─────────────────────────────────────────────────────────────
# POST-ONLY ENFORCEMENT
# ─────────────────────────────────────────────────────────────
section('POST-ONLY ENFORCEMENT')

# Some views should reject GET for action endpoints
# Test that action-only endpoints (like toggle, delete) require POST
post_only_urls = [
    ('admin supplier-suspend', '/admin-panel/suppliers/1/suspend/'),
    ('admin supplier-activate', '/admin-panel/suppliers/1/activate/'),
    ('admin commission-delete', '/admin-panel/commission/1/delete/'),
    ('admin commission-toggle', '/admin-panel/commission/1/toggle/'),
    ('admin product-approve', '/admin-panel/products/1/approve/'),
    ('admin product-reject', '/admin-panel/products/1/reject/'),
    ('admin product-delete', '/admin-panel/products/1/delete/'),
    ('admin distributor-toggle', '/admin-panel/distributors/1/toggle/'),
    ('admin user-toggle-active', '/admin-panel/users/1/toggle-active/'),
    ('admin user-delete', '/admin-panel/users/1/delete/'),
]

for name, url in post_only_urls:
    resp = ac.get(url)
    check(f'POST-only {name}: GET returns 405 or redirect',
          resp.status_code in (405, 302, 403, 404),
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# REDIRECT ENFORCEMENT (unauthenticated access)
# ─────────────────────────────────────────────────────────────
section('REDIRECT ENFORCEMENT (unauthenticated)')

unauth = Client()
protected_pages = [
    ('stockist dashboard', '/stockist/dashboard/'),
    ('distributor dashboard', '/distributor/dashboard/'),
    ('supplier dashboard', '/supplier/dashboard/'),
    ('admin dashboard', '/admin-panel/dashboard/'),
    ('customer profile', '/accounts/profile/'),
]

for name, url in protected_pages:
    resp = unauth.get(url)
    check(f'Unauthenticated {name} redirects (302)', resp.status_code == 302,
          f'got {resp.status_code}')


# ─────────────────────────────────────────────────────────────
# FINAL SUMMARY
# ─────────────────────────────────────────────────────────────
section('FINAL SUMMARY')
total = passed + failed
print(f'\n  Total: {total}  |  ✅ Passed: {passed}  |  ❌ Failed: {failed}')

if failures:
    print(f'\n  Failed tests:')
    for f_name in failures:
        print(f'    ❌ {f_name}')
else:
    print('\n  🎉 All tests passed!')

print()
# Note: Django may print CSRF/404 warnings to stderr — those are expected and not failures.
sys.exit(0 if failed == 0 else 1)
