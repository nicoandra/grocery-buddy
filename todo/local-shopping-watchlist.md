# Local Shopping Watchlist

## Problem Statement

The project can currently record and display monitored products and their store-price observations, but it has no local list of products the user intends to buy. The user wants to add desired products, have the system indicate when a product is ready to buy, and keep uncompleted products for later runs. “Add” in this feature means add to the user's local desired-items list; it does not mean mutate a retailer's cart.

The existing monitor's favorites and purchased-product source membership is not a user-owned shopping list. In particular, a purchased-product snapshot can contain today's listing price and is not a receipt or proof of a particular recent purchase. A price observation is also a time-stamped storefront observation, not a guaranteed current price or transaction record. The feature must keep these concepts separate and require review before a purchase candidate completes a desired item.

## Solution

Add a persistent, local desired-items list with a desired quantity and one of two modes:

- **Add now** — the item is ready immediately, without waiting for a price rule.
- **Add when convenient** — the user chooses one or more price rules for the item. Enabled rules run in parallel; any one matching rule makes the item ready.

The supported conditional rule methods are an absolute target total, savings compared with the same-quantity single-unit baseline, and a drop compared with recent price history. When configuring a conditional item, show the latest rule set previously used for that exact product as the default selection. A ready-item alert is local and explains the matching rule and the observation that caused it.

On a local run, the user can review exact store-and-product-code purchase candidates and explicitly confirm a match before the corresponding desired item is marked done and removed from the active list. No name-only or approximate match completes an item. Every other item remains in the local list for the next iteration until it is confirmed done or the user removes it.

Keep desired-list persistence additive and separate from monitor source membership and append-only price observations. The Product Explorer is the likely existing user-facing seam; local UI and/or CLI output is in scope, while external notifications and retailer-cart mutations are not.

## User Stories

1. As a grocery shopper, I want a local desired-items list, so that I can remember products I intend to buy independently of retailer favorites and purchase-history snapshots.
2. As a grocery shopper, I want to add a product from the project's local product experience, so that I can create a desired item without relying on a retailer-cart operation.
3. As a grocery shopper, I want each desired item to retain its exact store and product code, so that products from different stores or with similar names are not confused.
4. As a grocery shopper, I want product codes preserved as strings, so that leading zeroes and the merchant's exact identifier remain intact.
5. As a grocery shopper, I want the same product code at two stores to remain two distinct identities, so that store-specific prices and purchase matches stay separate.
6. As a grocery shopper, I want to record a desired quantity, so that readiness and purchase review are associated with the amount I intend to buy.
7. As a grocery shopper, I want to choose **Add now**, so that an item is immediately ready without a price condition.
8. As a grocery shopper, I want to choose **Add when convenient**, so that I can wait for one or more price conditions before the item is ready.
9. As a grocery shopper, I want to enable multiple price-rule methods for one item, so that each method can independently make the item ready.
10. As a grocery shopper, I want an absolute target-total rule, so that an item becomes ready when an observed price option reaches my target total.
11. As a grocery shopper, I want a savings rule against the same-quantity single-unit baseline, so that I can be alerted when an observed offer saves enough compared with buying that quantity at the single-unit price.
12. As a grocery shopper, I want a recent-history drop rule, so that I can be alerted when an observed price has fallen enough relative to the product's recent observations.
13. As a grocery shopper, I want each configured rule to be evaluated independently, so that the rules operate in parallel rather than requiring every condition to match.
14. As a grocery shopper, I want any one enabled rule to make an item ready, so that the first matching condition produces the “boom” alert I asked for.
15. As a grocery shopper, I want the rule picker to show the latest rule set I used for that exact product by default, so that I can reuse my most recent choice without rebuilding it each time.
16. As a grocery shopper, I want to see and change the defaulted rule set before saving, so that a remembered selection does not silently prevent me from choosing different rules.
17. As a grocery shopper, I want a ready alert to name the rule that matched, so that I understand why the item is being recommended now.
18. As a grocery shopper, I want a ready alert to show the relevant observed amount, comparison, quantity/offer details when supplied, and observation time, so that I can judge the evidence behind the recommendation.
19. As a grocery shopper, I want the feature to distinguish a store-price observation from a guaranteed price or paid price, so that I do not mistake a listing snapshot for a transaction.
20. As a grocery shopper, I want local runs to evaluate the monitor data already available to the feature, so that desired-list evaluation does not itself mutate a retailer account or cart.
21. As a grocery shopper, I want to review purchase candidates that match the exact store and product code, so that completion is based on product identity rather than a similar name.
22. As a grocery shopper, I want to confirm each exact purchase candidate before the desired item is marked done, so that an imperfect or historical snapshot cannot silently clear my list.
23. As a grocery shopper, I want an unconfirmed, missing, or non-exact purchase candidate to leave the desired item active, so that uncertainty never removes something I still intend to buy.
24. As a grocery shopper, I want a confirmed purchased item removed from the active desired-items list, so that the list reflects what remains to buy.
25. As a grocery shopper, I want all other desired items to remain persisted after a run, so that they are still available during the next iteration.
26. As a grocery shopper, I want to remove an item manually, so that I can stop tracking something I no longer intend to buy.
27. As a grocery shopper, I want to edit an item's quantity, mode, or rule set, so that the list can follow a change in my plans without losing unrelated items.
28. As a grocery shopper, I want the desired-items list to remain separate from monitor favorites/purchased source membership, so that changing one concept does not rewrite the other.
29. As a grocery shopper, I want existing price observations preserved when desired items are added or completed, so that the feature does not erase or rewrite price history.
30. As a grocery shopper, I want ready-item and purchase-review results in local UI and/or CLI output, so that I can use the feature without an external notification service.
31. As a grocery shopper, I want the feature to avoid retailer-cart, checkout, and payment actions, so that I remain in control of any actual purchase.

## Implementation Decisions

- Model a desired item using the exact `(store, product_code)` identity already used by the monitor. Keep `product_code` as a string. Product names and URLs may help presentation but are not identity or purchase-match fallbacks.
- Store desired quantity, mode, rule set, readiness/completion state, and the user's confirmation as local desired-list data. Keep this data separate from monitor product/source membership and price observations.
- Treat **Add now** as immediately ready. Treat **Add when convenient** as rule-driven and allow multiple enabled rules to be evaluated in parallel with OR semantics: any match makes the item ready.
- Support the three requested rule methods: absolute target total; savings versus the same-quantity single-unit baseline; and drop versus recent history. Use only supplied price-option information and recorded observations. Do not synthesize missing prices or infer an offer from a product code or name.
- Remember the latest rule set used for the exact product and show it as the next picker default. The user still reviews the selection; a default is not an implicit save or a silent change to an existing desired item.
- Explain readiness from the matching rule and the underlying price observation. Keep the observed timestamp and any supplied price-option minimum quantity visible where relevant; do not present a listing observation as a paid price or price guarantee.
- Purchase review requires an exact store-and-product-code candidate plus explicit user confirmation. Confirmation removes that item from the active desired list; no other desired item is removed by the same review.
- Use additive local persistence. Do not repurpose or overwrite monitor source membership, and preserve its append-only price observations and existing payloads.
- Keep the existing monitor query surface read-only. Any desired-list writes use a separate local boundary; Product Explorer is the likely presentation seam, with local CLI output as an appropriate companion or alternative.
- Keep the first version local. It does not send external notifications, mutate Metro/other retailer carts, perform checkout, or submit purchases.

## Testing Decisions

- Prefer a public-behavior test through the Product Explorer/local workflow, backed by a temporary local database, rather than testing private helpers. Exercise adding, editing, evaluating, reviewing, confirming, removing, and retaining desired items through the highest usable public seam. If a CLI command is selected as a supported user entry point, cover that command's observable output as well.
- Verify exact `(store, product_code)` matching, leading-zero preservation, same-code/different-store separation, desired-quantity persistence, and non-interference with monitor membership and append-only observations.
- Verify **Add now** is ready immediately; conditional rules are evaluated in parallel; any matching rule is sufficient; non-matching items remain active; and an alert identifies the matching rule and its observation.
- Verify the picker defaults to the most recently used rule set for the same product and that the user can change that selection. Cover the no-prior-rule-set path without inventing an automatic default.
- Verify purchase review requires an exact identity and explicit confirmation, that unconfirmed candidates do not complete items, and that all unrelated desired items remain for later runs.
- Verify local evaluation and desired-list operations do not call a retailer, mutate an actual retailer cart, or write through the monitor's read-only query API. Verify existing monitor observations remain unchanged.
- Relevant prior art includes `tests/test_storage.py` for exact store/product identity, source membership, append-only price observations, and additive migration preservation; `tests/test_monitor_api.py` for the public read-only API, all-store identity, exact product-code history, and no external Metro calls; `web/test/explorer.test.ts` for Product Explorer parsing, price-option handling, explicit store identity, and local filtering without fetching; and `tests/test_monitor_refresh.py` / `tests/test_cli.py` for monitor-run and user-facing command behavior.
- Tests for numeric thresholds, history windows, offer-to-desired-quantity mapping, duplicate-item behavior, and alert deduplication require the open decisions below before expected outcomes can be specified.

## Out of Scope

- Adding, removing, or changing products in a Metro or other retailer cart.
- Checkout, payment, ordering, pickup-slot reservation, or automatic purchasing.
- Treating a product's monitor `purchased` source membership or a current-price snapshot as proof of a recent transaction.
- External email, SMS, push, or other notification delivery.
- A background scheduler or an implicit retailer refresh triggered by desired-list evaluation.
- Replacing the monitor's existing source-membership model or rewriting historical price observations.
- Product equivalence/fuzzy matching across stores or by product name.
- New retailer integrations, product-search behavior, or an issue-tracker workflow.

## Further Notes

- Repository documentation uses terms such as **monitor**, **source membership**, **price observation**, **price option**, and **Product Explorer**. No standalone glossary or ADR document was found during the local documentation review; the design above follows those established terms and the documented read-only/local boundary.
- The current monitor storage records `(store, product_code)`, favorites/purchased source membership, and append-only price observations. The monitor refresh reads favorites and purchased-product snapshots; the latter includes today's prices and is not a receipt or proof of a particular purchase. The Product Explorer's monitor API is currently read-only, and retailer-cart operations are distinct remote mutations.
- Open design notes (intentionally not assigned invented defaults):
  1. Choose the numeric threshold/value semantics for each rule, including whether savings and history-drop thresholds are amounts, percentages, or both.
  2. Choose the historical comparison window and eligible observation policy for the recent-history drop rule.
  3. Define how desired quantity maps to supplied `price_options`, including minimum-quantity offers, bundles, and products whose quantities are not represented by an option. Do not infer behavior beyond supplied option totals/minimum quantities.
  4. Define whether duplicate entries for the same exact store/product identity are rejected, merged, or separately allowed.
  5. Define alert deduplication and repeat cadence across local runs.
  6. Identify which available purchase evidence supplies review candidates. The current Metro purchased-product snapshot can be shown only as a candidate signal; it is not transaction proof. Confirmation remains required.
  7. Define what the first rule picker shows when no prior rule set exists for the product; the user must make an explicit choice rather than receiving an invented rule default.
- The spec remains a local project document. No issue or `ready-for-agent` label is claimed because no issue tracker or triage vocabulary is configured.
