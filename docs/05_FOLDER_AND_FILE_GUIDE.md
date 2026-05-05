# Document 5 — Every Folder and File Explained

---

## The Big Picture

The project lives in one main folder. Here is what everything is:

```
Lakrish/                        ← Main project folder (everything lives here)
│
├── lakrish_mart/               ← Project settings and configuration
├── accounts/                   ← Login, registration, user roles
├── suppliers/                  ← Supplier portal
├── products/                   ← Product listings and categories
├── cart/                       ← Shopping cart
├── orders/                     ← Order management
├── payments/                   ← Payments and commissions
├── admin_panel/                ← Admin dashboard
├── delivery/                   ← Delivery tracking
│
├── templates/                  ← All HTML page designs
├── static/                     ← CSS, images, JavaScript files
├── media/                      ← Uploaded product photos
│
├── db.sqlite3                  ← The database (all your data)
├── manage.py                   ← The main command tool
├── setup_data.py               ← Script to create admin + categories
└── seed_products.py            ← Script to add sample products
```

---

## Root Level Files

### `manage.py`
The main tool to control the website. You run commands like:
- `python manage.py runserver` → starts the website
- `python manage.py migrate` → sets up the database
- `python manage.py createsuperuser` → creates an admin account

### `db.sqlite3`
The database file. Contains ALL data (users, products, orders, etc.)
**Back this up regularly!**

### `setup_data.py`
A one-time script that:
- Creates the admin user (username: admin, password: admin123)
- Creates the 5 default categories

### `seed_products.py`
A one-time script that:
- Creates 5 sample supplier accounts
- Downloads product images from the internet
- Creates 16 sample products with real prices

---

## `lakrish_mart/` — Project Brain

This folder controls the entire project.

| File | What it does |
|------|-------------|
| `settings.py` | Master settings: database location, installed apps, media folder, timezone (Asia/Kolkata), login URLs |
| `urls.py` | The main address book — tells Django which app handles which URL |
| `wsgi.py` | Used when deploying to a real web server |
| `asgi.py` | Used for async/real-time features (not used yet) |

---

## `accounts/` — Users and Login

Handles everything about user accounts.

| File | What it does |
|------|-------------|
| `models.py` | Defines the User table — adds `role` (admin/supplier/customer) and `phone` fields to Django's default user |
| `forms.py` | The registration forms for customers and suppliers |
| `views.py` | The logic for login, logout, register, profile pages |
| `urls.py` | URL addresses: `/accounts/login/`, `/accounts/register/`, etc. |
| `admin.py` | Makes users visible and editable in Django's built-in admin |

---

## `suppliers/` — Supplier Portal

Everything the supplier sees and does.

| File | What it does |
|------|-------------|
| `models.py` | Defines the Supplier table (company name, category, status, commission rate) |
| `views.py` | Dashboard, add/edit/delete products, view orders, view earnings |
| `urls.py` | URL addresses: `/supplier/dashboard/`, `/supplier/products/`, etc. |
| `admin.py` | Makes suppliers visible in Django admin |

---

## `products/` — Product Listings

Everything about products shown to customers.

| File | What it does |
|------|-------------|
| `models.py` | Defines Category and Product tables |
| `forms.py` | The form suppliers use to add/edit products |
| `views.py` | Homepage, product list with filters, product detail page |
| `urls.py` | URL addresses: `/` (home), `/products/`, `/products/<id>/` |
| `admin.py` | Makes products and categories editable in Django admin |

---

## `cart/` — Shopping Cart

Manages what customers add to their cart.

| File | What it does |
|------|-------------|
| `models.py` | Defines the Cart table (customer + product + quantity) |
| `views.py` | Add to cart, update quantity, remove item, view cart |
| `urls.py` | URL addresses: `/cart/`, `/cart/add/<id>/`, `/cart/remove/<id>/` |
| `context_processors.py` | A special helper that counts cart items and shows the number badge on the navbar on every page |

---

## `orders/` — Order Management

Handles the checkout and order tracking.

| File | What it does |
|------|-------------|
| `models.py` | Defines Order and OrderItem tables |
| `views.py` | Checkout page, place order, view order list, view order detail |
| `urls.py` | URL addresses: `/orders/checkout/`, `/orders/my-orders/`, etc. |
| `admin.py` | Makes orders visible in Django admin |

---

## `payments/` — Payments and Commissions

Tracks money flow.

| File | What it does |
|------|-------------|
| `models.py` | Defines Payment table (per order) and Commission table (per order item) |
| `admin.py` | Makes payments and commissions visible in Django admin |
| `urls.py` | Currently empty (no separate payment pages yet) |

---

## `admin_panel/` — Owner's Control Room

The admin's private dashboard.

| File | What it does |
|------|-------------|
| `views.py` | Dashboard stats, approve/suspend suppliers, approve/reject products, update order status, manage categories, view reports |
| `urls.py` | URL addresses: `/admin-panel/dashboard/`, `/admin-panel/suppliers/`, etc. |

---

## `delivery/` — Delivery Tracking

Tracks physical pickup and delivery.

| File | What it does |
|------|-------------|
| `models.py` | Defines Delivery table (picked_at, delivered_at timestamps) |

---

## `templates/` — All Page Designs (HTML)

This folder contains all the visual pages of the website.

```
templates/
│
├── base.html                   ← Master layout for customer-facing pages
│                                 (navbar, footer, messages — used by all customer pages)
├── base_dashboard.html         ← Master layout for dashboards
│                                 (sidebar, topbar — used by supplier and admin pages)
│
├── accounts/
│   ├── login.html              ← Login page
│   ├── register_customer.html  ← Customer registration form
│   ├── register_supplier.html  ← Supplier registration form
│   └── profile.html            ← User profile page
│
├── products/
│   ├── home.html               ← Homepage with hero banner and featured products
│   ├── product_list.html       ← Shop page with filters and product grid
│   └── product_detail.html     ← Single product page
│
├── cart/
│   └── cart.html               ← Shopping cart page
│
├── orders/
│   ├── checkout.html           ← Checkout form
│   ├── order_list.html         ← Customer's order history
│   └── order_detail.html       ← Single order details
│
├── suppliers/
│   ├── dashboard.html          ← Supplier home dashboard
│   ├── product_list.html       ← Supplier's product management
│   ├── product_form.html       ← Add/Edit product form
│   ├── product_confirm_delete.html  ← Delete confirmation
│   ├── orders.html             ← Orders for supplier's products
│   ├── earnings.html           ← Commission and earnings
│   └── pending.html            ← Shown when supplier is not yet approved
│
└── admin_panel/
    ├── dashboard.html          ← Admin home dashboard
    ├── supplier_list.html      ← Manage all suppliers
    ├── product_list.html       ← Approve/reject products
    ├── order_list.html         ← All orders
    ├── order_detail.html       ← Single order management
    ├── category_list.html      ← Manage categories
    └── reports.html            ← Sales and commission reports
```

---

## `static/` — Design Files

| Folder/File | What it does |
|-------------|-------------|
| `static/css/` | Place for custom CSS files (currently empty — Bootstrap CDN is used) |

---

## `media/` — Uploaded Photos

| Folder | What it stores |
|--------|---------------|
| `media/products/` | All product images uploaded by suppliers |

When a supplier uploads a product photo, it is saved here automatically.

---

## `migrations/` folders (inside each app)

Every app has a `migrations/` folder. These are **auto-generated files** that tell Django how to create and update the database tables.

You never need to edit these manually. They are created by running:
```
python manage.py makemigrations
python manage.py migrate
```

---

## `__pycache__/` folders

These are **automatically created by Python** to speed up the program. You never need to touch them. They can be safely deleted and Python will recreate them.
