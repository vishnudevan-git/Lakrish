# Features Added (Post-Initial Build)

## Authentication & Users
- Login accepts **mobile number or email** (no username needed)
- **Multi-role users** — one account can be supplier + distributor + customer
- After login with multiple roles → role picker page shown
- **Switch Role** dropdown in navbar and dashboard topbar
- **Forgot Password** — user submits mobile/email → creates reset request
- Admin and distributor see 🔔 bell badge for pending reset requests
- Admin/distributor reset passwords from `/admin-panel/reset-requests/`
- Distributor can claim unlinked customers by mobile/email at `/distributor/claim-customer/`
- **Case-insensitive login** (Admin = admin = ADMIN)

## Language & UI
- **6 languages**: English, Tamil, Telugu, Kannada, Hindi, French
- Language preference saved to user profile (persists across devices)
- **Dark mode** toggle (🌙/☀️) saved to user profile
- Language switcher in navbar and dashboard topbar
- `.po` / `.mo` files in `locale/` folder, compiled with Babel

## Product Management (Supplier)
- New product form: enter **Total Stock + Unit** (kg/g/litre/ml/qty) + **Price per kg/litre**
- **Pack size buttons** auto-generate variants with stock and price
- **Manual price toggle** — set individual prices per pack size
- **Pricing mode** stored on Product model (`auto` / `manual`)
- Toggle auto/manual from product list page (click badge, confirm dialog)
- No MRP field — selling price only
- Variant deduplication on edit (no accumulation)
- `master_stock_grams`, `master_price_per_unit`, `master_unit`, `pricing_mode` fields on Product
- `unit_grams` field on ProductVariant for auto stock calculation
- `sync_variant_stocks()` method recalculates all variants from master

## Distributor Features
- **My Stock** page — manage distributor's own inventory
- Stock auto-updates when admin marks order `at_distributor`
- **Distributor Stock** fulfillment — if distributor has all items, order skips supplier pickup
- `DistributorStock` model, `RestockRequest` model
- **Delivery Slots** — distributor sets custom delivery time slots
- **Earnings Summary** page
- **Product Catalogue** — filter by supplier, category, listed/unlisted
- Same product from multiple suppliers shown **side by side** for comparison
- Only one supplier per product name can be listed at a time
- **Claim Customer** — distributor links unassigned customers by mobile/email

## Admin Panel
- **Sort** on all list pages (users, orders, products, suppliers, distributors)
- **Category filter** on product list, supplier product list, distributor catalogue
- **Status filter** (approved/pending/rejected) on product list
- **Supplier filter** on product list
- **Column toggle** — show/hide columns, saved in localStorage
- **Per-column search** — click 🔍 icon in header, search inputs appear per column
- **Export orders** to Excel or CSV
- **Low stock alerts** page with configurable threshold
- **Bulk approve/reject** products
- **Coupon management** — create, toggle, delete coupons
- **No Distributor** tab in user list — shows unlinked customers
- Admin can assign distributor to customer from user edit page
- **Site Settings** model for branding (name, logo, tagline)

## Branding
- `SiteSettings` model in `admin_panel` — site-wide name, logo, tagline
- Distributors have their own `logo` and `tagline` fields
- Customers see their distributor's branding; others see site default
- `admin_panel.context_processors.site_branding` injects `brand_name`, `brand_logo`, `brand_tagline`

## Customer Features
- Customer without distributor sees friendly "get invite code" page
- Can enter distributor invite code directly on that page
- **Wishlist** — toggle heart, `/wishlist/` page
- **Reorder** — re-add past order items to cart
- **Product ratings & reviews** — 1-5 stars + comment, verified purchase detection
- **Coupon codes** — apply at checkout via AJAX

## Technical
- `.env` file for secrets (`SECRET_KEY`, `DEBUG`, `ALLOWED_HOSTS`)
- **django-axes** — rate limits login (5 attempts, 15-min lockout)
- **Pagination** — product list (12/page), order list (20/page)
- `robots.txt` at `/robots.txt`
- SEO meta tags partial (`templates/partials/seo.html`)
- **Image compression** via Pillow on upload
- `requirements.txt` includes: Django, Pillow, python-dotenv, django-axes, openpyxl, Babel

## Support Ticket System
- `support` app with `Ticket` model
- Suppliers and distributors submit tickets (Bug/Suggestion/Other)
- Optional screenshot/image upload
- Admin sees all tickets, filters by status/type/role
- Admin responds and sets priority/status
- Pending ticket count badge in admin sidebar
- URLs: `/support/submit/`, `/support/my-tickets/`, `/admin-panel/support/`

## Security & Reliability Fixes (April 2026)

### Critical
- **Atomic checkout** — entire order creation (Order, OrderItems, stock deduction, commission, payment) wrapped in `transaction.atomic()`. Partial failures now roll back cleanly.
- **Race condition prevention** — all stock deduction paths use `select_for_update()` row locking: `ProductVariant.stock`, `DistributorStock` + batches (FIFO), `DistributorLooseStock.quantity_grams`, and `Product.master_stock_grams`.
- **Stock validation at order time** — checkout now re-checks variant stock inside the locked transaction. Insufficient stock raises `ValueError` which rolls back the order and shows a user-friendly error.
- **Deprecated `.extra()` removed** — `admin_panel/views.py` reports now use `TruncDate()` ORM function instead of raw SQL `DATE()`. Compatible with PostgreSQL, MySQL, and SQLite.
- **Secrets rotated** — `.env` removed from version control, `.gitignore` added, `.env.example` provided for onboarding.

### High
- **POST-only enforcement** — `add_to_cart`, `update_cart`, `remove_from_cart`, `set_qty_api`, `switch_role`, `delete_address` now require `@require_POST`. Prevents CSRF via GET links.
- **Active role check fixed** — `_is_logged_customer()` in cart views now checks `session['active_role']` instead of only `user.role`. Multi-role users (e.g. distributor+customer) now handled correctly.
- **Address validation** — `manage_addresses` now validates required fields (name, phone, door number, street, locality, city, pincode) before saving.
- **Login blocks deleted users** — `CaseInsensitiveBackend` now checks `is_active` and `is_deleted` before authenticating. Soft-deleted users can no longer log in.
- **Impersonation hardened** — `impersonate_return` now verifies the stored `impersonator_id` belongs to an actual admin/superuser before granting access.
- **Commission calculation hardened** — explicit `if rate / elif fixed / else 0` logic replaces ambiguous ternary. `rule_type` defaults to `'none'` if no rule matched.
- **Guest cart stock cap** — `guest_add` and `guest_update` now cap quantity to `variant.stock`.

### Medium
- **Product list memory optimization** — DB-level sorting applied before materialization; queryset capped at 500 products to prevent full-catalog memory load.
- **Checkout subtotal display fixed** — pre-computed `_display_subtotal` per cart item so the template shows distributor-adjusted prices correctly.
- **JS injection prevention** — checkout template `rate_num` now uses `escapejs` filter + `parseInt()`.
- **`@login_required` added** — `profile`, `save_preferences`, `toggle_dark_mode`, `manage_addresses`, `delete_address` now require authentication.

### Cloud & Portability
- **`DATABASE_URL` support** — settings.py auto-detects `DATABASE_URL` env var for PostgreSQL (via `dj-database-url`).
- **Production security headers** — when `DEBUG=False`: HSTS, SSL redirect, secure cookies, XSS filter, content-type nosniff, X-Frame-Options DENY.
- **WhiteNoise** — static file serving in production without a separate web server.
- **`requirements.txt` updated** — added `djangorestframework`, `whitenoise`, `gunicorn`, `dj-database-url`, `psycopg2-binary`.
- **`Procfile`** — Heroku/cloud-ready with gunicorn + auto-migrate + collectstatic.
- **`runtime.txt`** — pins Python 3.11.
- **`.gitignore`** — excludes `.env`, `__pycache__`, `venv/`, `db.sqlite3`, `media/`, `staticfiles/`.
- **`.env.example`** — documents all required environment variables.
- **`SETUP.md`** — step-by-step guide for local dev, Heroku, AWS EB, and Docker.


## Guest Browsing & Theme Customization (April 2026)

### Distributor Personalized Theme
- New `theme_color` field on `Distributor` model (hex color, default `#2e7d32`)
- Distributor settings page has a color picker + 7 preset color swatches (green, blue, red, purple, orange, teal, dark)
- Theme color is injected as CSS `--theme-color` variable into `base.html` and `--green` in `base_dashboard.html`
- Navbar, buttons, badges, footer, and accent colors all use the distributor's chosen color
- Guests arriving via invite link also see the distributor's theme
- Context processor `site_branding` now resolves distributor from session for guests too

### Guest Product Browsing via Invite Link
- `/join/<invite_code>/` sets `distributor_id` in session for guests (no login required)
- After visiting invite link, guests can browse `/products/`, view product details, and add to cart
- Home page shows distributor's products for guests with session distributor
- Guests without a distributor invite link are blocked from `/products/` and redirected to landing page
- Direct URL `/products/` never shows base/admin products — always requires a distributor context

### URL Access Control
- `/products/` requires either: (a) logged-in user with distributor, or (b) guest with session distributor from invite link
- Bare URL `/products/` without login or invite code redirects to login
- All product views (`product_list`, `product_detail`, `home`) enforce distributor requirement
- Cart operations work for guests (session-based) — checkout still requires login
