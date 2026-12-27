import {
  bindNavigationToggle,
  bindProductSearch,
  buildChartPriceSeries,
  deduplicateObservationsByUtcDay,
  filterProducts,
  formatListingPrice,
  formatObservedAt,
  formatPriceOption,
  parseHistory,
  productHasOffer,
  setChartVisibility,
  parseProducts,
  type ChartPriceSeries,
  type PriceObservation,
  type Product,
} from "./explorer.js";

const API_ORIGIN = "http://127.0.0.1:8765";
const WISHLIST_API_ORIGIN = "http://127.0.0.1:8766";
const STORE_KEY = "metro";
const SVG_NS = "http://www.w3.org/2000/svg";

type WishlistRuleData = {
  method: "target_total" | "savings" | "history_drop";
  threshold_minor: number | null;
  currency: string | null;
  threshold_percent: string | null;
  enabled: boolean;
};

type WishlistOfferData = {
  position: number;
  minimum_quantity: number;
  intended_quantity: number;
  offer_total_quantity: number;
  offer_total_minor: number;
  single_unit_baseline_minor: number;
  currency: string;
};

type WishlistBatchData = {
  batch_id: number;
  store: string;
  product_code: string;
  observation_id: number;
  recorded_at: string;
  is_current: boolean;
  offers: WishlistOfferData[];
};

type WishlistRuleMatchData = {
  rule: WishlistRuleData;
  observation_id: number;
  observed_at: string;
  details: Record<string, unknown>;
};

type WishlistEntryData = {
  store: string;
  product_code: string;
  desired_quantity: number;
  mode: "add_now" | "when_convenient";
  rules: WishlistRuleData[];
  current_observation_id: number | null;
  current_offer_batch_id: number | null;
  offer_batches: WishlistBatchData[];
  readiness: { ready: boolean; matching_rules: WishlistRuleMatchData[] };
};

type WishlistIntentData = Pick<WishlistEntryData, "store" | "product_code" | "desired_quantity" | "mode" | "rules">;
type ConfirmedOfferBatch = { batch_id: number; observation_id: number; store: string; product_code: string };
type SimulatedCartItemData = { store: string; product_code: string; desired_quantity: number; effective_quantity: number };

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function defaultRuleSet(): WishlistRuleData[] {
  return [
    { method: "target_total", threshold_minor: 1700, currency: "CAD", threshold_percent: null, enabled: true },
    { method: "savings", threshold_minor: null, currency: null, threshold_percent: "15", enabled: true },
    { method: "history_drop", threshold_minor: null, currency: null, threshold_percent: "8", enabled: true },
  ];
}

function parseWishlistRule(value: unknown): WishlistRuleData {
  if (!isRecord(value)
    || !["target_total", "savings", "history_drop"].includes(String(value.method))
    || !(value.threshold_minor === null || (Number.isSafeInteger(value.threshold_minor) && (value.threshold_minor as number) >= 0))
    || !(value.currency === null || typeof value.currency === "string")
    || !(value.threshold_percent === null || typeof value.threshold_percent === "string")
    || typeof value.enabled !== "boolean") {
    throw new Error("The local wishlist API returned an invalid rule.");
  }
  return value as WishlistRuleData;
}

function parseWishlistItems(payload: unknown): WishlistEntryData[] {
  if (!isRecord(payload) || !Array.isArray(payload.items)) {
    throw new Error("The local wishlist API returned an invalid item list.");
  }
  return payload.items.map((value): WishlistEntryData => {
    if (!isRecord(value)
      || typeof value.store !== "string"
      || typeof value.product_code !== "string"
      || !Number.isSafeInteger(value.desired_quantity)
      || (value.desired_quantity as number) < 1
      || (value.mode !== "add_now" && value.mode !== "when_convenient")
      || !Array.isArray(value.rules)
      || !(value.current_observation_id === null || (Number.isSafeInteger(value.current_observation_id) && (value.current_observation_id as number) > 0))
      || !(value.current_offer_batch_id === null || (Number.isSafeInteger(value.current_offer_batch_id) && (value.current_offer_batch_id as number) > 0))
      || !Array.isArray(value.offer_batches)
      || !isRecord(value.readiness)
      || typeof value.readiness.ready !== "boolean"
      || !Array.isArray(value.readiness.matching_rules)) {
      throw new Error("The local wishlist API returned an invalid item.");
    }
    const offerBatches = value.offer_batches.map((batchValue): WishlistBatchData => {
      if (!isRecord(batchValue)
        || !Number.isSafeInteger(batchValue.batch_id)
        || typeof batchValue.store !== "string"
        || typeof batchValue.product_code !== "string"
        || !Number.isSafeInteger(batchValue.observation_id)
        || typeof batchValue.recorded_at !== "string"
        || typeof batchValue.is_current !== "boolean"
        || !Array.isArray(batchValue.offers)) {
        throw new Error("The local wishlist API returned an invalid offer batch.");
      }
      const offers = batchValue.offers.map((offerValue): WishlistOfferData => {
        if (!isRecord(offerValue)
          || !Number.isSafeInteger(offerValue.position)
          || !Number.isSafeInteger(offerValue.minimum_quantity)
          || !Number.isSafeInteger(offerValue.intended_quantity)
          || !Number.isSafeInteger(offerValue.offer_total_quantity)
          || !Number.isSafeInteger(offerValue.offer_total_minor)
          || !Number.isSafeInteger(offerValue.single_unit_baseline_minor)
          || typeof offerValue.currency !== "string") {
          throw new Error("The local wishlist API returned an invalid offer.");
        }
        return offerValue as WishlistOfferData;
      });
      return { ...batchValue, offers } as WishlistBatchData;
    });
    const matches = value.readiness.matching_rules.map((matchValue): WishlistRuleMatchData => {
      if (!isRecord(matchValue)
        || !Number.isSafeInteger(matchValue.observation_id)
        || typeof matchValue.observed_at !== "string"
        || !isRecord(matchValue.details)) {
        throw new Error("The local wishlist API returned invalid rule evidence.");
      }
      return {
        rule: parseWishlistRule(matchValue.rule),
        observation_id: matchValue.observation_id as number,
        observed_at: matchValue.observed_at,
        details: matchValue.details,
      };
    });
    return {
      store: value.store,
      product_code: value.product_code,
      desired_quantity: value.desired_quantity as number,
      mode: value.mode,
      rules: value.rules.map(parseWishlistRule),
      current_observation_id: value.current_observation_id as number | null,
      current_offer_batch_id: value.current_offer_batch_id as number | null,
      offer_batches: offerBatches,
      readiness: { ready: value.readiness.ready, matching_rules: matches },
    };
  });
}

function parseWishlistIntent(value: unknown): WishlistIntentData {
  if (!isRecord(value)
    || typeof value.store !== "string"
    || typeof value.product_code !== "string"
    || !Number.isSafeInteger(value.desired_quantity)
    || (value.desired_quantity as number) < 1
    || (value.mode !== "add_now" && value.mode !== "when_convenient")
    || !Array.isArray(value.rules)) {
    throw new Error("The local wishlist API returned an invalid saved item.");
  }
  return {
    store: value.store,
    product_code: value.product_code,
    desired_quantity: value.desired_quantity as number,
    mode: value.mode,
    rules: value.rules.map(parseWishlistRule),
  };
}

function parseRuleSet(payload: unknown): WishlistRuleData[] | null {
  if (!isRecord(payload) || !(payload.rules === null || Array.isArray(payload.rules))) {
    throw new Error("The local wishlist API returned invalid rule defaults.");
  }
  return payload.rules === null ? null : payload.rules.map(parseWishlistRule);
}

function byId<T extends HTMLElement>(id: string): T {
  const element = document.getElementById(id);
  if (!element) throw new Error(`Required page element is missing: ${id}`);
  return element as T;
}

function textElement<K extends keyof HTMLElementTagNameMap>(
  tag: K,
  className: string,
  text: string,
): HTMLElementTagNameMap[K] {
  const element = document.createElement(tag);
  element.className = className;
  element.textContent = text;
  return element;
}

const sourceStatus = byId<HTMLParagraphElement>("source-status");
const productCount = byId<HTMLParagraphElement>("product-count");
const productSearch = byId<HTMLInputElement>("product-search");
const offersOnlyInput = byId<HTMLInputElement>("offers-only");
const productList = byId<HTMLUListElement>("product-list");
const selectedTitle = byId<HTMLHeadingElement>("selected-title");
const selectedCode = byId<HTMLParagraphElement>("selected-code");
const selectedPrice = byId<HTMLParagraphElement>("selected-price");
const selectedObserved = byId<HTMLParagraphElement>("selected-observed");
const selectedRegular = byId<HTMLParagraphElement>("selected-regular");
const selectedOptions = byId<HTMLDivElement>("selected-options");
const historyCount = byId<HTMLSpanElement>("history-count");
const chart = byId<SVGSVGElement>("price-chart");
const chartLegend = byId<HTMLUListElement>("chart-legend");
const chartEmpty = byId<HTMLParagraphElement>("chart-empty");
const unitPriceChart = byId<SVGSVGElement>("unit-price-chart");
const unitPriceChartLegend = byId<HTMLUListElement>("unit-price-chart-legend");
const unitPriceChartEmpty = byId<HTMLParagraphElement>("unit-price-chart-empty");
const observationList = byId<HTMLDivElement>("observation-list");
const wishlistReadiness = byId<HTMLSpanElement>("wishlist-readiness");
const wishlistSummary = byId<HTMLParagraphElement>("wishlist-summary");
const wishlistStoreKey = byId<HTMLElement>("wishlist-store-key");
const wishlistProductCode = byId<HTMLElement>("wishlist-product-code");
const monitorFavorite = byId<HTMLElement>("monitor-favorite");
const wishlistMembership = byId<HTMLElement>("wishlist-membership");
const wishlistApiStatus = byId<HTMLParagraphElement>("wishlist-api-status");
const wishlistWriteError = byId<HTMLParagraphElement>("wishlist-write-error");
const wishlistAddButton = byId<HTMLButtonElement>("wishlist-add");
const wishlistEditButton = byId<HTMLButtonElement>("wishlist-edit");
const wishlistRemoveButton = byId<HTMLButtonElement>("wishlist-remove");
const wishlistForm = byId<HTMLFormElement>("wishlist-form");
const wishlistSaveButton = byId<HTMLButtonElement>("wishlist-save");
const wishlistCancelButton = byId<HTMLButtonElement>("wishlist-cancel");
const wishlistAlert = byId<HTMLParagraphElement>("wishlist-alert");
const wishlistEvidence = byId<HTMLUListElement>("wishlist-rule-evidence");
const desiredQuantityInput = byId<HTMLInputElement>("desired-quantity");
const addNowInput = byId<HTMLInputElement>("wishlist-mode-add-now");
const whenConvenientInput = byId<HTMLInputElement>("wishlist-mode-convenient");
const targetTotalEnabledInput = byId<HTMLInputElement>("rule-target-total-enabled");
const targetTotalInput = byId<HTMLInputElement>("rule-target-total-threshold");
const targetCurrencyInput = byId<HTMLInputElement>("rule-target-total-currency");
const savingsEnabledInput = byId<HTMLInputElement>("rule-savings-enabled");
const savingsInput = byId<HTMLInputElement>("rule-savings-threshold");
const historyDropEnabledInput = byId<HTMLInputElement>("rule-history-drop-enabled");
const historyDropInput = byId<HTMLInputElement>("rule-history-drop-threshold");
const offerForm = byId<HTMLFormElement>("offer-entry-form");
const offerMinimumInput = byId<HTMLInputElement>("offer-minimum-quantity");
const offerTotalInput = byId<HTMLInputElement>("offer-total");
const offerBaselineInput = byId<HTMLInputElement>("offer-baseline");
const offerCurrencyInput = byId<HTMLInputElement>("offer-currency");
const offerPreview = byId<HTMLDivElement>("offer-intended-preview");
const offerWriteError = byId<HTMLParagraphElement>("offer-write-error");
const offerSaveButton = byId<HTMLButtonElement>("offer-save");
const currentOfferEvidence = byId<HTMLDivElement>("offer-current-evidence");
const historicalOfferEvidence = byId<HTMLDivElement>("offer-history");
const simulatedCartStatus = byId<HTMLParagraphElement>("simulated-cart-status");
const simulatedCartError = byId<HTMLParagraphElement>("simulated-cart-error");
const simulatedCartItemsElement = byId<HTMLUListElement>("simulated-cart-items");
const simulatedCartQuantityChoice = byId<HTMLDivElement>("simulated-cart-quantity-choice");
const simulatedCartQuantity = byId<HTMLSelectElement>("simulated-cart-quantity");
const simulatedCartMoveButton = byId<HTMLButtonElement>("simulated-cart-move-button");
const quantityUnit = byId<HTMLSpanElement>("quantity-unit");

let products: Product[] = [];
const productHistoryCache = new Map<string, PriceObservation[]>();
const productHistoryRequests = new Map<string, Promise<PriceObservation[]>>();
let searchQuery = "";
let activeProduct: Product | null = null;
let activeLatestObservation: PriceObservation | null = null;
let activeHistoryRequest: AbortController | null = null;
let selectionVersion = 0;
let wishlistItems: WishlistEntryData[] = [];
let wishlistApiAvailable = false;
let selectedRuleDefaults: WishlistRuleData[] = defaultRuleSet();
let activeWishlistItem: WishlistEntryData | null = null;
let confirmedWishlistIntent: WishlistIntentData | null = null;
let confirmedOfferBatch: ConfirmedOfferBatch | null = null;
let isWishlistEditing = false;
let wishlistWritePending = false;
let simulatedCartItems: SimulatedCartItemData[] = [];
let simulatedCartApiAvailable = false;
let simulatedCartMovePending = false;
let simulatedCartChoiceRequired = false;
let eligibleSimulatedCartQuantities: number[] = [];
let simulatedCartChoiceIdentity: string | null = null;

async function getJson(path: string, signal?: AbortSignal): Promise<unknown> {
  const response = await fetch(`${API_ORIGIN}${path}`, {
    method: "GET",
    mode: "cors",
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    headers: { Accept: "application/json" },
    signal,
  });
  if (!response.ok) throw new Error(`Local API request failed (${response.status}).`);
  return response.json() as Promise<unknown>;
}

function getProductHistory(product: Product, signal?: AbortSignal): Promise<PriceObservation[]> {
  const cached = productHistoryCache.get(product.product_code);
  if (cached) return Promise.resolve(cached);
  const pending = productHistoryRequests.get(product.product_code);
  if (pending) return pending;

  const request = getJson(
    `/api/products/${encodeURIComponent(product.product_code)}/history`,
    signal,
  )
    .then(payload => parseHistory(payload, product.product_code))
    .then(history => {
      productHistoryCache.set(product.product_code, history);
      return history;
    })
    .finally(() => productHistoryRequests.delete(product.product_code));
  productHistoryRequests.set(product.product_code, request);
  return request;
}

async function getWishlistJson(
  path: string,
  options: { method?: "GET" | "PUT" | "POST" | "DELETE"; body?: Record<string, unknown> } = {},
): Promise<unknown> {
  const method = options.method ?? "GET";
  const hasBody = options.body !== undefined;
  const response = await fetch(`${WISHLIST_API_ORIGIN}${path}`, {
    method,
    mode: "cors",
    credentials: "omit",
    cache: "no-store",
    redirect: "error",
    headers: hasBody
      ? { Accept: "application/json", "Content-Type": "application/json" }
      : { Accept: "application/json" },
    ...(hasBody ? { body: JSON.stringify(options.body) } : {}),
  });
  if (!response.ok) throw new Error(`Local wishlist API request failed (${response.status}).`);
  return response.json() as Promise<unknown>;
}

function latestPriceText(product: Product): string {
  const latest = product.latest_price;
  if (!latest) return "No listing observation";
  const amount = formatListingPrice(latest.current_price_minor, latest.currency);
  if (latest.current_price_minor === null) return amount;
  return `${amount} · ${listingBasisText(latest)}`;
}

function renderProductList(): void {
  productList.replaceChildren();
  const offersOnly = offersOnlyInput.checked;
  const visibleProducts = filterProducts(products, searchQuery, offersOnly);
  const hasQuery = searchQuery.trim().length > 0;
  productCount.textContent = hasQuery || offersOnly
    ? `${visibleProducts.length} of ${products.length} products${offersOnly ? " · offers only" : ""}`
    : `${products.length} ${products.length === 1 ? "product" : "products"} in snapshot`;

  if (!visibleProducts.length) {
    const item = document.createElement("li");
    item.className = "product-list-state";
    const message = hasQuery
      ? `No products match “${searchQuery}”. Try another name, product code, or store.`
      : offersOnly
        ? "No products are currently marked as offers."
        : "No products are present in the local snapshot.";
    item.append(textElement("p", "empty-message", message));
    productList.append(item);
    return;
  }

  for (const product of visibleProducts) {
    const item = document.createElement("li");
    item.className = "product-list-item";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "product-row";
    button.setAttribute("aria-pressed", String(activeProduct?.product_code === product.product_code));
    button.setAttribute("aria-label", `${product.name}, ${product.isOffer ? "offer, " : ""}latest observed listing: ${latestPriceText(product)}`);

    const monogram = textElement("span", "product-monogram", product.name.trim().slice(0, 2).toLocaleUpperCase());
    monogram.setAttribute("aria-hidden", "true");
    const nameAndCode = document.createElement("span");
    nameAndCode.className = "product-copy";
    nameAndCode.append(
      textElement("span", "product-name", product.name),
      textElement("span", "product-code", `Code ${product.product_code}`),
    );
    if (product.isOffer) nameAndCode.append(textElement("span", "product-offer-flag", "Offer"));
    button.append(monogram, nameAndCode, textElement("span", "product-row-price", latestPriceText(product)));

    const latest = product.latest_price;
    const observed = latest
      ? `Observed ${formatObservedAt(latest.observed_at)} · ${latest.source ?? "source unavailable"}`
      : "No captured listing yet";
    button.append(textElement("span", "product-row-observed", observed));
    button.addEventListener("click", () => selectProduct(product));
    item.append(button);
    productList.append(item);
  }
}

function listingBasisText(observation: PriceObservation): string {
  const matchingOptions = (observation.price_options ?? []).filter(option => {
    const totalMinor = Math.round(option.total_price * 100);
    return Number.isSafeInteger(totalMinor) && totalMinor === observation.current_price_minor;
  });
  if (!matchingOptions.length) return "Basis unknown / unnormalized";
  const quantities = [...new Set(matchingOptions.map(option => option.min_quantity))]
    .map(quantity => `${quantity} ${quantity === 1 ? "unit" : "units"}`);
  return `Offer total for minimum purchase ${quantities.join(" or ")} (not unit-normalized)`;
}

function renderPriceOptions(observation: PriceObservation | null): void {
  selectedOptions.replaceChildren();
  const options = observation?.price_options ?? [];
  if (!options.length) return;

  const heading = textElement("p", "price-options-title", "Observed monitor price options");
  const list = document.createElement("ul");
  list.className = "price-options-list";
  for (const option of options) {
    list.append(textElement("li", "price-option", formatPriceOption(option, observation?.currency ?? null, options)));
  }
  selectedOptions.append(heading, list);
}

function describeLatestListing(product: Product): void {
  const latest = product.latest_price;
  selectedTitle.textContent = product.name;
  selectedCode.textContent = `Product code ${product.product_code}`;
  renderPriceOptions(latest);
  if (!latest) {
    selectedPrice.textContent = "No listing observation";
    selectedObserved.textContent = "No captured listing is available for this product.";
    selectedRegular.textContent = "";
    return;
  }

  selectedPrice.textContent = formatListingPrice(latest.current_price_minor, latest.currency);
  selectedObserved.textContent = `Observed ${formatObservedAt(latest.observed_at)} · ${latest.source ?? "source unavailable"} · ${listingBasisText(latest)}`;
  selectedRegular.textContent = latest.regular_price_minor === null
    ? ""
    : `Regular listed price: ${formatListingPrice(latest.regular_price_minor, latest.currency)}`;
}

function svgElement<K extends keyof SVGElementTagNameMap>(
  tag: K,
  attributes: Record<string, string | number>,
): SVGElementTagNameMap[K] {
  const element = document.createElementNS(SVG_NS, tag);
  for (const [name, value] of Object.entries(attributes)) element.setAttribute(name, String(value));
  return element;
}

function chartMoney(priceMinor: number, currency: string | null): string {
  if (!currency) return (priceMinor / 100).toFixed(2);
  try {
    return new Intl.NumberFormat("en-CA", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(priceMinor / 100);
  } catch {
    return `${(priceMinor / 100).toFixed(2)} ${currency}`;
  }
}

function chartDate(timestamp: number): string {
  return new Intl.DateTimeFormat("en-CA", { month: "short", day: "numeric", timeZone: "UTC" }).format(timestamp);
}

const chartColors = ["#39867f", "#327aa5", "#8b6cab", "#b47138", "#5375a5", "#658b48", "#ad5e72"];

type ChartDisplay = {
  chart: SVGSVGElement;
  legend: HTMLUListElement;
  empty: HTMLParagraphElement;
  titleId: string;
  descriptionId: string;
  title: string;
  productKey: string | null;
  hiddenSeries: Set<string>;
};

const listingChartDisplay: ChartDisplay = {
  chart,
  legend: chartLegend,
  empty: chartEmpty,
  titleId: "chart-title",
  descriptionId: "chart-description",
  title: "Listing and offer totals with moving averages",
  productKey: null,
  hiddenSeries: new Set(),
};
const unitPriceChartDisplay: ChartDisplay = {
  chart: unitPriceChart,
  legend: unitPriceChartLegend,
  empty: unitPriceChartEmpty,
  titleId: "unit-price-chart-title",
  descriptionId: "unit-price-chart-description",
  title: "Normalized unit-basis price history",
  productKey: null,
  hiddenSeries: new Set(),
};

function showPriceChartMessage(display: ChartDisplay, message: string): void {
  display.chart.replaceChildren();
  display.legend.replaceChildren();
  setChartVisibility(display.chart, false);
  display.empty.textContent = message;
  display.empty.hidden = false;
}

function showChartMessage(message: string): void {
  showPriceChartMessage(listingChartDisplay, message);
  showPriceChartMessage(unitPriceChartDisplay, message);
}

function chartSeriesKey(item: ChartPriceSeries): string {
  return `${item.kind}:${item.label}`;
}

const chartRenderCallbacks = new WeakMap<SVGSVGElement, () => void>();
const chartResizeObservers = new WeakMap<SVGSVGElement, ResizeObserver>();

function observeChartSize(chart: SVGSVGElement): void {
  if (typeof ResizeObserver === "undefined" || chartResizeObservers.has(chart)) return;
  const observer = new ResizeObserver(() => chartRenderCallbacks.get(chart)?.());
  chartResizeObservers.set(chart, observer);
  observer.observe(chart);
}

function renderChartLegend(
  legend: HTMLUListElement,
  series: readonly ChartPriceSeries[],
  display: ChartDisplay,
  seriesNodes: ReadonlyMap<number, readonly SVGElement[]>,
): void {
  legend.replaceChildren();
  series.forEach((item, index) => {
    const entry = document.createElement("li");
    const seriesKey = chartSeriesKey(item);
    const isVisible = !display.hiddenSeries.has(seriesKey);
    const button = document.createElement("button");
    button.setAttribute("type", "button");
    button.className = "chart-legend-toggle";
    button.setAttribute("aria-label", `Toggle ${item.label}`);
    button.setAttribute("aria-pressed", String(isVisible));
    const swatch = textElement("span", "chart-legend-swatch", "");
    swatch.setAttribute("aria-hidden", "true");
    swatch.style.backgroundColor = chartColors[index % chartColors.length];
    const label = textElement("span", "chart-legend-label", item.label);
    button.append(swatch, label);
    button.addEventListener("click", () => {
      const showSeries = button.getAttribute("aria-pressed") !== "true";
      if (showSeries) display.hiddenSeries.delete(seriesKey);
      else display.hiddenSeries.add(seriesKey);
      button.setAttribute("aria-pressed", String(showSeries));
      for (const node of seriesNodes.get(index) ?? []) {
        if (showSeries) node.removeAttribute("hidden");
        else node.setAttribute("hidden", "");
      }
    });
    entry.append(button);
    legend.append(entry);
  });
}

function renderPriceChart(
  product: Product,
  historyLength: number,
  series: readonly ChartPriceSeries[],
  display: ChartDisplay,
  noDataMessage: string,
): void {
  chartRenderCallbacks.set(display.chart, () => renderPriceChart(product, historyLength, series, display, noDataMessage));
  const points = series.flatMap(item => item.segments.flat());
  if (!points.length) {
    showPriceChartMessage(display, historyLength ? noDataMessage : "No price observations are recorded for this product.");
    return;
  }

  const currencies = new Set(points.map(point => point.currency ?? ""));
  if (currencies.size > 1) {
    showPriceChartMessage(display, "This history contains different currencies; it is not shown on one shared price axis.");
    return;
  }

  const currency = points[0].currency;
  const timestamps = points.map(point => point.timestamp);
  const prices = points.map(point => point.priceMinor);
  const firstTime = Math.min(...timestamps);
  const lastTime = Math.max(...timestamps);
  const lowest = Math.min(...prices);
  const highest = Math.max(...prices);
  const padding = Math.max((highest - lowest) * 0.15, 50);
  const minPrice = Math.max(0, lowest - padding);
  let maxPrice = highest + padding;
  if (maxPrice <= minPrice) maxPrice = minPrice + 100;

  display.chart.replaceChildren();
  setChartVisibility(display.chart, true);
  observeChartSize(display.chart);
  const { width: renderedWidth, height: renderedHeight } = display.chart.getBoundingClientRect();
  const viewBoxHeight = 240;
  const viewBoxWidth = renderedWidth > 0 && renderedHeight > 0
    ? renderedWidth * viewBoxHeight / renderedHeight
    : 760;
  display.chart.setAttribute("viewBox", `0 0 ${viewBoxWidth} ${viewBoxHeight}`);

  const left = 64;
  const right = Math.max(left + 1, viewBoxWidth - 8);
  const top = 16;
  const bottom = 190;
  const x = (timestamp: number): number => firstTime === lastTime
    ? (left + right) / 2
    : left + (timestamp - firstTime) / (lastTime - firstTime) * (right - left);
  const y = (priceMinor: number): number => bottom - (priceMinor - minPrice) / (maxPrice - minPrice) * (bottom - top);
  const latestPoint = series.find(item => item.kind === "listing")?.segments.flat().at(-1);

  display.chart.setAttribute("aria-label", `${product.name} · ${display.title}`);
  const title = svgElement("title", { id: display.titleId });
  title.textContent = `${product.name} · ${display.title}`;
  const description = svgElement("desc", { id: display.descriptionId });
  description.textContent = `${points.length} price points are plotted across ${series.map(item => item.label).join(", ")}. Use the series controls below the chart to show or hide each line and its markers.`;
  display.chart.append(title, description);

  for (let tick = 0; tick <= 4; tick++) {
    const value = maxPrice - (maxPrice - minPrice) * tick / 4;
    const yy = top + (bottom - top) * tick / 4;
    display.chart.append(
      svgElement("line", { class: "chart-grid", x1: left, y1: yy, x2: right, y2: yy }),
      Object.assign(svgElement("text", { class: "chart-label", x: left - 8, y: yy + 3, "text-anchor": "end" }), {
        textContent: chartMoney(Math.round(value), currency),
      }),
    );
  }
  display.chart.append(svgElement("line", { class: "chart-axis", x1: left, y1: bottom, x2: right, y2: bottom }));

  const firstLabel = svgElement("text", { class: "chart-label", x: left, y: 218, "text-anchor": "start" });
  firstLabel.textContent = chartDate(firstTime);
  display.chart.append(firstLabel);
  if (lastTime !== firstTime) {
    const lastLabel = svgElement("text", { class: "chart-label", x: right, y: 218, "text-anchor": "end" });
    lastLabel.textContent = chartDate(lastTime);
    display.chart.append(lastLabel);
  }

  const seriesNodes = new Map<number, SVGElement[]>();
  series.forEach((item, seriesIndex) => {
    const color = chartColors[seriesIndex % chartColors.length];
    const seriesKey = chartSeriesKey(item);
    const isVisible = !display.hiddenSeries.has(seriesKey);
    const nodes: SVGElement[] = [];
    for (const segment of item.segments) {
      if (segment.length < 2) continue;
      const path = segment.map((point, index) => `${index === 0 ? "M" : "L"}${x(point.timestamp).toFixed(2)} ${y(point.priceMinor).toFixed(2)}`).join(" ");
      const isAverage = item.kind === "moving-average-7" || item.kind === "moving-average-14";
      const line = svgElement("path", {
        class: isAverage ? "chart-line chart-line-average" : "chart-line",
        d: path,
        "data-series-index": seriesIndex,
      });
      line.style.stroke = color;
      if (isAverage) line.style.opacity = "0.72";
      if (item.kind === "offer-total" || item.kind === "option-total") line.setAttribute("stroke-dasharray", "5 4");
      if (isAverage) line.setAttribute("stroke-dasharray", "3 3");
      if (!isVisible) line.setAttribute("hidden", "");
      nodes.push(line);
      display.chart.append(line);
    }
    for (const point of item.segments.flat()) {
      const isLatestListing = item.kind === "listing" && point === latestPoint;
      const circle = svgElement("circle", {
        class: isLatestListing ? "chart-point latest" : "chart-point",
        cx: x(point.timestamp),
        cy: y(point.priceMinor),
        r: isLatestListing ? 4.5 : 3.2,
        "data-series-index": seriesIndex,
        "data-observed-day": new Date(point.timestamp).toISOString().slice(0, 10),
        "data-observed-at": point.observedAt,
      });
      circle.style.stroke = isLatestListing ? "#fff" : color;
      if (!isVisible) circle.setAttribute("hidden", "");
      const tooltip = svgElement("title", {});
      tooltip.textContent = `${item.label} · Date: ${formatObservedAt(point.observedAt)} · Amount: ${formatListingPrice(point.priceMinor, point.currency)}`;
      circle.append(tooltip);
      nodes.push(circle);
      display.chart.append(circle);
    }
    seriesNodes.set(seriesIndex, nodes);
  });
  renderChartLegend(display.legend, series, display, seriesNodes);

  display.empty.textContent = "";
  display.empty.hidden = true;
}

function renderChart(product: Product, history: readonly PriceObservation[]): void {
  const productKey = `${product.store ?? ""}:${product.product_code}`;
  for (const display of [listingChartDisplay, unitPriceChartDisplay]) {
    if (display.productKey !== productKey) {
      display.productKey = productKey;
      display.hiddenSeries.clear();
    }
  }
  const series = buildChartPriceSeries(history);
  renderPriceChart(
    product,
    history.length,
    series.filter(item => item.kind !== "explicit-unit-basis"),
    listingChartDisplay,
    "No captured listing prices, offer prices, or moving averages are available to plot.",
  );
  renderPriceChart(
    product,
    history.length,
    series.filter(item => item.kind === "explicit-unit-basis"),
    unitPriceChartDisplay,
    "No explicit normalized unit-basis prices are available to plot.",
  );
}

function renderHistory(product: Product, history: PriceObservation[]): void {
  const dailyHistory = deduplicateObservationsByUtcDay(history);
  historyCount.textContent = `${dailyHistory.length} ${dailyHistory.length === 1 ? "observation" : "observations"}`;
  renderChart(product, dailyHistory);
  observationList.replaceChildren();

  if (!dailyHistory.length) {
    observationList.append(textElement("p", "empty-message", "No observations are recorded for this product."));
    return;
  }

  for (const observation of dailyHistory.slice(-10).reverse()) {
    const row = document.createElement("div");
    row.className = "observation-row";
    const meta = document.createElement("div");
    meta.append(
      textElement("div", "observation-date", formatObservedAt(observation.observed_at)),
      textElement("div", "observation-source", observation.source ?? "Source unavailable"),
    );
    row.append(meta, textElement("div", "observation-value", formatListingPrice(
      observation.current_price_minor,
      observation.currency,
    )));
    if (observation.regular_price_minor !== null) {
      row.append(textElement(
        "div",
        "observation-regular",
        `Regular listed price: ${formatListingPrice(observation.regular_price_minor, observation.currency)}`,
      ));
    }
    if ((observation.price_options ?? []).length) {
      row.append(textElement(
        "div",
        "observation-options",
        (observation.price_options ?? []).map(option => formatPriceOption(
          option,
          observation.currency,
          observation.price_options ?? [],
        )).join("; "),
      ));
    } else {
      row.append(textElement("div", "observation-options", "Basis unknown / unnormalized"));
    }
    observationList.append(row);
  }
}

function ruleLabel(method: WishlistRuleData["method"]): string {
  if (method === "target_total") return "Target offer total";
  if (method === "savings") return "Savings";
  return "90-day history drop";
}

function completeRuleSet(rules: WishlistRuleData[]): WishlistRuleData[] {
  const fallback = defaultRuleSet();
  return fallback.map(defaultRule => {
    const saved = rules.find(rule => rule.method === defaultRule.method);
    return saved ? { ...saved } : { ...defaultRule, enabled: false };
  });
}

function parseMoneyInput(value: string): number | null {
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(value.trim());
  if (!match) return null;
  const whole = Number(match[1]);
  const fraction = Number((match[2] ?? "").padEnd(2, "0"));
  const minor = whole * 100 + fraction;
  return Number.isSafeInteger(minor) ? minor : null;
}

function parsePercentInput(value: string): string | null {
  const trimmed = value.trim();
  if (!/^(?:\d+)(?:\.\d+)?$/.test(trimmed) || !Number.isFinite(Number(trimmed))) return null;
  return trimmed;
}

function moneyInputValue(minor: number | null): string {
  return minor === null ? "0.00" : (minor / 100).toFixed(2);
}

function populateWishlistEditor(item: WishlistEntryData | null, rules: WishlistRuleData[]): void {
  desiredQuantityInput.value = String(item?.desired_quantity ?? 1);
  addNowInput.checked = item?.mode === "add_now";
  whenConvenientInput.checked = item?.mode !== "add_now";
  const completeRules = completeRuleSet(rules);
  const targetTotal = completeRules.find(rule => rule.method === "target_total")!;
  const savings = completeRules.find(rule => rule.method === "savings")!;
  const historyDrop = completeRules.find(rule => rule.method === "history_drop")!;
  targetTotalEnabledInput.checked = targetTotal.enabled;
  targetTotalInput.value = moneyInputValue(targetTotal.threshold_minor);
  targetCurrencyInput.value = targetTotal.currency ?? "CAD";
  savingsEnabledInput.checked = savings.enabled;
  savingsInput.value = savings.threshold_percent ?? "15";
  historyDropEnabledInput.checked = historyDrop.enabled;
  historyDropInput.value = historyDrop.threshold_percent ?? "8";
  quantityUnit.textContent = item
    ? `Minimum desired units saved to the wishlist: ${item.desired_quantity} · offer quantity is derived separately.`
    : "Minimum desired units are saved to the wishlist; offer quantity is derived separately.";
  renderOfferPreview();
}

function readWishlistRules(): WishlistRuleData[] {
  const targetThreshold = parseMoneyInput(targetTotalInput.value);
  const targetCurrency = targetCurrencyInput.value.trim();
  const savingsThreshold = parsePercentInput(savingsInput.value);
  const historyThreshold = parsePercentInput(historyDropInput.value);
  if (targetThreshold === null || !/^[A-Z]{3}$/.test(targetCurrency)
    || savingsThreshold === null || historyThreshold === null) {
    throw new Error("Enter valid rule thresholds and a three-letter uppercase target currency.");
  }
  return [
    {
      method: "target_total",
      threshold_minor: targetThreshold,
      currency: targetCurrency,
      threshold_percent: null,
      enabled: targetTotalEnabledInput.checked,
    },
    {
      method: "savings",
      threshold_minor: null,
      currency: null,
      threshold_percent: savingsThreshold,
      enabled: savingsEnabledInput.checked,
    },
    {
      method: "history_drop",
      threshold_minor: null,
      currency: null,
      threshold_percent: historyThreshold,
      enabled: historyDropEnabledInput.checked,
    },
  ];
}

function selectedWishlistItem(product: Product): WishlistEntryData | null {
  return wishlistItems.find(item => item.store === STORE_KEY && item.product_code === product.product_code) ?? null;
}

function observationDescription(observationId: number | null, observedAt?: string): string {
  if (observationId === null) return "No newest monitor observation is available.";
  return `monitor observation #${observationId}${observedAt ? ` · ${formatObservedAt(observedAt)} (${observedAt})` : ""}`;
}

function describeOffer(offer: WishlistOfferData): string {
  return `minimum ${offer.minimum_quantity}, intended ${offer.intended_quantity}; offer total ${formatListingPrice(offer.offer_total_minor, offer.currency)} for ${offer.offer_total_quantity}; baseline ${formatListingPrice(offer.single_unit_baseline_minor, offer.currency)} per unit`;
}

function renderOfferBatches(item: WishlistEntryData | null): void {
  currentOfferEvidence.replaceChildren();
  historicalOfferEvidence.replaceChildren();
  const currentObservationId = item?.current_observation_id ?? null;
  const latestObservedAt = activeLatestObservation?.observed_at;
  const currentBatch = item?.offer_batches.find(batch =>
    batch.is_current
    && batch.observation_id === currentObservationId
    && batch.batch_id === item.current_offer_batch_id,
  );
  if (!item || !currentBatch) {
    const label = textElement("strong", "", currentObservationId === null
      ? "No current offer evidence for the newest monitor observation."
      : "No current offer evidence for the newest observation.");
    currentOfferEvidence.append(label);
    if (currentObservationId !== null) {
      currentOfferEvidence.append(textElement(
        "p",
        "",
        `Target-total and savings rules cannot use a historical batch for ${observationDescription(currentObservationId, latestObservedAt)}.`,
      ));
    }
  } else {
    currentOfferEvidence.append(
      textElement("strong", "", "Current batch · linked to newest observation"),
      textElement("p", "", `Current evidence · batch ${currentBatch.batch_id} · ${observationDescription(currentBatch.observation_id, latestObservedAt)}`),
    );
    for (const offer of currentBatch.offers) {
      currentOfferEvidence.append(textElement("p", "", describeOffer(offer)));
    }
  }

  const historical = item?.offer_batches.filter(batch => !batch.is_current) ?? [];
  for (const batch of historical) {
    const row = document.createElement("div");
    row.className = "batch-row";
    const head = document.createElement("div");
    head.className = "batch-row-head";
    head.append(
      textElement("strong", "", `Historical batch ${batch.batch_id} · observation #${batch.observation_id} · recorded ${formatObservedAt(batch.recorded_at)}`),
      textElement("span", "batch-history", "Historical · not current"),
    );
    row.append(head);
    for (const offer of batch.offers) row.append(textElement("p", "", describeOffer(offer)));
    historicalOfferEvidence.append(row);
  }
  if (!historical.length) {
    historicalOfferEvidence.append(textElement("p", "offer-footnote", "No historical offer batches are recorded for this exact store/product."));
  }
}

function describeMatch(match: WishlistRuleMatchData): string {
  const details = match.details;
  const currency = typeof details.currency === "string" ? details.currency : match.rule.currency;
  const offerTotal = details.offer_total_minor;
  const intendedQuantity = details.intended_quantity;
  if (typeof offerTotal === "number" && typeof currency === "string") {
    const quantity = typeof intendedQuantity === "number" ? ` for ${intendedQuantity} units` : "";
    return `${formatListingPrice(offerTotal, currency)}${quantity} · ${observationDescription(match.observation_id, match.observed_at)}.`;
  }
  const prior = details.prior_price_minor;
  const current = details.current_price_minor;
  if (typeof prior === "number" && typeof current === "number" && typeof currency === "string") {
    return `${formatListingPrice(prior, currency)} to ${formatListingPrice(current, currency)} · ${observationDescription(match.observation_id, match.observed_at)}.`;
  }
  return observationDescription(match.observation_id, match.observed_at);
}

function renderRuleEvidence(item: WishlistEntryData | null): void {
  wishlistEvidence.replaceChildren();
  const matches = item?.readiness.matching_rules ?? [];
  for (const match of matches) {
    const row = document.createElement("li");
    row.append(
      textElement("strong", "", `${ruleLabel(match.rule.method)} matched: `),
      textElement("span", "", describeMatch(match)),
    );
    wishlistEvidence.append(row);
  }
  if (item?.mode === "when_convenient" && !matches.length) {
    const enabledRules = item.rules.filter(rule => rule.enabled);
    const message = enabledRules.length
      ? `No current rule matched ${observationDescription(item.current_observation_id, activeLatestObservation?.observed_at)}.`
      : "When in a deal has no enabled rule; it stays waiting.";
    wishlistEvidence.append(textElement("li", "", message));
  }
}

function parseSimulatedCartItem(value: unknown): SimulatedCartItemData {
  if (!isRecord(value)
    || typeof value.store !== "string"
    || typeof value.product_code !== "string"
    || !Number.isSafeInteger(value.desired_quantity)
    || (value.desired_quantity as number) < 1
    || !Number.isSafeInteger(value.effective_quantity)
    || (value.effective_quantity as number) < 1) {
    throw new Error("The local simulated-cart API returned an invalid item.");
  }
  return {
    store: value.store,
    product_code: value.product_code,
    desired_quantity: value.desired_quantity as number,
    effective_quantity: value.effective_quantity as number,
  };
}

function parseSimulatedCartItems(payload: unknown): SimulatedCartItemData[] {
  if (!isRecord(payload) || !Array.isArray(payload.items)) {
    throw new Error("The local simulated-cart API returned an invalid item list.");
  }
  return payload.items.map(parseSimulatedCartItem);
}

function clearSimulatedCartQuantityChoice(): void {
  simulatedCartChoiceRequired = false;
  eligibleSimulatedCartQuantities = [];
  simulatedCartChoiceIdentity = null;
  simulatedCartQuantity.replaceChildren(textElement("option", "", "Choose a quantity"));
  simulatedCartQuantity.value = "";
}

function renderSimulatedCart(item: WishlistEntryData | null = activeWishlistItem): void {
  simulatedCartItemsElement.replaceChildren();
  if (!simulatedCartApiAvailable) {
    simulatedCartStatus.textContent = "Local simulated cart is unavailable.";
  } else if (!simulatedCartItems.length) {
    simulatedCartStatus.textContent = "No items are currently in the local simulated cart.";
    simulatedCartItemsElement.append(textElement("li", "", "No simulated-cart items saved locally."));
  } else {
    simulatedCartStatus.textContent = `${simulatedCartItems.length} item${simulatedCartItems.length === 1 ? "" : "s"} saved locally.`;
    for (const cartItem of simulatedCartItems) {
      const row = document.createElement("li");
      row.textContent = `${cartItem.store} / ${cartItem.product_code} · desired quantity: ${cartItem.desired_quantity} · effective quantity: ${cartItem.effective_quantity}`;
      simulatedCartItemsElement.append(row);
    }
  }
  const ready = item !== null
    && activeProduct !== null
    && item.store === STORE_KEY
    && item.product_code === activeProduct.product_code
    && item.readiness.ready;
  const identity = ready && item ? `${item.store}\u0000${item.product_code}` : null;
  if (simulatedCartChoiceIdentity !== null && simulatedCartChoiceIdentity !== identity) {
    clearSimulatedCartQuantityChoice();
  }
  simulatedCartQuantityChoice.hidden = !simulatedCartApiAvailable || !ready || !simulatedCartChoiceRequired;
  simulatedCartMoveButton.hidden = !simulatedCartApiAvailable || !ready;
  const selectedQuantity = Number(simulatedCartQuantity.value);
  simulatedCartMoveButton.disabled = simulatedCartMovePending
    || (simulatedCartChoiceRequired && !eligibleSimulatedCartQuantities.includes(selectedQuantity));
}

async function moveReadyItemToSimulatedCart(): Promise<void> {
  if (!simulatedCartApiAvailable || !activeProduct || !activeWishlistItem
    || !activeWishlistItem.readiness.ready || simulatedCartMovePending) return;

  const savedItem = activeWishlistItem;
  const requestBody: Record<string, unknown> = {};
  if (simulatedCartChoiceRequired) {
    const effectiveQuantity = Number(simulatedCartQuantity.value);
    if (!eligibleSimulatedCartQuantities.includes(effectiveQuantity)) return;
    requestBody.effective_quantity = effectiveQuantity;
  }
  simulatedCartError.hidden = true;
  simulatedCartMovePending = true;
  simulatedCartStatus.textContent = "Saving this item to the local simulated cart…";
  renderSimulatedCart(savedItem);
  try {
    const path = `/api/wishlist/${encodeURIComponent(savedItem.store)}/${encodeURIComponent(savedItem.product_code)}/simulated-cart`;
    const response = await fetch(`${WISHLIST_API_ORIGIN}${path}`, {
      method: "POST",
      mode: "cors",
      credentials: "omit",
      cache: "no-store",
      redirect: "error",
      headers: { Accept: "application/json", "Content-Type": "application/json" },
      body: JSON.stringify(requestBody),
    });
    const payload = await response.json() as unknown;
    if (response.status === 409 && isRecord(payload) && payload.error === "quantity_choice_required") {
      const choices = payload.eligible_quantities;
      if (!Array.isArray(choices) || choices.length < 2
        || choices.some(quantity => !Number.isSafeInteger(quantity) || (quantity as number) < 1)
        || new Set(choices).size !== choices.length) {
        throw new Error("The local API returned invalid effective quantity choices.");
      }
      eligibleSimulatedCartQuantities = choices as number[];
      simulatedCartChoiceRequired = true;
      simulatedCartChoiceIdentity = `${savedItem.store}\u0000${savedItem.product_code}`;
      simulatedCartQuantity.replaceChildren(textElement("option", "", "Choose a quantity"));
      for (const quantity of eligibleSimulatedCartQuantities) {
        const option = document.createElement("option");
        option.value = String(quantity);
        option.textContent = `${quantity} ${quantity === 1 ? "unit" : "units"}`;
        simulatedCartQuantity.append(option);
      }
      simulatedCartQuantity.value = "";
      simulatedCartStatus.textContent = "Matching offers imply different effective quantities. Choose one before local persistence.";
      renderSimulatedCart(savedItem);
      return;
    }
    if (!response.ok) throw new Error(`Local API request failed (${response.status}).`);
    if (!isRecord(payload) || !isRecord(payload.item)) {
      throw new Error("The local simulated-cart API did not confirm the move.");
    }
    const movedItem = parseSimulatedCartItem(payload.item);
    if (movedItem.store !== savedItem.store || movedItem.product_code !== savedItem.product_code) {
      throw new Error("The local simulated-cart API confirmed a different item.");
    }

    clearSimulatedCartQuantityChoice();
    simulatedCartItems = [
      ...simulatedCartItems.filter(cartItem =>
        !(cartItem.store === movedItem.store && cartItem.product_code === movedItem.product_code)),
      movedItem,
    ];
    wishlistItems = wishlistItems.filter(wishlistItem =>
      !(wishlistItem.store === movedItem.store && wishlistItem.product_code === movedItem.product_code),
    );
    activeWishlistItem = null;
    isWishlistEditing = false;
    renderWishlist(null);
    simulatedCartStatus.textContent = "Move confirmed in the local simulated cart.";
  } catch (error) {
    simulatedCartError.textContent = `Local simulated-cart move not confirmed. Refresh both local lists before retrying${error instanceof Error ? ` (${error.message})` : ""}.`;
    simulatedCartError.hidden = false;
  } finally {
    simulatedCartMovePending = false;
    renderSimulatedCart(activeWishlistItem);
  }
}

function renderWishlist(item: WishlistEntryData | null = activeWishlistItem): void {
  renderSimulatedCart(item);
  wishlistStoreKey.textContent = STORE_KEY;
  wishlistProductCode.textContent = activeProduct?.product_code ?? "—";
  const isFavorite = activeProduct?.sources.includes("favorites") ?? false;
  monitorFavorite.textContent = isFavorite
    ? "Present · monitor favorite (read-only)"
    : "Not present · monitor membership is read-only";
  wishlistWriteError.hidden = true;
  if (!activeProduct) {
    wishlistReadiness.className = "readiness-waiting";
    wishlistReadiness.textContent = "Select a product";
    wishlistMembership.textContent = "Not selected";
    wishlistAddButton.hidden = true;
    wishlistEditButton.hidden = true;
    wishlistRemoveButton.hidden = true;
    wishlistForm.hidden = true;
    offerForm.hidden = true;
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
    currentOfferEvidence.textContent = "Select a product to review offer evidence.";
    historicalOfferEvidence.replaceChildren();
    wishlistEvidence.replaceChildren();
    return;
  }
  if (!wishlistApiAvailable) {
    wishlistReadiness.className = "readiness-waiting";
    wishlistReadiness.textContent = "Wishlist API unavailable";
    wishlistMembership.textContent = "Local wishlist could not be loaded";
    wishlistSummary.textContent = "Start the local wishlist API at 127.0.0.1:8766. Monitor data remains read-only.";
    wishlistAddButton.hidden = true;
    wishlistEditButton.hidden = true;
    wishlistRemoveButton.hidden = true;
    wishlistForm.hidden = true;
    offerForm.hidden = true;
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
    wishlistEvidence.replaceChildren();
    return;
  }

  activeWishlistItem = item;
  if (!item && confirmedWishlistIntent
    && confirmedWishlistIntent.store === STORE_KEY
    && confirmedWishlistIntent.product_code === activeProduct.product_code) {
    const saved = confirmedWishlistIntent;
    wishlistApiStatus.textContent = "Wishlist save confirmed · readiness and offer evidence need refresh.";
    wishlistReadiness.className = "readiness-waiting";
    wishlistReadiness.textContent = "Readiness needs refresh";
    wishlistMembership.textContent = `Saved locally · minimum quantity to buy ${saved.desired_quantity}`;
    wishlistSummary.textContent = `Wishlist save confirmed for ${saved.store} / ${saved.product_code} as ${saved.mode === "add_now" ? "Next order" : "When in a deal"}. Refresh this product before reviewing readiness or changing the item.`;
    wishlistAddButton.hidden = true;
    wishlistEditButton.hidden = true;
    wishlistRemoveButton.hidden = true;
    wishlistForm.hidden = true;
    offerForm.hidden = true;
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
    wishlistEvidence.replaceChildren(textElement("li", "", "Rule evidence and readiness need refresh; no ready or waiting result is available."));
    currentOfferEvidence.replaceChildren(textElement("strong", "", "Offer evidence needs refresh."));
    historicalOfferEvidence.replaceChildren(textElement("p", "offer-footnote", "Current and historical offer status need refresh."));
    return;
  }
  if (item && confirmedOfferBatch
    && confirmedOfferBatch.store === item.store
    && confirmedOfferBatch.product_code === item.product_code) {
    wishlistApiStatus.textContent = "Offer batch confirmed · readiness and current/historical status need refresh.";
    wishlistReadiness.className = "readiness-waiting";
    wishlistReadiness.textContent = "Readiness needs refresh";
    wishlistMembership.textContent = `Saved locally · minimum quantity to buy ${item.desired_quantity}`;
    wishlistSummary.textContent = `Offer batch #${confirmedOfferBatch.batch_id} is saved for ${item.store} / ${item.product_code} against observation #${confirmedOfferBatch.observation_id}. Refresh before reviewing readiness or submitting another offer.`;
    wishlistAddButton.hidden = true;
    wishlistEditButton.hidden = true;
    wishlistRemoveButton.hidden = true;
    wishlistForm.hidden = true;
    offerForm.hidden = true;
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
    wishlistEvidence.replaceChildren(textElement("li", "", "Rule evidence and readiness need refresh; no ready or waiting result is available."));
    currentOfferEvidence.replaceChildren(
      textElement("strong", "", `Offer batch #${confirmedOfferBatch.batch_id} confirmed`),
      textElement("p", "", `Saved for ${confirmedOfferBatch.store} / ${confirmedOfferBatch.product_code} against observation #${confirmedOfferBatch.observation_id}. Whether it is current or historical and its readiness impact need refresh. Do not submit this offer again before refreshing.`),
    );
    historicalOfferEvidence.replaceChildren(textElement("p", "offer-footnote", "Current and historical batch status needs refresh."));
    return;
  }
  wishlistAddButton.hidden = item !== null || isWishlistEditing;
  wishlistEditButton.hidden = item === null || isWishlistEditing;
  wishlistRemoveButton.hidden = item === null || isWishlistEditing;
  wishlistForm.hidden = !isWishlistEditing;
  offerForm.hidden = item === null;
  wishlistReadiness.className = item?.readiness.ready ? "readiness-ready" : "readiness-waiting";
  if (!item) {
    wishlistReadiness.textContent = isWishlistEditing ? "New local wishlist item" : "Not on wishlist";
    wishlistMembership.textContent = "Not saved locally";
    wishlistSummary.textContent = "Add an explicit local wishlist item. Monitor favorites are separate and unchanged.";
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
    wishlistEvidence.replaceChildren();
    renderOfferBatches(null);
    return;
  }

  const matchCount = item.readiness.matching_rules.length;
  wishlistReadiness.textContent = item.mode === "add_now"
    ? "Ready · Next order"
    : item.readiness.ready
      ? `Ready · When in a deal · ${matchCount} current matching rule${matchCount === 1 ? "" : "s"}`
      : "Waiting · When in a deal · no current rule matched";
  wishlistMembership.textContent = `Saved locally · minimum quantity to buy ${item.desired_quantity}`;
  wishlistSummary.textContent = item.mode === "add_now"
    ? `Next order is ready immediately and does not move automatically to the simulated cart; a separate manual action is required. Minimum quantity to buy: ${item.desired_quantity}.`
    : `When in a deal waits for any current matching rule, including a qualifying history drop. Minimum quantity to buy: ${item.desired_quantity}. The three rules are evaluated independently with OR semantics.`;
  if (item.mode === "add_now") {
    wishlistAlert.hidden = false;
    wishlistAlert.textContent = `Local ready alert · Next order is immediately ready for ${observationDescription(item.current_observation_id, activeLatestObservation?.observed_at)}; no rule match is required and it does not move automatically to the simulated cart.`;
  } else if (matchCount) {
    wishlistAlert.hidden = false;
    wishlistAlert.textContent = `Local ready alert · matched ${item.readiness.matching_rules.map(match => ruleLabel(match.rule.method)).join(", ")} for ${observationDescription(item.readiness.matching_rules[0].observation_id, item.readiness.matching_rules[0].observed_at)}.`;
  } else {
    wishlistAlert.hidden = true;
    wishlistAlert.textContent = "";
  }
  renderRuleEvidence(item);
  renderOfferBatches(item);
  if (isWishlistEditing) populateWishlistEditor(item, item.rules);
  else {
    desiredQuantityInput.value = String(item.desired_quantity);
    const minimum = Number(offerMinimumInput.value);
    const intended = Number.isSafeInteger(minimum) && minimum > 0
      ? Math.ceil(item.desired_quantity / minimum) * minimum
      : item.desired_quantity;
    offerPreview.textContent = `Before save · intended quantity: ${intended} · ceil(${item.desired_quantity} desired ÷ ${minimum || 1} minimum) × ${minimum || 1} = ${intended}.`;
  }
}

async function loadSimulatedCartSnapshot(): Promise<void> {
  try {
    simulatedCartItems = parseSimulatedCartItems(await getWishlistJson("/api/simulated-cart"));
    simulatedCartApiAvailable = true;
  } catch {
    simulatedCartApiAvailable = false;
    simulatedCartStatus.textContent = "Local simulated cart unavailable · start the local wishlist API and reload.";
  }
  renderSimulatedCart();
}

async function loadWishlistSnapshot(): Promise<void> {
  try {
    wishlistItems = parseWishlistItems(await getWishlistJson("/api/wishlist"));
    wishlistApiAvailable = true;
    wishlistApiStatus.textContent = "Local wishlist API connected · wishlist writes stay separate from monitor data.";
  } catch {
    wishlistApiAvailable = false;
    wishlistApiStatus.textContent = "Local wishlist API unavailable · start make wishlist-api and reload.";
  }
  await loadSimulatedCartSnapshot();
  renderWishlist(null);
}

simulatedCartMoveButton.addEventListener("click", () => {
  void moveReadyItemToSimulatedCart();
});
simulatedCartQuantity.addEventListener("change", () => {
  renderSimulatedCart(activeWishlistItem);
});

async function restoreRulesFor(product: Product, requestVersion: number): Promise<void> {
  const existing = selectedWishlistItem(product);
  if (existing) {
    if (requestVersion !== selectionVersion) return;
    activeWishlistItem = existing;
    selectedRuleDefaults = completeRuleSet(existing.rules);
    isWishlistEditing = false;
    renderWishlist(existing);
    return;
  }
  activeWishlistItem = null;
  isWishlistEditing = false;
  if (!wishlistApiAvailable) {
    renderWishlist(null);
    return;
  }
  try {
    const path = `/api/wishlist/${encodeURIComponent(STORE_KEY)}/${encodeURIComponent(product.product_code)}/rules`;
    const savedDefaults = parseRuleSet(await getWishlistJson(path));
    if (requestVersion !== selectionVersion) return;
    selectedRuleDefaults = savedDefaults === null ? defaultRuleSet() : completeRuleSet(savedDefaults);
    renderWishlist(null);
  } catch {
    if (requestVersion !== selectionVersion) return;
    wishlistApiAvailable = false;
    wishlistApiStatus.textContent = "Local wishlist API unavailable while loading saved rule defaults.";
    renderWishlist(null);
  }
}

function setWishlistPending(pending: boolean): void {
  wishlistWritePending = pending;
  wishlistSaveButton.disabled = pending;
  wishlistRemoveButton.disabled = pending;
  offerSaveButton.disabled = pending;
}

function showWishlistWriteError(message: string): void {
  wishlistWriteError.textContent = message;
  wishlistWriteError.hidden = false;
}

async function refreshWishlistAfterWrite(): Promise<void> {
  wishlistItems = parseWishlistItems(await getWishlistJson("/api/wishlist"));
  confirmedWishlistIntent = null;
  confirmedOfferBatch = null;
  activeWishlistItem = activeProduct ? selectedWishlistItem(activeProduct) : null;
  renderWishlist(activeWishlistItem);
}

async function saveWishlistItem(): Promise<void> {
  if (!activeProduct || !wishlistApiAvailable || wishlistWritePending) return;
  wishlistWriteError.hidden = true;
  let confirmedIntent: WishlistIntentData | null = null;
  try {
    const desiredQuantity = Number(desiredQuantityInput.value);
    if (!Number.isSafeInteger(desiredQuantity) || desiredQuantity < 1) {
      throw new Error("Desired quantity must be a positive whole number.");
    }
    const rules = readWishlistRules();
    const mode = addNowInput.checked ? "add_now" : "when_convenient";
    setWishlistPending(true);
    const result = await getWishlistJson("/api/wishlist", {
      method: "PUT",
      body: {
        store: STORE_KEY,
        product_code: activeProduct.product_code,
        desired_quantity: desiredQuantity,
        mode,
        rules,
      },
    });
    if (!isRecord(result) || !isRecord(result.item)) {
      throw new Error("The local wishlist API did not confirm this exact item.");
    }
    confirmedIntent = parseWishlistIntent(result.item);
    if (confirmedIntent.store !== STORE_KEY || confirmedIntent.product_code !== activeProduct.product_code) {
      confirmedIntent = null;
      throw new Error("The local wishlist API did not confirm this exact item.");
    }
    const savedProductCode = activeProduct.product_code;
    wishlistItems = parseWishlistItems(await getWishlistJson("/api/wishlist"));
    activeWishlistItem = wishlistItems.find(item =>
      item.store === STORE_KEY && item.product_code === savedProductCode,
    ) ?? null;
    if (!activeWishlistItem) throw new Error("The local wishlist API saved the item but did not return it in the refreshed list.");
    confirmedWishlistIntent = null;
    confirmedOfferBatch = null;
    selectedRuleDefaults = completeRuleSet(activeWishlistItem.rules);
    isWishlistEditing = false;
    renderWishlist(activeWishlistItem);
  } catch (error) {
    if (confirmedIntent) {
      confirmedWishlistIntent = confirmedIntent;
      confirmedOfferBatch = null;
      activeWishlistItem = null;
      isWishlistEditing = false;
      renderWishlist(null);
      showWishlistWriteError(`Wishlist save confirmed for ${confirmedIntent.store} / ${confirmedIntent.product_code}; readiness and offer evidence need refresh. Select this product again before further changes.`);
    } else {
      showWishlistWriteError(error instanceof Error ? `Wishlist save failed: ${error.message}` : "Wishlist save failed.");
    }
  } finally {
    setWishlistPending(false);
  }
}

async function removeWishlistItem(): Promise<void> {
  if (!activeProduct || !activeWishlistItem || wishlistWritePending) return;
  wishlistWriteError.hidden = true;
  setWishlistPending(true);
  const savedItem = activeWishlistItem;
  try {
    const path = `/api/wishlist/${encodeURIComponent(STORE_KEY)}/${encodeURIComponent(savedItem.product_code)}`;
    const result = await getWishlistJson(path, { method: "DELETE" });
    if (!isRecord(result) || result.removed !== true) {
      throw new Error("The local wishlist API did not confirm removal.");
    }
    wishlistItems = wishlistItems.filter(item =>
      !(item.store === savedItem.store && item.product_code === savedItem.product_code),
    );
    activeWishlistItem = null;
    isWishlistEditing = false;
    renderWishlist(null);
    const rulesPath = `/api/wishlist/${encodeURIComponent(STORE_KEY)}/${encodeURIComponent(savedItem.product_code)}/rules`;
    try {
      const savedDefaults = parseRuleSet(await getWishlistJson(rulesPath));
      selectedRuleDefaults = savedDefaults === null ? defaultRuleSet() : completeRuleSet(savedDefaults);
    } catch {
      showWishlistWriteError("The item was removed, but its saved rule defaults could not be loaded. The wishlist API may be unavailable.");
    }
  } catch (error) {
    showWishlistWriteError(error instanceof Error ? `Wishlist removal failed: ${error.message}` : "Wishlist removal failed.");
  } finally {
    setWishlistPending(false);
  }
}

function intendedQuantity(desired: number, minimum: number): number {
  return Math.ceil(desired / minimum) * minimum;
}

function renderOfferPreview(): void {
  const desiredQuantity = activeWishlistItem && !isWishlistEditing
    ? activeWishlistItem.desired_quantity
    : Number(desiredQuantityInput.value);
  const minimum = Number(offerMinimumInput.value);
  if (!Number.isSafeInteger(desiredQuantity) || desiredQuantity < 1
    || !Number.isSafeInteger(minimum) || minimum < 1) {
    offerPreview.textContent = "Before save · enter a positive whole minimum quantity to buy and offer minimum.";
    return;
  }
  const quantity = intendedQuantity(desiredQuantity, minimum);
  const baseline = parseMoneyInput(offerBaselineInput.value);
  const currency = offerCurrencyInput.value.trim();
  const baselineTotal = baseline === null ? null : baseline * quantity;
  const baselineText = baselineTotal !== null && Number.isSafeInteger(baselineTotal)
    && /^[A-Z]{3}$/.test(currency)
    ? ` · baseline total ${formatListingPrice(baselineTotal, currency)}`
    : "";
  offerPreview.textContent = `Before save · intended quantity: ${quantity} · ceil(${desiredQuantity} desired ÷ ${minimum} minimum) × ${minimum} = ${quantity}${baselineText}.`;
}

async function saveLocalOffer(): Promise<void> {
  if (!activeProduct || !activeWishlistItem || activeWishlistItem.current_observation_id === null || wishlistWritePending) return;
  offerWriteError.hidden = true;
  const desiredQuantity = activeWishlistItem.desired_quantity;
  const minimumQuantity = Number(offerMinimumInput.value);
  const offerTotalMinor = parseMoneyInput(offerTotalInput.value);
  const baselineMinor = parseMoneyInput(offerBaselineInput.value);
  const currency = offerCurrencyInput.value.trim();
  if (!Number.isSafeInteger(minimumQuantity) || minimumQuantity < 1
    || offerTotalMinor === null || baselineMinor === null
    || !/^[A-Z]{3}$/.test(currency)) {
    offerWriteError.textContent = "Enter positive whole minimum quantity, valid money amounts, and a three-letter uppercase currency.";
    offerWriteError.hidden = false;
    return;
  }
  const quantity = intendedQuantity(desiredQuantity, minimumQuantity);
  if (!Number.isSafeInteger(quantity) || quantity < 1) {
    offerWriteError.textContent = "The derived intended quantity is not valid.";
    offerWriteError.hidden = false;
    return;
  }
  const savedProductCode = activeProduct.product_code;
  const savedObservationId = activeWishlistItem.current_observation_id;
  let confirmedBatch: ConfirmedOfferBatch | null = null;
  setWishlistPending(true);
  try {
    const path = `/api/wishlist/${encodeURIComponent(STORE_KEY)}/${encodeURIComponent(savedProductCode)}/offers`;
    const result = await getWishlistJson(path, {
      method: "POST",
      body: {
        observation_id: savedObservationId,
        offers: [{
          minimum_quantity: minimumQuantity,
          offer_total_quantity: quantity,
          offer_total_minor: offerTotalMinor,
          single_unit_baseline_minor: baselineMinor,
          currency,
        }],
      },
    });
    if (!isRecord(result) || !isRecord(result.batch)
      || !Number.isSafeInteger(result.batch.batch_id)
      || (result.batch.batch_id as number) < 1
      || result.batch.observation_id !== savedObservationId) {
      throw new Error("The local wishlist API did not confirm this offer batch and observation.");
    }
    confirmedBatch = {
      batch_id: result.batch.batch_id as number,
      observation_id: savedObservationId,
      store: STORE_KEY,
      product_code: savedProductCode,
    };
    await refreshWishlistAfterWrite();
  } catch (error) {
    if (confirmedBatch) {
      confirmedOfferBatch = confirmedBatch;
      confirmedWishlistIntent = null;
      const sameActiveItem = activeProduct?.product_code === confirmedBatch.product_code
        && activeWishlistItem?.store === confirmedBatch.store
        && activeWishlistItem?.product_code === confirmedBatch.product_code;
      if (sameActiveItem) {
        renderWishlist(activeWishlistItem);
      } else {
        offerWriteError.textContent = `Offer batch #${confirmedBatch.batch_id} was saved for ${confirmedBatch.store} / ${confirmedBatch.product_code} against observation #${confirmedBatch.observation_id}; refresh that product before submitting another offer.`;
        offerWriteError.hidden = false;
      }
    } else {
      offerWriteError.textContent = error instanceof Error
        ? `Local offer save failed: ${error.message}`
        : "Local offer save failed.";
      offerWriteError.hidden = false;
    }
  } finally {
    setWishlistPending(false);
  }
}

function wireWishlistControls(): void {
  wishlistAddButton.addEventListener("click", () => {
    if (!wishlistApiAvailable || !activeProduct) return;
    wishlistWriteError.hidden = true;
    activeWishlistItem = null;
    isWishlistEditing = true;
    populateWishlistEditor(null, selectedRuleDefaults);
    renderWishlist(null);
  });
  wishlistEditButton.addEventListener("click", () => {
    if (!activeWishlistItem) return;
    wishlistWriteError.hidden = true;
    isWishlistEditing = true;
    populateWishlistEditor(activeWishlistItem, activeWishlistItem.rules);
    renderWishlist(activeWishlistItem);
  });
  wishlistRemoveButton.addEventListener("click", () => { void removeWishlistItem(); });
  wishlistSaveButton.addEventListener("click", () => { void saveWishlistItem(); });
  wishlistForm.addEventListener("submit", event => {
    event.preventDefault();
    void saveWishlistItem();
  });
  wishlistCancelButton.addEventListener("click", () => {
    isWishlistEditing = false;
    wishlistWriteError.hidden = true;
    renderWishlist(activeWishlistItem);
  });
  offerSaveButton.addEventListener("click", () => { void saveLocalOffer(); });
  offerForm.addEventListener("submit", event => {
    event.preventDefault();
    void saveLocalOffer();
  });
  for (const input of [desiredQuantityInput, offerMinimumInput, offerBaselineInput, offerCurrencyInput]) {
    input.addEventListener("input", renderOfferPreview);
    input.addEventListener("change", renderOfferPreview);
  }
}

async function refreshSelectedWishlist(product: Product, requestVersion: number): Promise<void> {
  if (!wishlistApiAvailable) {
    renderWishlist(null);
    return;
  }
  try {
    wishlistItems = parseWishlistItems(await getWishlistJson("/api/wishlist"));
  } catch {
    if (requestVersion !== selectionVersion) return;
    wishlistApiAvailable = false;
    wishlistApiStatus.textContent = "Local wishlist API unavailable while refreshing this product.";
    renderWishlist(null);
    return;
  }
  if (requestVersion !== selectionVersion) return;
  confirmedWishlistIntent = null;
  confirmedOfferBatch = null;
  await restoreRulesFor(product, requestVersion);
}

async function selectProduct(product: Product): Promise<void> {
  activeProduct = product;
  activeLatestObservation = product.latest_price;
  activeWishlistItem = null;
  isWishlistEditing = false;
  selectionVersion++;
  const thisSelection = selectionVersion;
  activeHistoryRequest?.abort();
  const controller = new AbortController();
  activeHistoryRequest = controller;

  renderProductList();
  renderWishlist(null);
  describeLatestListing(product);
  historyCount.textContent = "Loading…";
  showChartMessage("Loading observed price history…");
  observationList.replaceChildren(textElement("p", "loading-message", "Loading observations…"));

  try {
    const [history] = await Promise.all([
      getProductHistory(product, controller.signal),
      refreshSelectedWishlist(product, thisSelection),
    ]);
    if (thisSelection !== selectionVersion) return;
    const refreshedProduct = { ...product, isOffer: productHasOffer(product, history) };
    products = products.map(candidate => candidate.product_code === product.product_code ? refreshedProduct : candidate);
    activeProduct = refreshedProduct;
    renderProductList();
    const dailyHistory = deduplicateObservationsByUtcDay(history);
    activeLatestObservation = dailyHistory.at(-1) ?? product.latest_price;
    renderHistory(refreshedProduct, dailyHistory);
    renderWishlist(activeWishlistItem);
  } catch {
    if (thisSelection !== selectionVersion) return;
    historyCount.textContent = "Unavailable";
    showChartMessage("The local API could not load this product's price history.");
    observationList.replaceChildren(textElement(
      "p",
      "empty-message",
      "History is unavailable. Confirm that the read-only local API is running.",
    ));
  }
}

async function loadProducts(): Promise<void> {
  const wishlistLoad = loadWishlistSnapshot();
  try {
    products = parseProducts(await getJson("/api/products"))
      .map(product => ({ ...product, isOffer: productHasOffer(product, []) }));
    await wishlistLoad;
    sourceStatus.textContent = wishlistApiAvailable
      ? "Monitor data · local wishlist connected"
      : "Monitor data · wishlist API unavailable";
    offersOnlyInput.disabled = true;
    renderProductList();
    const histories = await Promise.all(products.map(async product => {
      try {
        return [product.product_code, await getProductHistory(product)] as const;
      } catch {
        return [product.product_code, [] as PriceObservation[]] as const;
      }
    }));
    const historyByProduct = new Map(histories);
    products = products.map(product => ({
      ...product,
      isOffer: productHasOffer(product, historyByProduct.get(product.product_code) ?? []),
    }));
    offersOnlyInput.disabled = false;
    renderProductList();
    if (products.length) await selectProduct(products[0]);
    else showChartMessage("There are no products to plot yet.");
  } catch {
    await wishlistLoad;
    sourceStatus.textContent = "Read-only monitor API unavailable";
    productCount.textContent = "Could not load snapshot";
    const item = document.createElement("li");
    item.className = "product-list-state";
    const message = textElement(
      "p",
      "empty-message",
      "Could not reach the read-only API at 127.0.0.1:8765. Start it with make monitor-api, then reload this page.",
    );
    message.setAttribute("role", "status");
    item.append(message);
    productList.replaceChildren(item);
    renderWishlist(null);
  }
}

wireWishlistControls();
bindNavigationToggle(byId<HTMLDivElement>("app-shell"), byId<HTMLButtonElement>("nav-toggle"));
bindProductSearch(productSearch, query => {
  searchQuery = query;
  renderProductList();
});
offersOnlyInput.addEventListener("change", renderProductList);
void loadProducts();
