# Document 3 — Website Pages and Features

---

## Section A — Main Website (What Customers See)

These are the pages a customer can visit.

---

### Page 1: Homepage  `/`
**What it shows:**
- A big green banner with "Fresh. Organic. Delivered."
- Category buttons (Organic, Dry Fruits, Nuts, Spices, Other)
- Featured products grid (top-rated products)
- Each product card shows: photo, name, price, supplier name
- "View" and "Add to Cart" buttons on each product

---

### Page 2: Shop / Product Listing  `/products/`
**What it shows:**
- All approved products in a grid
- Left sidebar with filters:
  - Filter by Category
  - Filter by Price Range (Min ₹ to Max ₹)
  - Sort by: Newest / Price Low-High / Price High-Low / Top Rated
- Advanced Search bar: dynamically searches product names, descriptions, categories, variant sizes, and supplier names.
- Shows how many products were found

---

### Page 3: Product Detail  `/products/<id>/`
**What it shows:**
- Large product photo
- Product name, supplier name, category
- Price in ₹
- Stock availability ("In Stock — 90 units left")
- Full description
- Verified Purchase review system (only customers with delivered orders can leave verified reviews)
- "Add to Cart" button
- Related products from the same category at the bottom

---

### Page 4: Shopping Cart  `/cart/`
**What it shows:**
- List of all items added to cart
- Each item: photo, name, price, quantity (can be changed), subtotal
- Remove button for each item
- Order Summary box: subtotal, delivery (Free), total
- "Proceed to Checkout" button

---

### Page 5: Checkout  `/orders/checkout/`
**What it shows:**
- Delivery address text box
- Phone number field
- Payment method selection (Cash on Delivery / UPI)
- Order summary on the right (items + total)
- "Place Order" button

---

### Page 6: My Orders  `/orders/my-orders/`
**What it shows:**
- List of all past orders
- Each order: Order number, date, total amount, status badge
- "View Details" button for each order

---

### Page 7: Order Detail  `/orders/my-orders/<id>/`
**What it shows:**
- All items in the order with quantities and prices
- Delivery address and phone
- Payment method and status
- Current order status (with colour badge)

---

### Page 8: Login  `/accounts/login/`
- Username and password fields
- Links to Register as Customer or Register as Supplier

### Page 9: Customer Registration  `/accounts/register/`
- Name, email, phone, username, password

### Page 10: Supplier Registration  `/accounts/register/supplier/`
- All customer fields + Company Name + Category selection

### Page 11: Profile  `/accounts/profile/`
- Shows logged-in user's details and role

---

## Section B — Supplier Portal (What Suppliers See)

Accessible only after admin approval. URL prefix: `/supplier/`

---

### Supplier Dashboard  `/supplier/dashboard/`
- Stats: Total Products, Total Earnings, Company Name, Commission Rate
- Recent orders table

### My Products  `/supplier/products/`
- Table/cards of all their products
- Status of each: Pending / Approved / Rejected
- Edit and Delete buttons

### Bulk Upload  `/supplier/products/bulk-upload/`
- Downloadable Excel template for products
- Upload Excel file to bulk-create products and variants

### Add Product  `/supplier/products/add/`
- Form: Name, Category, Description, Price, Stock, Photo upload

### Edit Product  `/supplier/products/<id>/edit/`
- Same form pre-filled with existing data

### Orders  `/supplier/orders/`
- All orders that contain their products
- Order number, product, quantity, amount, date, status

### Earnings  `/supplier/earnings/`
- Commission records
- Total commission earned

---

## Section C — Admin Panel (What the Owner Sees)

Accessible only to admin. URL prefix: `/admin-panel/`

---

### Admin Dashboard  `/admin-panel/dashboard/`
- Stats: Total Orders, Revenue, Active Suppliers, Pending Products
- Recent orders list with quick links

### Manage Suppliers  `/admin-panel/suppliers/`
- All suppliers with status
- Approve / Suspend buttons
- Set commission rate per supplier

### Manage Products  `/admin-panel/products/`
- All products from all suppliers
- Approve / Reject buttons

### Manage Orders  `/admin-panel/orders/`
- All customer orders
- Click to open and update status

### Order Detail  `/admin-panel/orders/<id>/`
- Full order breakdown
- Customer info (name, phone, address)
- Dropdown to update order status

### Categories  `/admin-panel/categories/`
- Add new product categories
- View existing categories and how many products are in each

### Reports  `/admin-panel/reports/`
- Commission earned per supplier
- Top-selling products

---

## Section D — Django Built-in Admin  `/django-admin/`

This is a separate technical admin panel that comes built into Django.
- Can directly edit any data in the database
- Useful for fixing data issues or bulk operations
- Login: same admin username and password
