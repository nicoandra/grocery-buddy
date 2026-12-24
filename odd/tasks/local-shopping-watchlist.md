# Local Shopping Watchlist
**Objective:** Local tracking counterpart for the shopping watchlist feature.
**Full spec:** [`todo/local-shopping-watchlist.md`](../../todo/local-shopping-watchlist.md)

## Specs

### S1 — Original request
```text
works good so far.

what would be a good next step in this project? i think it can be me to add products i want to buy, so the system warns me when i should go get them.

then, when the script runs, we'll look at what i bought, and we'll remove the items from the cart; so remaining items stay there for the next iteration until i remove them.
```

### S2 — Clarification
```text
I want to use all those method in paralel. So once one rule matches, boom. So I'd like to do "add now", "add when convenient"; and when convenient will ask me which rule to pick; showing by default the latest rule use for that product
```

### S3 — Selected decisions
- `Local desired-items list`
- `Review exact matches first`
- `Multiple rules per item`
- `Ready immediately`

## Tasks

- T1 [S1, S3] — Maintain a local desired-items list and review exact matches first. Route: TBD; Commit: TBD.
- T2 [S2, S3] — Evaluate multiple rules per item in parallel; support “add now” and “add when convenient,” asking which rule to use for the latter and showing that product’s latest-used rule by default. Route: TBD; Commit: TBD.
- T3 [S1, S3] — Present exact `(store, product_code)` purchase candidates for user review; only after user confirmation, mark the matching local desired item complete and remove it from the active list; keep unrelated items active; never mutate a retailer cart. Route: TBD; Commit: TBD.

## Log

L1:
```text
works good so far.

what would be a good next step in this project? i think it can be me to add products i want to buy, so the system warns me when i should go get them.

then, when the script runs, we'll look at what i bought, and we'll remove the items from the cart; so remaining items stay there for the next iteration until i remove them.
```

L2:
```text
I want to use all those method in paralel. So once one rule matches, boom. So I'd like to do "add now", "add when convenient"; and when convenient will ask me which rule to pick; showing by default the latest rule use for that product
```

L3: Selected decisions: `Local desired-items list`; `Review exact matches first`; `Multiple rules per item`; `Ready immediately`.

L4: The current purchased-product snapshot is not transaction proof; candidates require user confirmation.
