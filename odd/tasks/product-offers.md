# Product Offers
**Objective:** Mark offer-priced products and make offer pricing easier to compare over time.
**Route:** `/product-explorer`

## Specs

### S1 — Product discount marking
```text
need to find a way to mark when a product is in some type of discount.
```

### S2 — Offer filter
```text
1. when a product has an offer, add a flag or something so we can "show offers only"
```

### S3 — Moving-average offer status
```text
2. when a product current price is below the 7 or 14 days moving average, mark it as "offer"
```

### S4 — Moving-average graphs
```text
3. If possible, plot those Moving-avgs in the graphs.
```

### S5 — Separate offer and per-unit graphs
```text
4. UI, show the "offer prices" (unit, total offer price as per min buy qty, unit-price-in offer) in one graph ; but in a SEPARATE graph the actual "by unit", ie "100g" price in a separate graph. If we don't split the graphs the comparison becomes harder to see.
```

### S6 — Daily observation selection
```text
5. Take into account only ONE observation per day, the most recent one.
```

### S7 — UI copy removal
```text
UI wise, remove:
* "LISTING OBSERVATION
Not a price paid"
* "Wishlist add, edit, and remove actions never change monitor source membership."
```

## Tasks

- T1 [S1, S2] — Add product offer status and a “show offers only” filter. Route: `/product-explorer` product list/filter. Commit: `ea22a5a`.
- T2 [S3, S6] — Implement offer classification from the requested 7- or 14-day moving average, using the most recent observation per day. Route: `/product-explorer` price-history/offer calculation. Commit: `ea22a5a`, `43db6ab`.
- T3 [S4, S5, S6] — Plot moving averages where supported, show offer prices in one graph, and keep the actual by-unit (`100g`) price in a separate graph; use the most recent observation per day. Route: `/product-explorer` graphs. Commit: `ea22a5a`.
- T4 [S7] — Remove the two specified UI text items. Route: `/product-explorer` UI copy. Commit: `ea22a5a`.
- T5 [S2, S3, S4, S5, S6, S7] — Add focused checks for offer filtering/classification, daily observation selection, graph separation, and specified UI copy removal. Route: `/product-explorer` behavior and UI tests. Commit: `ea22a5a`, `43db6ab`.

## Log

L1:
```text
need to find a way to mark when a product is in some type of discount.

for this:

1. when a product has an offer, add a flag or something so we can "show offers only"
2. when a product current price is below the 7 or 14 days moving average, mark it as "offer"
3. If possible, plot those Moving-avgs in the graphs.
4. UI, show the "offer prices" (unit, total offer price as per min buy qty, unit-price-in offer) in one graph ; but in a SEPARATE graph the actual "by unit", ie "100g" price in a separate graph. If we don't split the graphs the comparison becomes harder to see.
5. Take into account only ONE observation per day, the most recent one.
UI wise, remove:
* "LISTING OBSERVATION
Not a price paid"
* "Wishlist add, edit, and remove actions never change monitor source membership."
```
