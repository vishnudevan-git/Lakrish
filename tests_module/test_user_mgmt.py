"""Quick smoke test for user management URLs."""
import os, sys, django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

if sys.platform == 'win32':
    sys.stdout.reconfigure(encoding='utf-8', errors='replace')

from django.test import Client
from accounts.models import User

admin = User.objects.get(username='admin')
c = Client()
c.force_login(admin)

# Pick a non-admin user to test on
target = User.objects.exclude(username='admin').first()

urls = [
    ('/admin-panel/users/',                        'User list'),
    (f'/admin-panel/users/{target.pk}/',           'User detail'),
    (f'/admin-panel/users/{target.pk}/edit/',      'User edit form'),
    (f'/admin-panel/users/{target.pk}/reset-password/', 'Reset password form'),
]

all_ok = True
for url, label in urls:
    r = c.get(url)
    status = 'OK' if r.status_code == 200 else f'FAIL ({r.status_code})'
    icon = 'v' if r.status_code == 200 else 'X'
    print(f"  [{icon}] {label:35} {url}  ->  {status}")
    if r.status_code != 200:
        all_ok = False

# Test password reset POST
r = c.post(f'/admin-panel/users/{target.pk}/reset-password/', {
    'new_password': 'newpass123',
    'confirm_password': 'newpass123',
})
ok = r.status_code in (200, 302)
print(f"  {'[v]' if ok else '[X]'} POST reset password -> {r.status_code}")

# Test toggle active
was_active = target.is_active
r = c.get(f'/admin-panel/users/{target.pk}/toggle-active/')
target.refresh_from_db()
toggled = target.is_active != was_active
print(f"  {'[v]' if toggled else '[X]'} Toggle active (was {was_active} -> now {target.is_active})")
# Restore
c.get(f'/admin-panel/users/{target.pk}/toggle-active/')

print()
print('All user management URLs working.' if all_ok else 'Some URLs failed.')
