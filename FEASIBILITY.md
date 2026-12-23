# Grocery integration feasibility

## Outcome

- **Marchand Chez Duff — GO WITH LIMITATIONS.** Public catalog search and product lookup return real product data through the CLI. A cart-add request produces a browser handoff, not a CLI mutation. Cart listing/removal and access to a normal browser session remain unverified or unsupported.
- **Metro Plouffe Waterloo — REQUIRES FURTHER INVESTIGATION.** The two tested direct no-login public HTTP search routes returned 403; that evidence is path-specific. Separately, one live MCP page-1 query succeeded with 13 results, which does not establish general or full search support. User-reported cart/store outcomes and remaining evidence gaps are detailed below.

No checkout, purchase, personal session, or personal cart was used. Fixture-based tests and source/documentation observations are not treated as live merchant evidence; the cited raw MCP fixture records one live call.

## T2 offline implementation status

- The Metro adapter uses structured stdio MCP calls to `Wingjam/metro-inc-mcp` pinned at `49e081dd6022dc544549af6217c9a65017fc44fc`, with the official MCP Python SDK v2.3.0 in an optional `metro` extra. Source calls `search_products` with page 1 and maps every structured product returned on that page. One live query (`Cinnamon Toast Crunch`, page 1) returned 13 results, captured in the [raw MCP fixture](tests/fixtures/metro_mcp/search_products.cinnamon-toast-crunch.fr.json); this proves only that query/page response, not general or full search support. For code `065633132115`, the fixture retains `price_text` `2 / 9,00 $` and `unit_price` `ou 6,99 $ ch. 1,27 $ /100 g`; the adapter maps the price to `9` and sale flag to `true`, leaves `regular_price` null as captured, and does not parse the combined offer/unit string into `unit_price` (null).
- Offline tests use a mocked SDK client only. Before MCP startup, the adapter requires both the path confirmation and a matching lowercase SHA-256 fingerprint of the cookie file; it launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd shadowing. A prior `metro-inc-mcp --help` probe with `METRO_BANNER=metro` exited 0 with no output; pinned source shows `--help` is unhandled and likely started stdio. The upstream server's startup itself does not read cookie contents or contact Metro, but the output does not establish duration or whether a tool ran.
- The offline T2 implementation includes mock-tested `store find` and explicit `store set-pickup` CLI commands. The user reports setting store 22 and slot 15967105 through the website; this does not verify the CLI store commands. A live read-only cart listing returned three structured lines. The user reports browser/MCP adds of `068100896343` succeeded and confirmed quantity 2; no fresh full-cart read followed. The earlier `4022` add HTTP 409 occurred before store selection and does not establish code invalidity. Remove/quantity behavior remains unverified. Regenerate the cookie SHA-256 before any future authorized call. **Risk: item 1 (pickup-store state and possible timeslot loss), item 3 (shared CLI output helper), item 2 (session boundary), and item 5 (pinned MCP transport).**



## Capability evidence

Statuses below apply to the exact POC paths tested. `PARTIAL` distinguishes an observed API or isolated-session capability from an unimplemented CLI or normal-browser integration.

### Metro Plouffe Waterloo

| ID | Capability | Status | Evidence and boundary |
|---|---|---|---|
| 01 | Keyword search | PARTIAL | L9–L10: direct no-login `search_products` GET and `quick_search` POST each returned HTTP 403 via ordinary stdlib requests. Separately, one live MCP `search_products` page-1 query returned 13 results (see the raw fixture above); this proves only that query/page response, not general or full search support. User reports an earlier CLI search returned `4022`, which browser search did not find; the exact query/output is not preserved. |
| 02 | Stable product or variant identifiers | PARTIAL | User reports valid code `068100896343` was accepted by browser and MCP add after store/slot setup, while earlier code `4022` was not found by browser search. This supports one addable code, not general search-ID reliability; the exact original search output is not preserved. |
| 03 | Product images | UNKNOWN | The captured live MCP search page contains product records but no image URL field; no Metro image was observed. |
| 04 | Current CAD prices | PARTIAL | The captured MCP result for `065633134423` reports `price: 5.99`. This is one retrieval-time sample, not broad price coverage. For `065633132115`, the combined multi-buy text is not normalized into offer detail (see T2 status). |
| 05 | Package quantity and unit | PARTIAL | The captured MCP result for `065633132115` includes `size: 354 g`, which source parsing can normalize; this single result does not establish broader coverage. |
| 06 | Product availability | UNKNOWN | L4, L9–L10: no live Metro product availability was observed. |
| 07 | Add to cart | PARTIAL | User reports browser/MCP adds of valid code `068100896343` succeeded after store 22/slot 15967105 setup, and confirmed quantity 2. The earlier `4022` HTTP 409 occurred before store selection and does not establish code invalidity. No fresh full-cart read followed. Store discovery/selection CLI methods remain mock-tested; the structured upstream path still requires the dedicated-session path and exact SHA-256 guard. |
| 08 | Preserve existing cart contents | UNKNOWN | User reports adding a Metro product twice and confirming its quantity, but no post-add full-cart comparison verified preservation of other lines. |
| 09 | Browser-accessible cart | PARTIAL | User reports a browser add in the dedicated isolated Metro test session. This does not establish normal-browser session access or complete post-add cart state. |
| 10 | Remove test product and restore cart | BLOCKED | The dedicated test session is provisioned, but no live `remove_from_cart`/restore action has been attempted (L9–L10). `BLOCKED` means this operation lacks live proof, not that Metro permanently disallows it. The offline remove mapping does not establish live cart behavior. |
| 11 | Retrieve current cart contents | PASS | L22: authenticated `view_cart` through `.venv/bin/grocery cart list metro --json` returned three structured cart lines. This was read-only; the upstream refreshed the cookie file, so the SHA-256 guard must be regenerated before another call.
| 12 | Change product quantity | BLOCKED | The dedicated test session is provisioned, but no live quantity-change operation has been attempted (L4, L9–L10). `BLOCKED` means this operation lacks live proof, not that Metro permanently disallows it. |
| 13 | Direct product URL | PARTIAL | The captured live MCP search result for `065633132115` includes a product URL; standalone product lookup was not tested. |
| 14 | Regular versus promotional price | PARTIAL | The captured MCP result for `065633134423` includes `price: 5.99`, `regular_price: 9.29`, and `on_sale: true`; this is one sample, not a general promotion guarantee. |
| 15 | Authentication requirements | PARTIAL | L4 source/docs describe interactive login and Moi ID cookies for authenticated cart tools; the user has since completed dedicated login and authenticated `view_cart` succeeded; session persistence/expiry has not been tested. |
| 16 | Store-specific pricing requirements | PARTIAL | L4 source/docs describe one `METRO_BANNER` per instance. User reports selecting store 22 through the website; Waterloo-specific pricing was not observed, and the CLI store-selection path remains mock-tested only. |
| 17 | Session persistence requirements | PARTIAL | L4 source/docs describe sessions that may expire after roughly 30–45 minutes idle; no live session persistence test was performed. |
| 18 | MCP availability and usefulness | PARTIAL | L4/L15 identify the public MIT upstream and structured search/cart tools. The adapter uses a pinned optional package and SDK v2.3.0; its search mapping is mock-tested, with one live query/page captured (see row 01 and the raw fixture). General or full search support remains unverified. The two prior direct no-login routes returned 403 (L9–L10); authenticated cart retrieval succeeded via `view_cart` (L22), and the user reports an MCP add of `068100896343` succeeded after store/slot setup. Other cart behavior remains unverified. |

### Marchand Chez Duff

| ID | Capability | Status | Evidence and boundary |
|---|---|---|---|
| 01 | Keyword search | PASS | L5: 11 bounded UCP searches (the ten listed grocery terms plus unaccented `oeufs`) returned HTTP 200 and three products each. L11: live `search "tomates"` returned five variant rows across three products. That search preceded a variant-name-composition fix, which was fixture-tested only. |
| 02 | Stable product or variant identifiers | PASS | L11: live tomato search and `product duff 'gid://shopify/Product/9404509520111' --json` returned product `9404509520111` and variant `49614929101039`. |
| 03 | Product images | PASS | L11: the live `product duff ... --json` response included the product image URL. |
| 04 | Current CAD prices | PASS | L11: the live product response reported CAD $2.99. L5 records additional live UCP sample prices. These observations are samples, not a price guarantee. |
| 05 | Package quantity and unit | PARTIAL | L5: some live product names state sizes (for example, 340 g and 4 L); L11's product response left other fields null. Structured package quantity/unit normalization is not established. |
| 06 | Product availability | PASS | L5's sampled variants and L11's live product response reported `available=true`. |
| 07 | Add to cart | PARTIAL | L11: CLI `cart add` returned `requires_browser`, a variant-specific `/cart/add` URL, and `cart_mutated:false`; it did not mutate the cart. L3 verified a browser-side add only in an isolated context. |
| 08 | Preserve existing cart contents | PARTIAL | L3: same-origin `/cart/add.js` in an isolated Playwright session added a test line and preserved a control line. This does not prove CLI mutation or access to a normal browser session. |
| 09 | Browser-accessible cart | PARTIAL | L2–L3: cart/permalink contents were visible in isolated browser contexts. No personal or normal browser session was tested; the latest CLI handoff URL was not opened (L11). |
| 10 | Remove test product and restore cart | PARTIAL | L3: isolated-browser `/cart/update.js` changed the test quantity and removed the test line while retaining the control. CLI cart removal remains unsupported (L11). |
| 11 | Retrieve current cart contents | PARTIAL | L2: anonymous UCP `get_cart` and cart-list operations were verified; L3: isolated-browser `/cart.js` returned the cart. CLI cart listing remains unsupported. |
| 12 | Change product quantity | PARTIAL | L2–L3: isolated UCP/browser operations changed quantities and restored the control state. This is not a CLI quantity-change capability. |
| 13 | Direct product URL | PASS | L11: the live `product duff ... --json` response returned the product URL. URL retrieval was verified; this does not by itself prove a browser-session handoff. |
| 14 | Regular versus promotional price | PASS | L5: a live Brie result reported CAD $8.99 with list price $14.99. This is a verified sample, not a general promotion guarantee. |
| 15 | Authentication requirements | PARTIAL | L2: public catalog and anonymous UCP cart calls worked without a personal account session. Requirements for synchronizing with a user's normal authenticated browser cart were not tested. |
| 16 | Store-specific pricing requirements | UNKNOWN | L2: a Waterloo pickup option was visible, but no location was selected; Waterloo-specific pricing remains unverified. |
| 17 | Session persistence requirements | PARTIAL | L2–L3: anonymous UCP and same-browser-session cart operations worked. Cross-session persistence and CLI access to a normal browser session were not established. |
| 18 | MCP availability and usefulness | PASS | L2: live UCP exposed catalog and cart tools, and catalog/cart operations were exercised. The legacy `/api/mcp` path returned 404; UCP results do not establish access to a normal browser cart. |

## Representative live catalog evidence

- `Tomate rouge LOCALE`: product `9404509520111`, variant `49614929101039`, CAD $2.99, available. The live product lookup also returned its product URL and image URL (L11).
- Other bounded UCP samples included `Bananes - Main de 6` $3.59, `Lait 3,25% - 4L` $9.21, `Oeufs larges - 12` $5.99, and `Brie Brise du matin – 300 g` $8.99/list $14.99 (L5). Strawberry prices varied across variants; do not assign each price to a package size without variant-level evidence.
- UCP `update_cart` replaces the full line-item list; preserving other items requires sending the complete desired list (L2). In a separate isolated browser session, same-origin add/update operations preserved a control line and removed the test line (L3). Shopify cart permalinks can replace rather than merge existing cart contents (L2).

## Recommendations

- **Metro — REQUIRES FURTHER INVESTIGATION.** The dedicated test session is provisioned; read-only retrieval is verified and the user reports one valid-code add. One live MCP page-1 query is captured, but general/full search remains unverified. Do not use TLS/Chrome impersonation or repeat the denied direct routes.
- **Chez Duff — GO WITH LIMITATIONS.** Proceed with public catalog/product lookup and a user-mediated browser handoff. Keep CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, and package/unit normalization outside the verified claim until directly tested.
