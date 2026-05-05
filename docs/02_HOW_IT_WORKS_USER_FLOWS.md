# Document 2 — How It Works (Step-by-Step User Flows)

---

## Flow 1 — Customer Journey (Buying a Product)

This is what happens when a customer visits and buys something.

```
Step 1:  Customer visits the website homepage
         → Sees featured products and categories

Step 2:  Customer browses or searches for a product
         → Can filter by category, price, rating

Step 3:  Customer clicks on a product
         → Sees product photo, description, price, stock

Step 4:  Customer clicks "Add to Cart"
         → If not logged in, they are asked to login/register first

Step 5:  Customer goes to Cart
         → Can change quantities or remove items
         → Sees total price

Step 6:  Customer clicks "Proceed to Checkout"
         → Enters delivery address and phone number
         → Chooses payment method (Cash on Delivery or UPI)

Step 7:  Customer clicks "Place Order"
         → Order is created in the system
         → Customer sees Order Confirmation

Step 8:  Customer can track order status in "My Orders"
         → Pending → Confirmed → Picked from Supplier → Out for Delivery → Delivered
```

---

## Flow 2 — Supplier Journey (Selling Products)

This is what a supplier does to list and sell their products.

```
Step 1:  Supplier visits the website
         → Clicks "Register as Supplier"
         → Fills in: name, company name, category, email, password

Step 2:  Supplier waits for Admin Approval
         → Account shows "Pending" status
         → Cannot log in to portal until approved

Step 3:  Admin approves the supplier
         → Supplier gets access to their portal

Step 4:  Supplier logs in to their Supplier Portal
         → Sees their dashboard with products and orders

Step 5:  Supplier adds a product
         → Fills in: product name, category, description, price, stock quantity
         → Uploads a product photo

Step 6:  Product goes to Admin for approval
         → Shows as "Pending" until admin approves

Step 7:  Admin approves the product
         → Product appears on the main LaKrish Mart website

Step 8:  When a customer orders the product:
         → Supplier sees it in their "Orders" section
         → Admin picks up the product from the supplier

Step 9:  Supplier sees their earnings in the "Earnings" section
         → Shows commission deducted and amount received
```

---

## Flow 3 — Admin Journey (Managing Everything)

This is what the owner/admin does daily.

```
Step 1:  Admin logs in to Admin Panel
         → Sees dashboard: total orders, revenue, pending items

Step 2:  Check pending supplier registrations
         → Review and Approve or Reject new suppliers

Step 3:  Check pending products
         → Review products uploaded by suppliers
         → Approve (goes live on website) or Reject

Step 4:  Monitor incoming customer orders
         → See all orders with customer details

Step 5:  Fulfill an order
         → Go to the supplier's location
         → Pick up the product
         → Update order status to "Picked from Supplier"

Step 6:  Deliver to customer
         → Update order status to "Out for Delivery"
         → After delivery, update to "Delivered"
         → Payment status automatically updates to "Paid"

Step 7:  Manage commissions
         → Set different commission rates per supplier
         → View commission reports

Step 8:  View Reports
         → See which suppliers earn the most
         → See which products sell the most
```

---

## Order Status Flow (Visual)

```
[Pending] 
    ↓  Admin confirms
[Confirmed]
    ↓  Admin picks from supplier
[Picked from Supplier]
    ↓  Admin is on the way
[Out for Delivery]
    ↓  Delivered to customer
[Delivered] ✓
```

If something goes wrong at any step:
```
[Cancelled] ✗
```

---

## Login Portals — Who Goes Where?

| User | Login URL | Goes To |
|------|-----------|---------|
| Customer | /accounts/login/ | Main website homepage |
| Supplier | /accounts/login/ | Supplier Dashboard |
| Admin | /accounts/login/ | Admin Panel Dashboard |

All three use the same login page. The system automatically redirects each person to the right place based on their role.
