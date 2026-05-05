# Document 4 — Database Explained (For Non-Technical Readers)

---

## What is a Database?

Think of a database like a collection of **Excel sheets** stored inside the computer.
Each sheet is called a **Table**. Each row in the sheet is one record (one user, one product, one order, etc.)

LaKrish Mart uses **SQLite** — a simple, free database stored as a single file called `db.sqlite3` in the project folder.

---

## All Tables in the Database

---

### Table 1: Users  (app: `accounts`)
Stores everyone who has an account — admins, suppliers, and customers.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number for each user | 1, 2, 3 |
| username | Login name | priya_k |
| email | Email address | priya@gmail.com |
| password | Encrypted password | (hidden) |
| first_name | First name | Priya |
| last_name | Last name | Kumar |
| phone | Phone number | 9876543210 |
| role | Type of user | customer / supplier / admin |
| is_active | Is account active? | True / False |
| date_joined | When they registered | 2026-01-15 |

---

### Table 2: Suppliers  (app: `suppliers`)
Extra details for users who are suppliers.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| user_id | Links to Users table | 5 (Ravi's user ID) |
| company_name | Business name | Ravi's Dry Fruits |
| category | Type of products they sell | dry_fruits |
| status | Approval status | pending / approved / suspended |
| commission_rate | % the owner takes | 10.00 |
| created_at | When they registered | 2026-01-10 |

**Relationship:** One User → One Supplier profile

---

### Table 3: Categories  (app: `products`)
The product categories shown on the website.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| name | Category name | Dry Fruits |
| slug | URL-friendly name | dry-fruits |
| image | Category image file | (optional) |

---

### Table 4: Products  (app: `products`)
Every product listed on the website.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| supplier_id | Which supplier owns this | 3 |
| category_id | Which category it belongs to | 2 |
| name | Product name | California Almonds 500g |
| description | Full description | Premium California almonds... |
| price | Selling price in ₹ | 649.00 |
| stock | How many units available | 90 |
| image | Product photo file | almonds.jpg |
| status | Approval status | pending / approved / rejected |
| rating | Average rating (0-5) | 4.2 |
| created_at | When it was added | 2026-01-20 |

**Relationship:** One Supplier → Many Products, One Category → Many Products

---

### Table 5: Cart  (app: `cart`)
Items a customer has added to their cart but not yet ordered.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| customer_id | Which customer | 7 |
| product_id | Which product | 4 |
| quantity | How many | 2 |

**Note:** When an order is placed, all cart items are deleted and moved to Order Items.

---

### Table 6: Orders  (app: `orders`)
A confirmed purchase made by a customer.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Order number | 101 |
| customer_id | Who placed the order | 7 |
| total_amount | Total ₹ amount | 1298.00 |
| status | Current stage | pending / confirmed / delivered |
| address | Delivery address | 12 MG Road, Chennai 600001 |
| phone | Contact number | 9876543210 |
| notes | Special instructions | Leave at door |
| created_at | When order was placed | 2026-03-15 10:30 |
| updated_at | Last status update | 2026-03-16 14:00 |

---

### Table 7: Order Items  (app: `orders`)
The individual products inside each order.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| order_id | Which order | 101 |
| product_id | Which product | 4 |
| quantity | How many ordered | 2 |
| price | Price at time of order | 649.00 |

**Why store price separately?** Because the product price might change later. This locks in the price at the time of purchase.

**Relationship:** One Order → Many Order Items

---

### Table 8: Payments  (app: `payments`)
Payment record for each order.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| order_id | Which order | 101 |
| amount | Amount paid | 1298.00 |
| payment_method | How they paid | cod / upi / card |
| status | Payment status | pending / paid / failed / refunded |
| created_at | When payment was recorded | 2026-03-15 |

**One Order → One Payment record**

---

### Table 9: Commissions  (app: `payments`)
Tracks how much commission the owner earns from each sale.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| supplier_id | Which supplier | 3 |
| order_item_id | Which order item | 5 |
| commission_rate | % rate applied | 10.00 |
| amount | ₹ amount earned | 64.90 |

---

### Table 10: Delivery  (app: `delivery`)
Tracks physical delivery of each order.

| Column | What it stores | Example |
|--------|---------------|---------|
| id | Unique number | 1 |
| order_id | Which order | 101 |
| picked_at | When admin picked from supplier | 2026-03-16 09:00 |
| delivered_at | When delivered to customer | 2026-03-16 14:30 |
| notes | Any delivery notes | Called customer before arriving |

---

## How Tables Connect to Each Other

```
Users ──────────── Suppliers ──────── Products
  │                                      │
  │ (customer)                           │
  │                                      │
  └──── Orders ──── Order Items ─────────┘
           │              │
           │              └──── Commissions ──── Suppliers
           │
        Payments

Cart ──── Users (customer)
Cart ──── Products
```

---

## The Database File

The entire database is stored in one file:
```
db.sqlite3   (in the main project folder)
```

This file contains ALL data — users, products, orders, everything.

**Important:** Back up this file regularly. If it is deleted, all data is lost.
