# URL Reference

## Public
| URL | View | Notes |
|-----|------|-------|
| / | products:home | Landing or customer home |
| /robots.txt | TemplateView | SEO robots file |
| /join/<code>/ | products:set_distributor | Link session to distributor |

## Accounts
| URL | Name | Notes |
|-----|------|-------|
| /accounts/login/ | accounts:login | Mobile/email login |
| /accounts/logout/ | accounts:logout | |
| /accounts/register/ | accounts:register | Customer registration |
| /accounts/pick-role/ | accounts:pick_role | Multi-role picker |
| /accounts/switch-role/ | accounts:switch_role | POST to switch active role |
| /accounts/forgot-password/ | accounts:forgot_password | Creates reset request |
| /accounts/preferences/ | accounts:save_preferences | Save language/dark mode |
| /accounts/toggle-dark/ | accounts:toggle_dark | Quick dark mode toggle |

## Products (Customer)
| URL | Name |
|-----|------|
| /products/ | products:product_list |
| /products/<pk>/ | products:product_detail |
| /api/search/ | products:search_autocomplete |
| /wishlist/ | products:wishlist |
| /wishlist/toggle/<pk>/ | products:toggle_wishlist |
| /products/<pk>/review/ | products:add_review |

## Orders
| URL | Name |
|-----|------|
| /orders/checkout/ | orders:checkout |
| /orders/my-orders/ | orders:order_list |
| /orders/my-orders/<pk>/ | orders:order_detail |
| /orders/my-orders/<pk>/reorder/ | orders:reorder |
| /orders/apply-coupon/ | orders:apply_coupon |

## Supplier Portal (/supplier/)
| URL | Name |
|-----|------|
| dashboard/ | suppliers:dashboard |
| products/ | suppliers:product_list |
| products/add/ | suppliers:product_add |
| products/<pk>/edit/ | suppliers:product_edit |
| products/<pk>/delete/ | suppliers:product_delete |
| products/<pk>/toggle-pricing/ | suppliers:toggle_pricing_mode |
| stock/ | suppliers:stock_manage |
| orders/ | suppliers:orders |
| earnings/ | suppliers:earnings |
| bulk-images/ | suppliers:bulk_image_upload |
| payout-history/ | suppliers:payout_history |

## Distributor Portal (/distributor/)
| URL | Name |
|-----|------|
| dashboard/ | distributors:dashboard |
| products/ | distributors:product_catalogue |
| orders/ | distributors:order_list |
| customers/ | distributors:customer_list |
| claim-customer/ | distributors:claim_customer |
| my-stock/ | distributors:my_stock |
| earnings/ | distributors:earnings |
| earnings-summary/ | distributors:earnings_summary |
| delivery-slots/ | distributors:delivery_slots |
| reset-requests/ | distributors:reset_requests |
| settings/ | distributors:settings |

## Admin Panel (/admin-panel/)
| URL | Name |
|-----|------|
| dashboard/ | admin_panel:dashboard |
| users/ | admin_panel:user_list |
| users/<pk>/edit/ | admin_panel:user_edit |
| users/<pk>/reset-password/ | admin_panel:user_reset_password |
| reset-requests/ | admin_panel:reset_requests |
| suppliers/ | admin_panel:supplier_list |
| distributors/ | admin_panel:distributor_list |
| distributors/<pk>/prices/ | admin_panel:distributor_set_prices |
| products/ | admin_panel:product_list |
| products/bulk/ | admin_panel:bulk_product_action |
| orders/ | admin_panel:order_list |
| export/orders/ | admin_panel:export_orders |
| low-stock/ | admin_panel:low_stock |
| coupons/ | admin_panel:coupon_list |
| commission/ | admin_panel:commission_rules |
| stock/ | admin_panel:stock_adjust |
| categories/ | admin_panel:category_list |
| reports/ | admin_panel:reports |
| support/ | admin_panel:support_tickets |
| support/<pk>/respond/ | admin_panel:support_respond |

## Support
| URL | Name |
|-----|------|
| /support/submit/ | support:submit_ticket |
| /support/my-tickets/ | support:my_tickets |
| /support/my-tickets/<pk>/ | support:ticket_detail |
