import {
  bindNavigationToggle,
  buildChartSegments,
  formatListingPrice,
  formatObservedAt,
  parseHistory,
  setChartVisibility,
  parseProducts,
  type PriceObservation,
  type Product,
} from "./explorer.js";

const API_ORIGIN = "http://127.0.0.1:8765";
const SVG_NS = "http://www.w3.org/2000/svg";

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
const productList = byId<HTMLUListElement>("product-list");
const selectedTitle = byId<HTMLHeadingElement>("selected-title");
const selectedCode = byId<HTMLParagraphElement>("selected-code");
const selectedPrice = byId<HTMLParagraphElement>("selected-price");
const selectedObserved = byId<HTMLParagraphElement>("selected-observed");
const selectedRegular = byId<HTMLParagraphElement>("selected-regular");
const historyCount = byId<HTMLSpanElement>("history-count");
const chart = byId<SVGSVGElement>("price-chart");
const chartEmpty = byId<HTMLParagraphElement>("chart-empty");
const observationList = byId<HTMLDivElement>("observation-list");

let products: Product[] = [];
let activeProduct: Product | null = null;
let activeHistoryRequest: AbortController | null = null;
let selectionVersion = 0;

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

function latestPriceText(product: Product): string {
  if (!product.latest_price) return "No listing observation";
  return formatListingPrice(
    product.latest_price.current_price_minor,
    product.latest_price.currency,
  );
}

function renderProductList(): void {
  productList.replaceChildren();
  productCount.textContent = `${products.length} ${products.length === 1 ? "product" : "products"} in snapshot`;

  if (!products.length) {
    const item = document.createElement("li");
    item.className = "product-list-state";
    item.append(textElement("p", "empty-message", "No products are present in the local snapshot."));
    productList.append(item);
    return;
  }

  for (const product of products) {
    const item = document.createElement("li");
    item.className = "product-list-item";
    const button = document.createElement("button");
    button.type = "button";
    button.className = "product-row";
    button.setAttribute("aria-pressed", String(activeProduct?.product_code === product.product_code));
    button.setAttribute("aria-label", `${product.name}, latest observed listing: ${latestPriceText(product)}`);

    const monogram = textElement("span", "product-monogram", product.name.trim().slice(0, 2).toLocaleUpperCase());
    monogram.setAttribute("aria-hidden", "true");
    const nameAndCode = document.createElement("span");
    nameAndCode.className = "product-copy";
    nameAndCode.append(
      textElement("span", "product-name", product.name),
      textElement("span", "product-code", `Code ${product.product_code}`),
    );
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

function describeLatestListing(product: Product): void {
  const latest = product.latest_price;
  selectedTitle.textContent = product.name;
  selectedCode.textContent = `Product code ${product.product_code}`;
  if (!latest) {
    selectedPrice.textContent = "No listing observation";
    selectedObserved.textContent = "No captured listing is available for this product.";
    selectedRegular.textContent = "";
    return;
  }

  selectedPrice.textContent = formatListingPrice(latest.current_price_minor, latest.currency);
  selectedObserved.textContent = `Observed ${formatObservedAt(latest.observed_at)} · ${latest.source ?? "source unavailable"}`;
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
  return new Intl.DateTimeFormat("en-CA", { month: "short", day: "numeric" }).format(timestamp);
}

function showChartMessage(message: string): void {
  chart.replaceChildren();
  setChartVisibility(chart, false);
  chartEmpty.textContent = message;
  chartEmpty.hidden = false;
}

function renderChart(product: Product, history: readonly PriceObservation[]): void {
  const segments = buildChartSegments(history);
  const points = segments.flat();
  if (!points.length) {
    showChartMessage(history.length
      ? "No captured observations have a current listing price to plot."
      : "No price observations are recorded for this product.");
    return;
  }

  const currencies = new Set(points.map(point => point.currency ?? ""));
  if (currencies.size > 1) {
    showChartMessage("This history contains different currencies; it is not shown on one shared price axis.");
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

  const left = 112;
  const right = 704;
  const top = 16;
  const bottom = 190;
  const x = (timestamp: number): number => firstTime === lastTime
    ? (left + right) / 2
    : left + (timestamp - firstTime) / (lastTime - firstTime) * (right - left);
  const y = (priceMinor: number): number => bottom - (priceMinor - minPrice) / (maxPrice - minPrice) * (bottom - top);
  const latestObservation = history.at(-1);
  const latestCanBeHighlighted = Boolean(
    latestObservation
    && latestObservation.current_price_minor !== null
    && Number.isFinite(Date.parse(latestObservation.observed_at)),
  );

  chart.replaceChildren();
  setChartVisibility(chart, true);
  chart.setAttribute("aria-label", `${product.name} observed listing price history`);
  const title = svgElement("title", { id: "chart-title" });
  title.textContent = `${product.name} observed listing prices`;
  const description = svgElement("desc", { id: "chart-description" });
  const missingCount = history.length - points.length;
  description.textContent = `${points.length} actual listing-price observations are plotted${missingCount ? `; ${missingCount} observation${missingCount === 1 ? "" : "s"} without a usable current price or time are omitted` : ""}. These are captured listings, not prices paid.`;
  chart.append(title, description);

  for (let tick = 0; tick <= 4; tick++) {
    const value = maxPrice - (maxPrice - minPrice) * tick / 4;
    const yy = top + (bottom - top) * tick / 4;
    chart.append(
      svgElement("line", { class: "chart-grid", x1: left, y1: yy, x2: right, y2: yy }),
      Object.assign(svgElement("text", { class: "chart-label", x: left - 8, y: yy + 3, "text-anchor": "end" }), {
        textContent: chartMoney(Math.round(value), currency),
      }),
    );
  }
  chart.append(svgElement("line", { class: "chart-axis", x1: left, y1: bottom, x2: right, y2: bottom }));

  const firstLabel = svgElement("text", { class: "chart-label", x: left, y: 218, "text-anchor": "start" });
  firstLabel.textContent = chartDate(firstTime);
  chart.append(firstLabel);
  if (lastTime !== firstTime) {
    const lastLabel = svgElement("text", { class: "chart-label", x: right, y: 218, "text-anchor": "end" });
    lastLabel.textContent = chartDate(lastTime);
    chart.append(lastLabel);
  }

  for (const segment of segments) {
    if (segment.length < 2) continue;
    const path = segment.map((point, index) => `${index === 0 ? "M" : "L"}${x(point.timestamp).toFixed(2)} ${y(point.priceMinor).toFixed(2)}`).join(" ");
    chart.append(svgElement("path", { class: "chart-line", d: path }));
  }

  const latestPoint = latestCanBeHighlighted ? points.at(-1) : undefined;
  points.forEach(point => {
    const circle = svgElement("circle", {
      class: point === latestPoint ? "chart-point latest" : "chart-point",
      cx: x(point.timestamp),
      cy: y(point.priceMinor),
      r: point === latestPoint ? 4.5 : 3.2,
    });
    const tooltip = svgElement("title", {});
    tooltip.textContent = `${formatObservedAt(point.observedAt)}: ${formatListingPrice(point.priceMinor, point.currency)}`;
    circle.append(tooltip);
    chart.append(circle);
  });

  chartEmpty.textContent = currency
    ? `Amounts shown in ${currency}; missing prices are not estimated or connected.`
    : "Currency was not supplied; plotted amounts have no assumed currency. Missing prices are not estimated or connected.";
  chartEmpty.hidden = false;
}

function renderHistory(product: Product, history: PriceObservation[]): void {
  historyCount.textContent = `${history.length} ${history.length === 1 ? "observation" : "observations"}`;
  renderChart(product, history);
  observationList.replaceChildren();

  if (!history.length) {
    observationList.append(textElement("p", "empty-message", "No observations are recorded for this product."));
    return;
  }

  for (const observation of history.slice(-10).reverse()) {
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
    observationList.append(row);
  }
}

async function selectProduct(product: Product): Promise<void> {
  activeProduct = product;
  selectionVersion++;
  const thisSelection = selectionVersion;
  activeHistoryRequest?.abort();
  const controller = new AbortController();
  activeHistoryRequest = controller;

  renderProductList();
  describeLatestListing(product);
  historyCount.textContent = "Loading…";
  showChartMessage("Loading observed price history…");
  observationList.replaceChildren(textElement("p", "loading-message", "Loading observations…"));

  try {
    const payload = await getJson(
      `/api/products/${encodeURIComponent(product.product_code)}/history`,
      controller.signal,
    );
    const history = parseHistory(payload, product.product_code);
    if (thisSelection !== selectionVersion) return;
    renderHistory(product, history);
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
  try {
    products = parseProducts(await getJson("/api/products"));
    sourceStatus.textContent = "Local snapshot loaded · read-only";
    renderProductList();
    if (products.length) await selectProduct(products[0]);
    else showChartMessage("There are no products to plot yet.");
  } catch {
    sourceStatus.textContent = "Local API unavailable";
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
  }
}

bindNavigationToggle(byId<HTMLDivElement>("app-shell"), byId<HTMLButtonElement>("nav-toggle"));
void loadProducts();
