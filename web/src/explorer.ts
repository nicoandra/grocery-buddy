export type PriceObservation = {
  current_price_minor: number | null;
  regular_price_minor: number | null;
  currency: string | null;
  on_sale: boolean | null;
  source: string | null;
  observed_at: string;
};

export type Product = {
  product_code: string;
  name: string;
  sources: string[];
  first_seen_at: string | null;
  last_seen_at: string | null;
  latest_price: PriceObservation | null;
};

export type ChartPoint = {
  observedAt: string;
  timestamp: number;
  priceMinor: number;
  currency: string | null;
};

export type NavigationShell = {
  classList: { toggle(className: string): boolean };
};

export type NavigationToggleButton = {
  addEventListener(type: "click", listener: () => void): void;
  setAttribute(name: string, value: string): void;
  querySelector(selector: string): { textContent: string | null } | null;
};

export type ChartVisibilityTarget = {
  setAttribute(name: string, value: string): void;
  removeAttribute(name: string): void;
};

export function setChartVisibility(chart: ChartVisibilityTarget, visible: boolean): void {
  if (visible) chart.removeAttribute("hidden");
  else chart.setAttribute("hidden", "");
}

export function bindNavigationToggle(shell: NavigationShell, button: NavigationToggleButton): void {
  button.addEventListener("click", () => {
    const collapsed = shell.classList.toggle("is-collapsed");
    const label = collapsed ? "Expand navigation" : "Collapse navigation";
    button.setAttribute("aria-expanded", String(!collapsed));
    button.setAttribute("aria-label", label);
    const visibleLabel = button.querySelector(".collapse-label");
    if (visibleLabel) visibleLabel.textContent = label;
  });
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value);
}

function isPriceObservation(value: unknown): value is PriceObservation {
  if (!isRecord(value)) return false;
  const priceIsValid = value.current_price_minor === null
    || (Number.isSafeInteger(value.current_price_minor) && (value.current_price_minor as number) >= 0);
  const regularPriceIsValid = value.regular_price_minor === null
    || (Number.isSafeInteger(value.regular_price_minor) && (value.regular_price_minor as number) >= 0);
  return priceIsValid
    && regularPriceIsValid
    && (typeof value.currency === "string" || value.currency === null)
    && (typeof value.on_sale === "boolean" || value.on_sale === null)
    && (typeof value.source === "string" || value.source === null)
    && typeof value.observed_at === "string";
}

export function parseProducts(payload: unknown): Product[] {
  if (!isRecord(payload) || !Array.isArray(payload.products)) {
    throw new Error("The local API returned an invalid product list.");
  }

  return payload.products.map((value): Product => {
    if (!isRecord(value)
      || typeof value.product_code !== "string"
      || !/^\d{1,14}$/.test(value.product_code)
      || typeof value.name !== "string"
      || !Array.isArray(value.sources)
      || !value.sources.every(source => typeof source === "string")
      || !(value.first_seen_at === null || typeof value.first_seen_at === "string")
      || !(value.last_seen_at === null || typeof value.last_seen_at === "string")
      || !(value.latest_price === null || isPriceObservation(value.latest_price))) {
      throw new Error("The local API returned an invalid product record.");
    }
    return value as Product;
  });
}

export function parseHistory(payload: unknown, productCode: string): PriceObservation[] {
  if (!isRecord(payload)
    || payload.product_code !== productCode
    || !Array.isArray(payload.history)
    || !payload.history.every(isPriceObservation)) {
    throw new Error("The local API returned invalid price history.");
  }
  return payload.history as PriceObservation[];
}

export function formatListingPrice(priceMinor: number | null, currency: string | null): string {
  if (priceMinor === null || !Number.isSafeInteger(priceMinor) || priceMinor < 0) {
    return "Price unavailable";
  }
  if (typeof currency !== "string" || !/^[A-Z]{3}$/.test(currency)) {
    return `${(priceMinor / 100).toFixed(2)} (currency unavailable)`;
  }

  try {
    const amount = new Intl.NumberFormat("en-CA", {
      style: "currency",
      currency,
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
    }).format(priceMinor / 100);
    return `${currency} ${amount}`;
  } catch {
    return `${(priceMinor / 100).toFixed(2)} ${currency}`;
  }
}

export function buildChartSegments(history: readonly PriceObservation[]): ChartPoint[][] {
  const segments: ChartPoint[][] = [];
  let current: ChartPoint[] = [];

  for (const observation of history) {
    const timestamp = Date.parse(observation.observed_at);
    const priceMinor = observation.current_price_minor;
    if (priceMinor === null || !Number.isSafeInteger(priceMinor) || priceMinor < 0 || !Number.isFinite(timestamp)) {
      if (current.length) segments.push(current);
      current = [];
      continue;
    }

    current.push({
      observedAt: observation.observed_at,
      timestamp,
      priceMinor,
      currency: observation.currency,
    });
  }

  if (current.length) segments.push(current);
  return segments;
}

export function formatObservedAt(value: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return value || "Time unavailable";
  return new Intl.DateTimeFormat("en-CA", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}
