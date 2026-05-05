"""
Reward Points — Full Test
Run: python tests_module/test_rewards.py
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
from distributors.models import Distributor
from distributors.reward_models import RewardConfig, RewardPoints, RewardTransaction
from distributors.rewards import allocate_points, redeem_points, get_balance, get_redeemable_info
from orders.models import Order
from decimal import Decimal

PFX = 'RWD_'

section("0. SETUP")
dist_user = cust_user = dist = None

def setup():
    global dist_user, cust_user, dist
    User.objects.filter(username__startswith=PFX).delete()
    dist_user = User.objects.create_user(username=PFX+'dist', password='test123', role='distributor', roles='distributor')
    dist = Distributor.objects.create(
        user=dist_user, company_name=PFX+'Store',
        delivery_charge=30, free_delivery_above=500,
        default_margin_percent=15, status='active'
    )
    cust_user = User.objects.create_user(
        username=PFX+'cust', password='test123',
        role='customer', roles='customer', distributor=dist
    )
    return f"dist={dist.company_name}, customer={cust_user.username}"

run("Setup distributor and customer", setup)

section("1. REWARD CONFIG")

def test_create_config():
    config, _ = RewardConfig.objects.get_or_create(
        distributor=dist,
        defaults={'is_enabled': False, 'min_points_to_redeem': 10, 'max_redeem_percent': 20}
    )
    assert not config.is_enabled
    return "config created, disabled by default"

run("RewardConfig created disabled", test_create_config)

def test_enable_config():
    config = dist.reward_config
    config.is_enabled = True
    config.save()
    assert dist.reward_config.is_enabled
    return "rewards enabled"

run("Enable rewards via settings", test_enable_config)

section("2. ALLOCATE POINTS")

def test_allocate_points():
    allocate_points(dist, cust_user, 50, note='Test allocation')
    bal = get_balance(cust_user, dist)
    assert bal.balance == 50
    assert bal.total_earned == 50
    txn = RewardTransaction.objects.filter(reward=bal, transaction_type='allocated').first()
    assert txn is not None
    assert txn.points == 50
    return f"balance=₹{bal.balance}, txn recorded"

run("Distributor allocates ₹50 points", test_allocate_points)

def test_allocate_more():
    allocate_points(dist, cust_user, 30, note='Second allocation')
    bal = get_balance(cust_user, dist)
    assert bal.balance == 80
    assert bal.total_earned == 80
    return f"balance=₹{bal.balance}"

run("Second allocation adds to balance", test_allocate_more)

section("3. REDEEMABLE INFO")

def test_redeemable_info():
    info = get_redeemable_info(cust_user, dist, 500)
    assert info is not None
    assert info['can_redeem'] == True
    assert info['balance'] == 80
    assert info['max_points'] <= 80
    return f"can_redeem=True, balance=₹{info['balance']}, max=₹{info['max_points']}"

run("Redeemable info correct", test_redeemable_info)

def test_below_minimum():
    # Set min to 100 — customer has 80
    config = dist.reward_config
    config.min_points_to_redeem = 100
    config.save()
    info = get_redeemable_info(cust_user, dist, 500)
    assert info['can_redeem'] == False
    config.min_points_to_redeem = 10
    config.save()
    return "below minimum → can_redeem=False"

run("Below minimum → cannot redeem", test_below_minimum)

section("4. REDEEM POINTS")

def test_redeem():
    discount = redeem_points(cust_user, dist, 30)
    assert discount == 30  # 1 point = ₹1
    bal = get_balance(cust_user, dist)
    assert bal.balance == 50  # 80 - 30
    assert bal.total_redeemed == 30
    txn = RewardTransaction.objects.filter(reward=bal, transaction_type='redeemed').first()
    assert txn is not None
    assert txn.points == -30
    return f"redeemed ₹30, balance=₹{bal.balance}"

run("Customer redeems ₹30 points", test_redeem)

def test_cannot_redeem_more_than_balance():
    discount = redeem_points(cust_user, dist, 999)
    assert discount == 50  # capped at balance
    bal = get_balance(cust_user, dist)
    assert bal.balance == 0
    return f"capped at balance, discount=₹{discount}, balance=₹{bal.balance}"

run("Cannot redeem more than balance (capped)", test_cannot_redeem_more_than_balance)

section("5. DISTRIBUTOR PORTAL URLS")

def test_reward_settings_page():
    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    r = c.get('/distributor/rewards/')
    assert r.status_code == 200
    content = r.content.decode('utf-8')
    assert 'Reward Points' in content
    return "200 OK"

run("GET /distributor/rewards/ loads", test_reward_settings_page)

def test_enable_via_post():
    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    r = c.post('/distributor/rewards/', {
        'is_enabled': '1',
        'min_points_to_redeem': '10',
        'max_redeem_percent': '20',
    })
    assert r.status_code in (200, 302)
    dist.reward_config.refresh_from_db()
    assert dist.reward_config.is_enabled
    return "rewards enabled via POST"

run("Enable rewards via POST", test_enable_via_post)

def test_allocate_via_post():
    # Reset balance
    bal = get_balance(cust_user, dist)
    bal.balance = 0; bal.total_earned = 0; bal.save()
    RewardTransaction.objects.filter(reward=bal).delete()

    # Create a delivered order
    order = Order.objects.create(
        customer=cust_user, distributor=dist,
        subtotal=200, delivery_charge=30, total_amount=230,
        address='Test', phone='9999999999', status='delivered'
    )

    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    r = c.post(f'/distributor/orders/{order.pk}/allocate-reward/', {
        'points': '25',
        'note': 'Good customer',
    })
    assert r.status_code in (200, 302)
    bal.refresh_from_db()
    assert bal.balance == 25
    order.delete()
    return f"allocated ₹25 via POST, balance=₹{bal.balance}"

run("Allocate reward via POST endpoint", test_allocate_via_post)

def test_no_double_allocation():
    # Create order and allocate once
    order = Order.objects.create(
        customer=cust_user, distributor=dist,
        subtotal=200, delivery_charge=30, total_amount=230,
        address='Test', phone='9999999999', status='delivered'
    )
    allocate_points(dist, cust_user, 20, order=order)
    bal_before = get_balance(cust_user, dist).balance

    c = Client()
    c.force_login(dist_user)
    c.post('/accounts/switch-role/', {'role': 'distributor'})
    # Try to allocate again
    c.post(f'/distributor/orders/{order.pk}/allocate-reward/', {'points': '20'})
    bal_after = get_balance(cust_user, dist).balance
    assert bal_after == bal_before, "Double allocation should be blocked"
    order.delete()
    return "double allocation blocked"

run("Double allocation for same order blocked", test_no_double_allocation)

section("6. CLEANUP")

def cleanup():
    User.objects.filter(username__startswith=PFX).delete()
    Distributor.objects.filter(company_name__startswith=PFX).delete()
    return "done"

run("Cleanup", cleanup)

total = len(passed)+len(failed)
print(f"\n{BOLD}{'='*55}\n  REWARD TESTS\n{'='*55}{RESET}")
print(f"  {GREEN}Passed: {len(passed)}{RESET}  {RED}Failed: {len(failed)}{RESET}  Total: {total}")
if failed:
    for f in failed: print(f"  {RED}✗ {f}{RESET}")
    sys.exit(1)
else:
    print(f"\n{GREEN}{BOLD}  ALL PASSED ✓{RESET}\n")
    sys.exit(0)
