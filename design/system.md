# Local Shopping Watchlist — design system sync

> A source-faithful visual reference for the Product Explorer/watchlist work. This is a documentation artifact, not a production stylesheet or a claim that T3 behavior is implemented.

## Provenance and scope

- **Only design source:** [`web/styles.css`](../web/styles.css). Every visual value below is copied from that file; source references in each section point there.
- **Feature context only:** [`odd/tasks/local-shopping-watchlist.md`](../odd/tasks/local-shopping-watchlist.md), especially T3 and S5–S9. The artboard shows local offer evidence, ready/waiting, and simulated-cart concepts without implying retailer calls or checkout.
- Existing source describes selectors and literal values, not a complete normalized design-token scale. Keep literal values literal; do not infer missing aliases or spacing steps.
- The gentle-design skill and `gentle_design` command were unavailable in this session. This sync follows the supplied task contract and the CSS source; it does not claim the gentle-ui-design skill was read.

## Colors

**Source:** `web/styles.css` (`:root`, lines 3–20, plus component selectors).

### Declared custom properties

| Source property | Value |
| --- | --- |
| `--ink` | `#183247` |
| `--ink-soft` | `#496174` |
| `--muted` | `#607787` |
| `--line` | `#dce6eb` |
| `--line-soft` | `#eaf0f3` |
| `--canvas` | `#f5f8fa` |
| `--paper` | `#fff` |
| `--blue` | `#2376a3` |
| `--blue-strong` | `#125b82` |
| `--blue-soft` | `#eaf5fa` |
| `--green` | `#2e7966` |
| `--green-soft` | `#e8f5ef` |
| `--sidebar` | `#f0f6f8` |

### Other literal selector colors

These are exact additional hex literals from `web/styles.css`; they are not promoted to new named tokens:

```text
#155d80  #1677a8  #173b51  #1b374b  #1d394d  #1e4054
#223f52  #255a72  #285c4f  #2c4a5c  #2f806b  #326854
#326f92  #344f61  #36728f  #36876e  #376b5b  #39867f
#3b8a83  #3c5869  #405a6b  #42836e  #466e61  #48687a
#506b7c  #50768a  #526d7c  #526e7d  #526f6b  #52766b
#536d7c  #577283  #597483  #5c7483  #5c7788  #617b8a
#637a89  #647b89  #687f8c  #68808e  #9aabb5  #b9d5ca
#cfdce2  #cfdfe6  #d5eaf2  #d7e2e8  #d7eaf0  #d8e7e6
#d8e8e4  #d9e5ea  #dcebf0  #e0e9ed  #e1f2e9  #e2f1f7
#e6f0f3  #e6f2f8  #e7eef1  #e9f3f7  #edf7fa  #eef7f2
#eff8f4  #f0f3f5  #f5fafc  #f6fbfd  #f8fafb  #f8fcfa
#fbfdfe
```

Other exact color forms in the source are `rgba(255,255,255,.78)`, `rgba(25,67,86,.07)`, `rgba(28, 65, 85, .045)`, `rgba(28, 65, 85, .035)`, and `rgba(46, 121, 102, .17)`. The source also uses `transparent`, `inherit`, and `none` in component rules. These are source values, not extra palette tokens.

## Typography

**Source:** `web/styles.css` (root and component typography rules).

- Declared root stack: `Inter, ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`.
- The artboard uses only the system fallback stack already present in the source: `ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif`. It does not load Inter or any external font.
- Explicit font sizes: `9px`, `10px`, `11px`, `11.5px`, `12px`, `13px`, `14px`, `16px`, `18px`, `21px`, `24px`, `25px`.
- Explicit weights: `550`, `560`, `570`, `600`, `630`, `680`, `690`, `700`, `710`, `720`, `730`, `740`, `750`, `760`, `770`.
- Explicit line heights: `1.15`, `1.2`, `1.35`, `1.4`, `1.45`, `1.5`.
- Explicit letter spacing: `-.7px`, `-.45px`, `-.35px`, `-.25px`, `-.12px`, `.55px`, `.65px`, `.85px`, `1.1px`, `1.15px`.
- `font-variant-numeric: tabular-nums` appears for prices, observations, and chart labels. Uppercase captions use `text-transform: uppercase`.
- No separate type scale or semantic weight names are declared.

## Spacing

**Source:** `web/styles.css` (margin, padding, and gap declarations). There are no spacing custom properties and no declared base unit. The following are the distinct nonzero pixel lengths found in those declarations, not an inferred scale:

`-2px`, `-1px`, `1px`, `2px`, `3px`, `4px`, `5px`, `6px`, `7px`, `8px`, `9px`, `10px`, `11px`, `12px`, `13px`, `14px`, `15px`, `16px`, `17px`, `18px`, `19px`, `20px`, `21px`, `22px`, `23px`, `24px`, `28px`, `30px`, `35px`, `36px`.

The source also uses zero spacing. Preserve the actual component combinations when relevant, for example `.page` padding `23px 30px 28px`, `.sidebar` padding `22px 14px 16px`, `.workspace` gap `17px`, and `.product-row` padding `10px 9px`. Responsive rules change some values; see Component rules.

## Radius

**Source:** `web/styles.css` (radius declarations in component selectors).

- Declared radius property: `--radius: 14px`.
- Other explicit radii: `8px`, `9px`, `10px`, `11px`, `20px`, and `50%`.
- `.panel` references `var(--radius)`. No additional radius scale is declared.

## Shadows

**Source:** `web/styles.css` (`--shadow`, `.brand-mark`, `.status-dot`). Kept separate from motion.

- `--shadow`: `0 3px 12px rgba(28, 65, 85, .045), 0 1px 2px rgba(28, 65, 85, .035)`.
- `.brand-mark`: `0 4px 9px rgba(46, 121, 102, .17)`.
- `.status-dot`: `0 0 0 3px #e1f2e9`.
- No other shadow values are declared.

## Motion

**Source:** `web/styles.css` (`.app-shell`, `.collapse-button svg`, and the reduced-motion media query). Kept separate from shadows.

- `.app-shell`: `transition: grid-template-columns .22s ease`.
- `.collapse-button svg`: `transition: transform .22s ease`.
- Under `@media (prefers-reduced-motion: reduce)`: `scroll-behavior: auto !important`, `animation-duration: .01ms !important`, `animation-iteration-count: 1 !important`, and `transition-duration: .01ms !important` for all elements and pseudo-elements.
- No named motion tokens or other animation values are declared.

## Component rules

**Source:** `web/styles.css` (component selectors and responsive media queries). The notes below summarize existing rules; they are not new component contracts.

- **App shell and navigation:** grid sidebar/content at `248px minmax(0, 1fr)`; collapsed sidebar is `76px`. Sidebar has the `--sidebar` surface and a right divider. Nav rows have `42px` minimum height, `9px` radius, transparent border at rest, hover surface `#e6f0f3`, and current-page color/surface/border `#155d80` / `#e2f1f7` / `#d5eaf2`.
- **Brand/status:** `.brand-mark` is `34px` square with `11px` radius and its own shadow. Status note uses a border, pale green surface, and a dot with a ring shadow.
- **Top bar and page:** top bar minimum height is `64px`; page max width is `1660px` with `23px 30px 28px` padding. Breadcrumb, status, cart button, eyebrow, heading, and supporting note each have direct selector typography and spacing values in the source.
- **Workspace and panels:** two columns are `minmax(285px, 330px)` and `minmax(0, 1fr)`, with a `17px` gap. `.panel` uses `1px solid var(--line)`, `var(--radius)`, `var(--paper)`, and `var(--shadow)`.
- **Product list and search:** product rows use a `37px minmax(0, 1fr) auto` grid, `8px 10px` gap, `10px 9px` padding, and `10px` radius. Hover and pressed states use the existing literal surfaces/border. Search has a `38px` input, `8px` radius, and a `36px` left text inset for its leading icon.
- **Product details:** the price summary is a bordered `10px`-radius surface; the price tag and add button use the source's green-tinted fills/borders. Chart and observation selectors provide grid/axis/line/point and list-row rules.
- **Focus and disabled states:** `button:focus-visible`, `input:focus-visible`, and `a:focus-visible` use a `3px solid #1677a8` outline with `3px` offset. Disabled buttons and inputs get `cursor: not-allowed`; specific controls also define source opacity/color behavior.
- **Responsive breakpoints:** `1050px`, `900px`, `760px`, and `430px`. The source narrows the sidebar/workspace, stacks the workspace, changes navigation to wrapped rows, and adjusts the product list and control sizing at those breakpoints.
- **Feature-content boundary (task context, not design tokens):** T3 is the active Product Explorer integration. S5–S9 require exact identity, user-entered local offer batches linked to monitor observations, current-vs-historical evidence, ready/waiting distinction, and a local simulated cart only. The static artboard labels these states but does not implement actions, make retailer calls, or add checkout behavior.

## Source availability

All requested visual categories have explicit source values in `web/styles.css`. The source does **not** provide a normalized spacing scale, tokenized type scale, named color aliases for every literal, or named radius/shadow/motion scales; these are intentionally not invented. No other design source is used.
