# Document 6 — Technology Stack and Key Concepts

---

## What Technologies Are Used?

| Technology | What it is | Why we use it |
|------------|-----------|---------------|
| **Python** | A programming language | Easy to read, very popular for web development |
| **Django** | A web framework built on Python | Handles routing, database, forms, login — saves months of work |
| **SQLite** | A simple database | Free, no setup needed, stored as one file |
| **Bootstrap 5** | A CSS design library | Makes the website look good and work on all screen sizes |
| **Bootstrap Icons** | An icon library | Adds icons like cart, person, search, etc. |
| **HTML** | The structure of web pages | Every page is built with HTML |
| **Pillow** | A Python image library | Handles product photo uploads and processing |

---

## What is Django? (Simple Explanation)

Django is like a **ready-made kitchen** for building websites.

Instead of building everything from scratch (oven, fridge, sink), Django gives you all the tools already set up. You just need to cook your specific dish (your website).

Django handles:
- User login and registration (built-in)
- Database connections (built-in)
- URL routing (which page to show for which address)
- Forms and validation
- Admin panel (built-in)
- Security (CSRF protection, password hashing)

---

## Key Django Concepts Used in This Project

---

### 1. Apps
Django splits a project into small pieces called **apps**. Each app handles one specific part of the website.

LaKrish Mart has 8 apps:
```
accounts    → Login and users
suppliers   → Supplier portal
products    → Product listings
cart        → Shopping cart
orders      → Order management
payments    → Payments and commissions
admin_panel → Owner's dashboard
delivery    → Delivery tracking
```

Think of each app like a department in a company. HR, Sales, Finance — each does its own job but they all work together.

---

### 2. Models (Database Tables)
A **Model** is a Python class that represents a database table.

Example — the Product model:
```python
class Product(models.Model):
    name = models.CharField(max_length=200)   # text field
    price = models.DecimalField(...)           # number with decimals
    stock = models.PositiveIntegerField()      # whole number
    image = models.ImageField(...)             # file upload
```

Django automatically creates the database table from this code.

---

### 3. Views (The Logic)
A **View** is a Python function that:
1. Receives a web request (someone visits a URL)
2. Does some work (fetch data from database, process a form)
3. Returns a response (shows an HTML page)

Example — the product list view:
```
User visits /products/
→ View fetches all approved products from database
→ Applies any filters (category, price, search)
→ Sends the products to the HTML template
→ HTML template displays them as a grid
```

---

### 4. Templates (The HTML Pages)
Templates are HTML files with special Django tags that insert data.

Example:
```html
{% for product in products %}
  <h6>{{ product.name }}</h6>
  <p>₹{{ product.price }}</p>
{% endfor %}
```

This loops through all products and displays each one's name and price.

---

### 5. URLs (The Address Book)
Every page has a URL address. Django's URL system maps addresses to views.

Example from `lakrish_mart/urls.py`:
```
/                    → products app (homepage)
/accounts/login/     → accounts app (login page)
/supplier/dashboard/ → suppliers app (supplier dashboard)
/admin-panel/        → admin_panel app (admin dashboard)
/cart/               → cart app (shopping cart)
```

---

### 6. Custom User Model
Django comes with a basic User (username + password). We extended it to add:
- `role` field: admin / supplier / customer
- `phone` field

This is set in `settings.py`:
```python
AUTH_USER_MODEL = 'accounts.User'
```

---

### 7. Context Processors
A context processor runs on **every single page load** and adds data to every template automatically.

We use one for the cart count:
```python
# cart/context_processors.py
def cart_count(request):
    count = Cart.objects.filter(customer=request.user).count()
    return {'cart_count': count}
```

This is why the cart badge number (🛒 3) appears in the navbar on every page without each view having to calculate it separately.

---

### 8. Decorators (Access Control)
Decorators are used to protect pages. For example, the supplier dashboard has:

```python
def supplier_required(view_func):
    # checks if user is logged in AND is a supplier AND is approved
```

If someone tries to visit `/supplier/dashboard/` without being a supplier, they get redirected to the login page.

---

### 9. Migrations
When you change a model (add a column, create a new table), you run:
```
python manage.py makemigrations   ← creates the change instructions
python manage.py migrate          ← applies the changes to the database
```

Think of migrations like version control for your database structure.

---

### 10. Django REST Framework (APIs)
We use `djangorestframework` to build mobile-friendly APIs for the Delivery routing app. This allows delivery drivers to:
- Authenticate via secure Tokens instead of web sessions.
- Fetch their specific delivery orders securely as JSON data.
- Patch order statuses on the road directly from their mobile app to the main server.

---

## How Bootstrap Makes It Mobile-Friendly

Bootstrap uses a **12-column grid system**. You tell each element how many columns to take at different screen sizes:

```html
<div class="col-6 col-sm-4 col-md-3">
```

This means:
- On a phone (xs): takes 6 columns (2 products per row)
- On a small tablet (sm): takes 4 columns (3 products per row)
- On a desktop (md): takes 3 columns (4 products per row)

Bootstrap automatically adjusts the layout based on screen size. This is called **Responsive Design**.

---

## Security Features Built In

| Feature | What it protects against |
|---------|--------------------------|
| CSRF tokens | Fake form submissions from other websites |
| Password hashing | Passwords are never stored as plain text |
| Login required decorators | Unauthorized access to protected pages |
| Role checks | Customers can't access supplier portal, suppliers can't access admin panel |
| Django's ORM | SQL injection attacks (database attacks) |
