# ADR 0022 · Canteen POS catalog

The `school-pos` tenant flag enables the shop catalog. Owner and Admin can list and create shops and products. A vendor can read only shops linked to their active membership. A barcode is kept as text to preserve leading zeros and is unique within a shop.

Set up shop and product records through the `/api/v1/school/pos/shops/` API. Shop creation accepts a code, name and optional vendor membership ID. Product creation accepts a name, barcode, category, integer paisa price and initial stock. The catalog shows the first 100 products in name order and an exact barcode lookup searches the whole shop. The catalog does not handle stock movement or checkout.

Refresh system grants for an existing tenant with `python backend/manage.py seed_roles <tenant-slug>`.
