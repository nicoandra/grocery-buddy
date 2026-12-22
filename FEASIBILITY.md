# Grocery integration feasibility

## Outcome

- **Marchand Chez Duff — GO WITH LIMITATIONS.** Public catalog search and product lookup return real product data through the CLI. A cart-add request produces a browser handoff, not a CLI mutation. Cart listing/removal and access to a normal browser session remain unverified or unsupported.
- **Metro Plouffe Waterloo — REQUIRES FURTHER INVESTIGATION.** Two documented no-login search routes each returned HTTP 403 through ordinary standard-library requests. This blocks the tested direct public-search path; it does not establish that Metro integration is impossible. The adapter now calls pinned MCP `search_products` page 1, but this is mock-tested only and no live result is verified. The user reports store 22 and slot 15967105 setup, successful browser/MCP adds of valid code `068100896343`, and quantity 2. The earlier `4022` CLI-search result is user-reported, its exact query/output is not preserved, and browser search found no product. The earlier add HTTP 409 occurred before store selection and does not establish code invalidity.

No checkout, purchase, personal session, or personal cart was used. Fixture tests and source/documentation observations are identified as such and are not treated as live merchant proof.

## T2 offline implementation status

- The Metro adapter uses structured stdio MCP calls to `Wingjam/metro-inc-mcp` pinned at `49e081dd6022dc544549af6217c9a65017fc44fc`, with the official MCP Python SDK v2.3.0 in an optional `metro` extra. Product search now uses `search_products` page 1, maps structured fields, and returns every product in that page instead of using `quick_search`; offline tests only, with no live MCP search call.
- Offline tests use a mocked SDK client only. Before MCP startup, the adapter requires both the path confirmation and a matching lowercase SHA-256 fingerprint of the cookie file; it launches the pinned module with Python isolated mode (`-I`) to prevent caller-cwd shadowing. A prior `metro-inc-mcp --help` probe with `METRO_BANNER=metro` exited 0 with no output; pinned source shows `--help` is unhandled and likely started stdio. The upstream server's startup itself does not read cookie contents or contact Metro, but the output does not establish duration or whether a tool ran. No live Metro search result is evidenced. A user-run read-only cart listing has succeeded, and the user reports a successful browser/MCP add of `068100896343` after store/slot setup; this does not verify search or other cart behavior.
- The offline T2 implementation includes mock-tested `store find` and explicit `store set-pickup` CLI commands. The user reports setting store 22 and slot 15967105 through the website; this does not verify the CLI store commands. A live read-only cart listing returned three structured lines. The user reports browser/MCP adds of `068100896343` succeeded and confirmed quantity 2; no fresh full-cart read followed. The earlier `4022` add HTTP 409 occurred before store selection. The direct no-login search routes remain HTTP 403; the new MCP full-search path is offline-tested only. Remove/quantity behavior remains unverified. Regenerate the cookie SHA-256 before any future authorized call. **Risk: item 1 (pickup-store state and possible timeslot loss), item 3 (shared CLI output helper), item 2 (session boundary), and item 5 (pinned MCP transport).**

## Acceptance summary

| Capability | Metro | Chez Duff | Evidence / Limitations |
|---|---|---|---|
| Keyword search | BLOCKED | PASS | Metro's documented direct `search_products` GET and `quick_search` POST each returned 403 (L9–L10); the adapter now uses pinned MCP `search_products` page 1 but this path is mock-tested only, with no live call. User reports the earlier CLI result included `4022`, which browser search did not find; exact query/output is not preserved. Duff's live `search "tomates"` returned five variant rows across three products; 11 bounded UCP queries also returned results (L5, L11). |
| Product ID | PARTIAL | PASS | User reports that Metro code `068100896343` was accepted through browser and MCP after store/slot setup; this does not verify general search-ID reliability, especially the user-reported `4022` mismatch. Duff live search and `product duff ... --json` returned real product and variant IDs (L11). |
| Product image | UNKNOWN | PASS | No Metro result. Duff's live product response included an image URL (L11). |
| Current price | UNKNOWN | PASS | No Metro price. Duff's live product response returned CAD $2.99; sampled UCP results included other CAD prices (L5, L11). |
| Package size | UNKNOWN | PARTIAL | Metro package fields were not observed. Duff product fields did not establish normalized package quantity/unit; some live names state sizes, which are not generalized into structured fields (L5, L11). |
| Availability | UNKNOWN | PASS | No Metro result. Sampled Duff variants and the live product response reported `available=true` (L5, L11). |
| Add to cart | PARTIAL | PARTIAL | User reports browser/MCP adds of valid Metro code `068100896343` succeeded after store 22/slot 15967105 setup, and confirmed quantity 2. The earlier `4022` add returned HTTP 409 before store selection and does not establish code invalidity. Duff CLI returns `requires_browser` and `cart_mutated:false`; an add was verified only in an isolated browser session (L3, L11). |
| Preserve cart | UNKNOWN | PARTIAL | User reports adding a Metro product twice and confirming its quantity, but no post-add full-cart comparison verified preservation of other lines. Duff same-session isolated-browser add preserved a control line; this does not prove CLI or normal-browser session access (L3). |
| Browser-accessible cart | PARTIAL | PARTIAL | User reports a browser add in the dedicated isolated Metro test session; this does not establish normal-browser session access. Duff cart/permalink and same-session behavior were observed in isolated browser contexts only, not a normal user browser (L2–L3). |
| Remove product | BLOCKED | PARTIAL | Metro's dedicated session is now provisioned, but no remove/restore action has been attempted. Duff removal/restore worked in an isolated browser session; CLI cart removal remains unsupported (L3, L11). |

## Capability evidence

Statuses below apply to the exact POC paths tested. `PARTIAL` distinguishes an observed API or isolated-session capability from an unimplemented CLI or normal-browser integration.

### Metro Plouffe Waterloo

| ID | Capability | Status | Evidence and boundary |
|---|---|---|---|
| 01 | Keyword search | BLOCKED | L9–L10: direct no-login `search_products` GET and `quick_search` POST each returned HTTP 403 via ordinary stdlib requests. The adapter now calls pinned MCP `search_products` page 1 but this is mock-tested only; no live MCP tool call or result is evidenced. User reports an earlier CLI search returned `4022`, which browser search did not find; the exact query/output is not preserved. This remains blocked for live POC proof, not a merchant-wide impossibility. |
| 02 | Stable product or variant identifiers | PARTIAL | User reports valid code `068100896343` was accepted by browser and MCP add after store/slot setup, while earlier code `4022` was not found by browser search. This supports one addable code, not general search-ID reliability; the exact original search output is not preserved. |
| 03 | Product images | UNKNOWN | L4, L9–L10: no live Metro product result or image URL was observed. |
| 04 | Current CAD prices | UNKNOWN | L4, L9–L10: no live Metro product price was observed. |
| 05 | Package quantity and unit | UNKNOWN | L4: no live package quantity/unit was observed; no values are inferred from source or fixtures. |
| 06 | Product availability | UNKNOWN | L4, L9–L10: no live Metro product availability was observed. |
| 07 | Add to cart | PARTIAL | User reports browser/MCP adds of valid code `068100896343` succeeded after store 22/slot 15967105 setup, and confirmed quantity 2. The earlier `4022` HTTP 409 occurred before store selection and does not establish code invalidity. No fresh full-cart read followed. Store discovery/selection CLI methods remain mock-tested; the structured upstream path still requires the dedicated-session path and exact SHA-256 guard. |
| 08 | Preserve existing cart contents | UNKNOWN | User reports adding a Metro product and confirming its quantity, but no post-add full-cart comparison verified preservation of other lines. |
| 09 | Browser-accessible cart | PARTIAL | User reports a browser add in the dedicated isolated Metro test session. This does not establish normal-browser session access or complete post-add cart state. |
| 10 | Remove test product and restore cart | BLOCKED | The dedicated test session is now provisioned, but no Metro cart remove/restore action has been attempted (L9–L10). The offline remove mapping does not establish live cart behavior. |
| 11 | Retrieve current cart contents | PASS | L22: authenticated `view_cart` through `.venv/bin/grocery cart list metro --json` returned three structured cart lines. This was read-only; the upstream refreshed the cookie file, so the SHA-256 guard must be regenerated before another call.
| 12 | Change product quantity | BLOCKED | The dedicated test session is now provisioned, but no Metro quantity operation has been attempted (L4, L9–L10). |
| 13 | Direct product URL | UNKNOWN | No live Metro product response was available to confirm a direct URL (L4, L9–L10). |
| 14 | Regular versus promotional price | UNKNOWN | No live Metro price or promotion fields were observed (L4, L9–L10). |
| 15 | Authentication requirements | PARTIAL | L4 source/docs describe interactive login and Moi ID cookies for authenticated cart tools; the user has since completed dedicated login and authenticated `view_cart` succeeded; session persistence/expiry has not been tested. |
| 16 | Store-specific pricing requirements | PARTIAL | L4 source/docs describe one `METRO_BANNER` per instance. User reports selecting store 22 through the website; Waterloo-specific pricing was not observed, and the CLI store-selection path remains mock-tested only. |
| 17 | Session persistence requirements | PARTIAL | L4 source/docs describe sessions that may expire after roughly 30–45 minutes idle; no live session persistence test was performed. |
| 18 | MCP availability and usefulness | PARTIAL | L4/L15 identify the public MIT upstream and structured search/cart tools. The adapter uses a pinned optional package and SDK v2.3.0; search calls are mock-tested only, and no live search call was made. The two prior direct no-login routes returned 403 (L9–L10); authenticated cart retrieval succeeded via `view_cart` (L22), and the user reports an MCP add of `068100896343` succeeded after store/slot setup. General live search and cart behavior remain unverified. |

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

- **Metro — REQUIRES FURTHER INVESTIGATION.** The dedicated test session is provisioned; read-only retrieval is verified and the user reports one valid-code add. Full-search behavior remains unverified; do not use TLS/Chrome impersonation or repeat the denied direct routes.
- **Chez Duff — GO WITH LIMITATIONS.** Proceed with public catalog/product lookup and a user-mediated browser handoff. Keep CLI cart mutation, CLI list/remove, normal-browser session access, store-specific pricing, and package/unit normalization outside the verified claim until directly tested.
