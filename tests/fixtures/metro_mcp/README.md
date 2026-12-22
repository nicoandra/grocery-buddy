# Metro MCP response fixtures

This directory stores structured responses returned by the pinned Metro MCP tools used by the read-only price indexer.

## Read tools in scope

- `view_favorites(language="fr")` — product fields, saved quantity, and the MCP freshness note.
- `view_purchased_products(page=<n>, language="fr")` — paginated online-purchase products with today's prices; capture each page needed to cover the reported total.

The indexer does not need `add_to_favorites` or `remove_from_favorites`: they mutate the Metro account and are not price-reading inputs. Do not call them during fixture capture.

Fixtures must contain MCP structured responses, not credentials, cookie data, or authentication fingerprints. Preserve the source freshness note and nullable product fields. `view_purchased_products` prices are observations from the capture day, not historical order prices.

## Captured fixtures

- `view_favorites.fr.json` — 19 favorites from the dedicated Metro test account, including saved quantities and the MCP freshness note.
- `view_purchased_products.page-1.fr.json` — successful empty response (`total: 0`), so no additional pages were needed for this capture.
- `manifest.json` — capture timestamp, MCP package version/commit, tool arguments, and counts.

These are shape/provenance fixtures from the dedicated test account; their prices are not durable expected values. The MCP client logged in successfully and refreshed the configured cookie file during the read-only calls. Do not run a periodic keepalive; reauthenticate locally if a future call reports expiry.
