# Document 7 — Quick Reference, Credentials and How to Run

---

## How to Start the Website

Open a terminal/command prompt in the project folder and run:

```bash
python manage.py runserver
```

Then open your browser and go to:
```
http://127.0.0.1:8000
```

To make it accessible on your local network (other devices on same WiFi):
```bash
python manage.py runserver 0.0.0.0:8000
```
Then other devices can visit: `http://<your-computer-ip>:8000`

---

## Login Credentials (Default)

### Admin Account
| Field | Value |
|-------|-------|
| Username | admin |
| Password | admin123 |
| Goes to | Admin Panel Dashboard |
| URL | /admin-panel/dashboard/ |

### Django Built-in Admin
| Field | Value |
|-------|-------|
| URL | /django-admin/ |
| Username | admin |
| Password | admin123 |

### Sample Supplier Accounts (created by seed script)
| Username | Password | Company | Category |
|----------|----------|---------|----------|
| green_farms | supplier123 | Green Farms Organics | Organic |
| nature_basket | supplier123 | Nature Basket | Dry Fruits |
| nutri_hub | supplier123 | NutriHub Traders | Nuts |
| spice_valley | supplier123 | Spice Valley | Spices |
| health_store | supplier123 | Health Store India | Other |

---

## All Website URLs at a Glance

### Customer Pages
| URL | Page |
|-----|------|
| `/` | Homepage |
| `/products/` | Shop / Product listing |
| `/products/<id>/` | Product detail |
| `/cart/` | Shopping cart |
| `/orders/checkout/` | Checkout |
| `/orders/my-orders/` | My order history |
| `/orders/my-orders/<id>/` | Order detail |
| `/accounts/login/` | Login |
| `/accounts/logout/` | Logout |
| `/accounts/register/` | Customer registration |
| `/accounts/register/supplier/` | Supplier registration |
| `/accounts/profile/` | My profile |

### Supplier Portal
| URL | Page |
|-----|------|
| `/supplier/dashboard/` | Supplier dashboard |
| `/supplier/products/` | My products |
| `/supplier/products/add/` | Add new product |
| `/supplier/products/<id>/edit/` | Edit product |
| `/supplier/products/<id>/delete/` | Delete product |
| `/supplier/orders/` | Orders for my products |
| `/supplier/earnings/` | My earnings and commissions |

### Admin Panel
| URL | Page |
|-----|------|
| `/admin-panel/dashboard/` | Admin dashboard |
| `/admin-panel/suppliers/` | Manage suppliers |
| `/admin-panel/suppliers/<id>/approve/` | Approve a supplier |
| `/admin-panel/suppliers/<id>/suspend/` | Suspend a supplier |
| `/admin-panel/suppliers/<id>/commission/` | Set commission rate |
| `/admin-panel/products/` | Manage products |
| `/admin-panel/products/<id>/approve/` | Approve a product |
| `/admin-panel/products/<id>/reject/` | Reject a product |
| `/admin-panel/orders/` | All orders |
| `/admin-panel/orders/<id>/` | Order detail + status update |
| `/admin-panel/categories/` | Manage categories |
| `/admin-panel/reports/` | Sales reports |
| `/django-admin/` | Django built-in admin |

---

## Useful Commands

```bash
# Start the website
python manage.py runserver

# Set up database (first time or after model changes)
python manage.py makemigrations
python manage.py migrate

# Create a new admin user
python manage.py createsuperuser

# Run the setup script (creates admin + categories)
python setup_data.py

# Run the product seeding script (adds 16 sample products)
python seed_products.py

# Collect static files (for production deployment)
python manage.py collectstatic
```

---

## Important Files to Know

| File | Why it matters |
|------|---------------|
| `db.sqlite3` | Your entire database — back this up! |
| `lakrish_mart/settings.py` | Master settings — change timezone, allowed hosts, etc. |
| `media/products/` | All uploaded product images |
| `manage.py` | Main command tool |

---

## How to Add a New Admin User

Option 1 — Using the command line:
```bash
python manage.py createsuperuser
```
Then set the role to 'admin' in Django admin at `/django-admin/`

Option 2 — In Django admin:
1. Go to `/django-admin/`
2. Click Users → Add User
3. Set username and password
4. In the Role field, select "Admin"
5. Check "Staff status" and "Superuser status"
6. Save

---

## How to Change Commission Rate for a Supplier

1. Log in as admin
2. Go to `/admin-panel/suppliers/`
3. Find the supplier
4. In the Commission % column, type the new rate
5. Click "Set"

---

## How to Approve a New Supplier

1. Log in as admin
2. Go to `/admin-panel/suppliers/`
3. Find the supplier with "Pending" badge
4. Click "Approve"
5. The supplier can now log in and add products

---

## How to Approve a New Product

1. Log in as admin
2. Go to `/admin-panel/products/`
3. Find products with "Pending" badge
4. Click "Approve" — product goes live on the website
5. Or click "Reject" — product is hidden

---

## Order Status — What Each Means

| Status | Meaning | Who updates it |
|--------|---------|----------------|
| Pending | Order placed, not yet confirmed | Auto (on order placement) |
| Confirmed | Admin has seen and confirmed | Admin |
| Picked from Supplier | Admin collected from supplier | Admin |
| Out for Delivery | Admin is delivering | Admin |
| Delivered | Customer received the order | Admin |
| Cancelled | Order was cancelled | Admin |

---

## Product Status — What Each Means

| Status | Meaning |
|--------|---------|
| Pending | Supplier uploaded it, waiting for admin review |
| Approved | Admin approved — visible on website |
| Rejected | Admin rejected — not visible on website |

---

## Supplier Status — What Each Means

| Status | Meaning |
|--------|---------|
| Pending | Just registered, waiting for admin approval |
| Approved | Can log in and manage products |
| Suspended | Temporarily blocked by admin |
