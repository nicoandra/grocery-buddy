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

Use the full available chart width without non-uniformly stretching the plot: preserve plot proportions and keep markers circular at desktop and mobile sizes. Make the MAs lines slightly transparent. The line/marker visibility toggles below the graph must actually toggle the corresponding graph lines and markers. Preserve accessible legend/button state, but remove visible “Shown”/“Hidden” status text. Do not add explanatory UI copy and preserve the existing no-extra-copy constraints.
```

### S5 — Separate offer and per-unit graphs
```text
4. UI, show the "offer prices" (unit, total offer price as per min buy qty, unit-price-in offer) in one graph ; but in a SEPARATE graph the actual "by unit", ie "100g" price in a separate graph. If we don't split the graphs the comparison becomes harder to see.

If possible to show a popup with the amount in the dots.
```

### S6 — Daily observation selection
```text
5. Take into account only ONE observation per day, the most recent one.

Render one dot per day max.
```

### S7 — UI copy removal
```text
UI wise, remove:
* "LISTING OBSERVATION
Not a price paid"
* "Wishlist add, edit, and remove actions never change monitor source membership."

Remove:
"Selected product · latest observation"
"Listing observations, not checkout totals"
"
Local snapshot
Read-only data
Refresh is separate"
"Read-only monitor snapshot"
```

## Tasks

- T1 [S1, S2] — Add product offer status and a “show offers only” filter. Route: `/product-explorer` product list/filter. Commit: `ea22a5a`.
- T2 [S3, S6] — Implement offer classification from the requested 7- or 14-day moving average, using the most recent observation per day. Route: `/product-explorer` price-history/offer calculation. Commit: `ea22a5a`, `43db6ab`.
- T3 [S4, S5, S6] — Keep the product list and widen the detail chart (using adjacent whitespace where needed); plot moving averages with slightly transparent lines, show the amount in each dot's popup, let the references below the graph toggle their lines, and render at most one dot per visible series per day. Use clear, distinct chart-series labels for listing totals, offer totals, calculated per-item offers, normalized unit-basis values, and the 7-day and 14-day moving averages. Route: `/product-explorer` graphs. Prior evidence: `ea22a5a`, `296c1418f965e47d5fc9785277adc002b13ff261`. Prior follow-up evidence: verified against code commit `6d612aa` — desktop/mobile screenshots verified full-width plots; live browser verified all six series hide/restore both SVG paths and markers; visible Shown/Hidden text is absent; native review approved. New follow-up: verified against code commit `fbff3dc` — desktop/mobile screenshots and browser resize checks show both plots use available width with matching SVG/viewBox aspect and marker ratios ≈1.00; native review closed approved.
- T4 [S7] — Remove all UI copy specified in S7, including the two original strings and all four strings from the new request (including the multiline snapshot block). Route: `/product-explorer` UI copy. Commit: `ea22a5a`, `296c1418f965e47d5fc9785277adc002b13ff261`.
- T5 [S2, S3, S4, S5, S6, S7] — Add focused checks for offer filtering/classification, one daily marker per visible series, graph width/use of adjacent whitespace, moving-average opacity, dot amount popups, reference-line toggles, graph separation, and removal of all copy specified in S7; verify clear, distinct chart-series labels for listing totals, offer totals, calculated per-item offers, normalized unit-basis values, and the 7-day and 14-day moving averages. Route: `/product-explorer` behavior and UI tests. Prior evidence: `ea22a5a`, `43db6ab`, `296c1418f965e47d5fc9785277adc002b13ff261`. Prior follow-up evidence: verified against code commit `6d612aa` — `cd web && npm test` passed 39/39; build and diff checks passed; parent browser verification plus independent verifier passed affected S4–S7 and T3/T5; regression now asserts PATH and CIRCLE toggle in both directions. New follow-up: verified against code commit `fbff3dc` — 39/39 tests; build/diff checks passed; independent verifier passed affected S4–S7/T3/T5.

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

L2:
```text
i'll need you to revisit the grocery tool. we want the graph to take all the width, or to somehow use the white space besides the graph. the MAs lines to be slightly transparent. If possible to show a popup with the amount in the dots. Render one dot per day max. Clicking the references below the graph to disable the lines so we can see less info if we feel like.

Remove:
"Selected product · latest observation"
"Listing observations, not checkout totals"
"
Local snapshot
Read-only data
Refresh is separate"
"Read-only monitor snapshot"
```

L3:
```text
Keep list; widen detail chart
One per visible series per day
Targeted graph + copy pass
F2 chart-series label clarity included; F5/F6 out of scope
```

L4:
```text
The line toggles below the graph don't toggle the lines in the graph.
The graph still does not use the full available width.
Remove the "hidden / shown" text, we don't need it.
```

L5:
```text
the plots are just stretched, they don't look good; they lost ratio. ie the circles are not circles anymore
```

L6:
```text
Verified against code commit `fbff3dc`:
39/39 tests; build/diff checks passed.
Desktop/mobile screenshots and browser resize checks show both plots use available width with matching SVG/viewBox aspect and marker ratios ≈1.00.
Independent verifier passed affected S4–S7/T3/T5.
Native review closed approved.

Advisory R3-001
Location: `web/src/main.ts:619-625`
Severity: WARNING
Disposition: informational
Claim: The chart computes its viewBox from the SVG's rendered dimensions after making the chart visible. If the first render occurs while its container has zero width or height, it falls back to a fixed-width viewBox; a later ResizeObserver callback can still encounter zero dimensions and keep the fallback. This leaves sizing dependent on whether a nonzero layout measurement is available at render time.
Note: non-blocking/separate follow-up.
```
