# Metro MCP response fixtures

This directory stores structured responses returned by the pinned Metro MCP tools used by the read-only price indexer.

## Read tools in scope

- `view_favorites(language="fr")` — product fields, saved quantity, and the MCP freshness note.
- `view_purchased_products(page=<n>, language="fr")` — paginated online-purchase products with today's prices; capture each page needed to cover the reported total.
- `search_products(query=<text>, page=<n>, language="fr")` — paginated catalog results with raw offer and product fields; this fixture is the MCP `structured_content`, not normalized CLI `Product` output.

The indexer does not need `add_to_favorites` or `remove_from_favorites`: they mutate the Metro account and are not price-reading inputs. Do not call them during fixture capture.

Fixtures must contain MCP structured responses, not credentials, cookie data, or authentication fingerprints. Preserve the source freshness note and nullable product fields. `view_purchased_products` prices are observations from the capture day, not historical order prices.

## Captured fixtures

- `view_favorites.fr.json` — 19 favorites from the dedicated Metro test account, including saved quantities and the MCP freshness note.
- `view_purchased_products.page-1.fr.json` — successful empty response (`total: 0`), so no additional pages were needed for this capture.
- [`search_products.cinnamon-toast-crunch.fr.json`](search_products.cinnamon-toast-crunch.fr.json) — live `search_products(query="Cinnamon Toast Crunch", page=1, language="fr")` raw MCP `structured_content` for all 13 results from page 1, not normalized CLI `Product` output.
- `manifest.json` — capture timestamp, MCP package version/commit, tool arguments, result representation, and counts.

## Known fixture caveat

These are shape/provenance fixtures from the dedicated test account.

- **Raw MCP `structured_content`:** Target code `065633132115` (354 g) has `price_text` `2 / 9,00 $` and `unit_price` `ou 6,99 $ ch. 1,27 $ /100 g`.
- **Normalized CLI `Product` output:** The adapter sets `price` to `9` CAD and `on_sale` to `true`, but drops the multi-buy qualification and leaves `unit_price` null; `regular_price` is also null. Do not mistake the `2 / 9,00 $` offer for a simple per-item shelf price.
- **Price stability:** Prices are capture-time observations and not durable expected values.
- **Query scope:** This broad query also returns cinnamon-related and unrelated products, not only exact-brand matches.

The MCP client logged in successfully and refreshed the configured cookie file during the read-only calls. Do not run a periodic keepalive; reauthenticate locally if a future call reports expiry.
