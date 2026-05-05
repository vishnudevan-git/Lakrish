"""
Removes all test data created by test_runner.py.
Run when you're ready to clean up:
  python tests_module/clear_test_data.py
"""
import os, sys, django
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

from accounts.models import User

deleted, _ = User.objects.filter(username__startswith='TEST_').delete()
print(f"Deleted {deleted} test records (users + all related data via cascade).")
