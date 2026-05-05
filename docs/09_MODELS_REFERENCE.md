# Models Quick Reference

## accounts.User (custom AbstractUser)
| Field | Type | Notes |
|-------|------|-------|
| role | CharField | admin/supplier/distributor/customer |
| roles | CharField | comma-separated e.g. "supplier,customer" |
| phone | CharField | used for login |
| distributor | FK→Distributor | customer's linked distributor |
| preferred_language | CharField | en/ta/te/kn/hi/fr |
| dark_mode | BooleanField | UI preference |
| is_deleted | BooleanField | soft delete |

## accounts.PasswordResetRequest
| Field | Notes |
|-------|-------|
| user | FK→User |
| status | pending/resolved |
| resolved_by | FK→User (admin/distributor) |

## products.Product
| Field | Notes |
|-------|-------|
| master_stock_grams | Total stock in base units (g/ml/qty) |
| master_price_per_unit | Price per gram/ml/unit |
| master_unit | g / ml / qty |
| pricing_mode | auto / manual |
| sku | Auto-generated: SUPPLIER_CODE + CATEGORY_CODE + SEQ |

## products.ProductVariant
| Field | Notes |
|-------|-------|
| unit_grams | Size in base units (e.g. 500 for 500g). 0 = manual |
| mrp | Nullable — not required with new form |
| selling_price | Required |

## distributors.Distributor
| Field | Notes |
|-------|-------|
| logo | ImageField (optional) |
| tagline | CharField (optional) |
| invite_code | 8-char unique code for customer registration |

## distributors.DistributorStock
Tracks units a distributor holds for immediate delivery.
| Field | Notes |
|-------|-------|
| distributor | FK→Distributor |
| variant | FK→ProductVariant |
| quantity | PositiveIntegerField |

## distributors.RestockRequest
| Field | Notes |
|-------|-------|
| distributor | FK→Distributor |
| variant | FK→ProductVariant |
| quantity_requested | PositiveIntegerField |
| status | pending/approved/delivered/rejected |

## distributors.DeliverySlot
| Field | Notes |
|-------|-------|
| distributor | FK→Distributor |
| day_of_week | 0=Mon … 6=Sun |
| start_time / end_time | TimeField |

## orders.Order
| Field | Notes |
|-------|-------|
| fulfillment_source | supplier / distributor_stock |
| status | pending→confirmed→admin_picked→at_distributor→out_for_delivery→delivered/cancelled |

## orders.Coupon
| Field | Notes |
|-------|-------|
| code | Unique uppercase string |
| discount_type | percent / fixed |
| discount_value | Decimal |
| min_order_amount | Decimal |
| max_uses | 0 = unlimited |
| valid_from / valid_until | Date |

## admin_panel.SiteSettings (singleton pk=1)
| Field | Notes |
|-------|-------|
| site_name | Default "LaKrish Mart" |
| logo | ImageField |
| tagline | CharField |

## support.Ticket
| Field | Notes |
|-------|-------|
| submitted_by | FK→User |
| role | supplier / distributor |
| ticket_type | bug / suggestion / other |
| status | open / in_progress / resolved / closed |
| priority | low / medium / high |
| image | Optional screenshot |
| admin_response | TextField |
