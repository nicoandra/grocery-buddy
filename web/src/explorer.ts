export type PriceOption = {
  total_price: number;
  min_quantity: number;
  unit_price: number | null;
  unit_price_basis: { quantity: number; unit: string } | null;
  expires_at: string | null;
};

export type PriceObservation = {
  current_price_minor: number | null;
  regular_price_minor: number | null;
  currency: string | null;
  on_sale: boolean | null;
  source: string | null;
  observed_at: string;
  price_options?: PriceOption[];
};

export type Product = {
  store?: string;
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

function isPriceOption(value: unknown): value is PriceOption {
  if (!isRecord(value)
    || typeof value.total_price !== "number"
    || !Number.isFinite(value.total_price)
    || value.total_price < 0
    || !Number.isSafeInteger(value.min_quantity)
    || (value.min_quantity as number) < 1
    || (value.unit_price !== null
      && (typeof value.unit_price !== "number" || !Number.isFinite(value.unit_price) || value.unit_price < 0))
    || (value.expires_at !== null && typeof value.expires_at !== "string")) {
    return false;
  }
  const basis = value.unit_price_basis;
  if (basis !== null && (!isRecord(basis)
    || typeof basis.quantity !== "number"
    || !Number.isFinite(basis.quantity)
    || basis.quantity <= 0
    || typeof basis.unit !== "string"
    || !basis.unit.trim())) {
    return false;
  }
  return (value.unit_price === null) === (basis === null);
}

function isPriceObservation(value: unknown): value is PriceObservation {
  if (!isRecord(value)) return false;
  const priceIsValid = value.current_price_minor === null
    || (Number.isSafeInteger(value.current_price_minor) && (value.current_price_minor as number) >= 0);
  const regularPriceIsValid = value.regular_price_minor === null
    || (Number.isSafeInteger(value.regular_price_minor) && (value.regular_price_minor as number) >= 0);
  const optionsAreValid = value.price_options === undefined
    || (Array.isArray(value.price_options) && value.price_options.every(isPriceOption));
  return priceIsValid
    && regularPriceIsValid
    && (typeof value.currency === "string" || value.currency === null)
    && (typeof value.on_sale === "boolean" || value.on_sale === null)
    && (typeof value.source === "string" || value.source === null)
    && typeof value.observed_at === "string"
    && optionsAreValid;
}

function normalizedObservation(value: PriceObservation): PriceObservation {
  return { ...value, price_options: value.price_options ?? [] };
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
      || (value.store !== undefined && typeof value.store !== "string")
      || !Array.isArray(value.sources)
      || !value.sources.every(source => typeof source === "string")
      || !(value.first_seen_at === null || typeof value.first_seen_at === "string")
      || !(value.last_seen_at === null || typeof value.last_seen_at === "string")
      || !(value.latest_price === null || isPriceObservation(value.latest_price))) {
      throw new Error("The local API returned an invalid product record.");
    }
    return {
      ...value,
      latest_price: value.latest_price === null
        ? null
        : normalizedObservation(value.latest_price as PriceObservation),
    } as Product;
  });
}

export function parseHistory(payload: unknown, productCode: string): PriceObservation[] {
  if (!isRecord(payload)
    || payload.product_code !== productCode
    || !Array.isArray(payload.history)
    || !payload.history.every(isPriceObservation)) {
    throw new Error("The local API returned invalid price history.");
  }
  return (payload.history as PriceObservation[]).map(normalizedObservation);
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

export type ProductSearchInput = {
  readonly value: string;
  addEventListener(type: "input", listener: () => void): void;
};

export function filterProducts(products: readonly Product[], query: string): Product[] {
  const queryTokens = searchTokens(query);
  if (!queryTokens.length) return [...products];

  return products.filter(product => {
    const candidates = [product.name, product.product_code, product.store ?? "metro"].flatMap(searchTokens);
    return queryTokens.every(queryToken => candidates.some(candidate => fuzzyTokenMatches(queryToken, candidate)));
  });
}

export function bindProductSearch(input: ProductSearchInput, onQuery: (query: string) => void): void {
  input.addEventListener("input", () => onQuery(input.value));
}

function searchTokens(value: string): string[] {
  return value
    .normalize("NFKD")
    .replace(/\p{M}/gu, "")
    .toLowerCase()
    .split(/[^\p{L}\p{N}]+/u)
    .filter(Boolean);
}

function fuzzyTokenMatches(query: string, candidate: string): boolean {
  if (candidate.includes(query)) return true;
  const maxDistance = query.length >= 8 ? 2 : query.length >= 4 ? 1 : 0;
  if (!maxDistance || Math.abs(query.length - candidate.length) > maxDistance) return false;

  let previous = Array.from({ length: candidate.length + 1 }, (_, index) => index);
  for (let queryIndex = 1; queryIndex <= query.length; queryIndex++) {
    const current = [queryIndex];
    let rowMinimum = queryIndex;
    for (let candidateIndex = 1; candidateIndex <= candidate.length; candidateIndex++) {
      const cost = query[queryIndex - 1] === candidate[candidateIndex - 1] ? 0 : 1;
      const distance = Math.min(
        current[candidateIndex - 1] + 1,
        previous[candidateIndex] + 1,
        previous[candidateIndex - 1] + cost,
      );
      current.push(distance);
      rowMinimum = Math.min(rowMinimum, distance);
    }
    if (rowMinimum > maxDistance) return false;
    previous = current;
  }
  return previous[candidate.length] <= maxDistance;
}

function priceToMinor(price: number): number | null {
  if (!Number.isFinite(price) || price < 0) return null;
  const minor = Math.round(price * 100);
  return Number.isSafeInteger(minor) ? minor : null;
}

export function formatPriceOption(option: PriceOption, currency: string | null): string {
  const totalMinor = priceToMinor(option.total_price);
  const totalLabel = totalMinor === null
    ? "Price unavailable"
    : formatListingPrice(totalMinor, currency);
  const unitLabel = option.min_quantity === 1 ? "unit" : "units";
  const offerLabel = option.min_quantity > 1 ? " total offer" : "";
  let formatted = `Min. buy ${option.min_quantity} ${unitLabel}: ${totalLabel}${offerLabel}`;
  if (option.unit_price !== null && option.unit_price_basis !== null) {
    const unitPriceMinor = priceToMinor(option.unit_price);
    const unitPriceLabel = unitPriceMinor === null
      ? "Price unavailable"
      : formatListingPrice(unitPriceMinor, currency);
    formatted += ` · ${unitPriceLabel} / ${option.unit_price_basis.quantity} ${option.unit_price_basis.unit}`;
  }
  if (option.expires_at !== null) formatted += ` · expires ${option.expires_at}`;
  return formatted;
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
