"""
Fixes missing product images with working Unsplash URLs.
Run: python fix_images.py
"""
import os
import django
import urllib.request
from pathlib import Path

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'lakrish_mart.settings')
django.setup()

from django.core.files import File
from products.models import Product

MEDIA_PRODUCTS = Path('media/products')

FIXES = [
    ("Black Raisins (500g)",              "https://images.unsplash.com/photo-1615485290382-441e4d049cb5?w=400&q=80", "raisins.jpg"),
    ("California Almonds (500g)",         "https://images.unsplash.com/photo-1508061253366-f7da158b6d46?w=400&q=80", "almonds.jpg"),
    ("Cashews W240 (500g)",               "https://images.unsplash.com/photo-1567892737950-30c4db37cd89?w=400&q=80", "cashews.jpg"),
    ("Whole Black Pepper (100g)",         "https://images.unsplash.com/photo-1506368249639-73a05d6f6488?w=400&q=80", "pepper.jpg"),
    ("Cardamom Green (50g)",              "https://images.unsplash.com/photo-1596040033229-a9821ebd058d?w=400&q=80", "cardamom.jpg"),
    ("Flaxseeds (500g)",                  "https://images.unsplash.com/photo-1611171711912-e3f5b1e3e3e3?w=400&q=80", "flaxseeds.jpg"),
]

def download(url, filename):
    dest = MEDIA_PRODUCTS / filename
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
        with urllib.request.urlopen(req, timeout=10) as resp:
            dest.write_bytes(resp.read())
        return dest
    except Exception as e:
        print(f"  Failed {filename}: {e}")
        return None

for name, url, filename in FIXES:
    try:
        product = Product.objects.get(name=name)
    except Product.DoesNotExist:
        print(f"Product not found: {name}")
        continue

    path = download(url, filename)
    if path:
        with open(path, 'rb') as f:
            product.image.save(filename, File(f), save=True)
        print(f"Fixed image: {name}")
    else:
        print(f"Skipped (no image): {name}")

print("Done.")
