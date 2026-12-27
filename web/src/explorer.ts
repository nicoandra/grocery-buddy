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
  isOffer?: boolean;
};

export type ChartPoint = {
  observedAt: string;
  timestamp: number;
  priceMinor: number;
  currency: string | null;
};

export type ChartPriceSeries = {
  kind: "listing" | "option-total" | "offer-total" | "offer-per-item" | "explicit-unit-basis" | "moving-average-7" | "moving-average-14";
  label: string;
  segments: ChartPoint[][];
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

export function filterProducts(products: readonly Product[], query: string, offersOnly = false): Product[] {
  const queryTokens = searchTokens(query);
  return products.filter(product => {
    if (offersOnly && product.isOffer !== true) return false;
    if (!queryTokens.length) return true;
    const candidates = [product.name, product.product_code, product.store ?? "metro"].flatMap(searchTokens);
    return queryTokens.every(queryToken => candidates.some(candidate => fuzzyTokenMatches(queryToken, candidate)));
  });
}

const dayMilliseconds = 24 * 60 * 60 * 1000;

function utcDayStart(timestamp: number): number {
  const date = new Date(timestamp);
  return Date.UTC(date.getUTCFullYear(), date.getUTCMonth(), date.getUTCDate());
}

export function deduplicateObservationsByUtcDay(
  history: readonly PriceObservation[],
): PriceObservation[] {
  const latestByDay = new Map<number, { observation: PriceObservation; timestamp: number; index: number }>();
  history.forEach((observation, index) => {
    const timestamp = Date.parse(observation.observed_at);
    if (!Number.isFinite(timestamp)) return;
    const day = utcDayStart(timestamp);
    const previous = latestByDay.get(day);
    if (!previous || timestamp > previous.timestamp || (timestamp === previous.timestamp && index > previous.index)) {
      latestByDay.set(day, { observation, timestamp, index });
    }
  });
  return [...latestByDay.values()]
    .sort((left, right) => left.timestamp - right.timestamp)
    .map(entry => entry.observation);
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

export function formatPriceOption(
  option: PriceOption,
  currency: string | null,
  options: readonly PriceOption[] = [],
): string {
  const totalMinor = priceToMinor(option.total_price);
  const totalLabel = totalMinor === null
    ? "Price unavailable"
    : formatListingPrice(totalMinor, currency);
  const unitLabel = option.min_quantity === 1 ? "unit" : "units";
  const offerLabel = option.min_quantity > 1 ? " total offer" : "";
  let formatted = `Min. buy ${option.min_quantity} ${unitLabel}: ${totalLabel}${offerLabel}`;
  if (option.min_quantity > 1 && totalMinor !== null) {
    const perUnitMinor = priceToMinor(option.total_price / option.min_quantity);
    if (perUnitMinor !== null) {
      formatted += ` · Calculated per unit: ${formatListingPrice(perUnitMinor, currency)} (total ÷ ${option.min_quantity})`;
    }
  }
  if (option.unit_price !== null && option.unit_price_basis !== null) {
    const unitPriceMinor = priceToMinor(option.unit_price);
    const unitPriceLabel = unitPriceMinor === null
      ? "Price unavailable"
      : formatListingPrice(unitPriceMinor, currency);
    formatted += ` · Explicit unit basis: ${unitPriceLabel} / ${option.unit_price_basis.quantity} ${option.unit_price_basis.unit}`;
  }
  const comparison = formatPriceOptionComparison(option, options, currency);
  if (comparison) formatted += ` · ${comparison}`;
  if (option.expires_at !== null) formatted += ` · expires ${option.expires_at}`;
  return formatted;
}

function formatPriceOptionComparison(
  option: PriceOption,
  options: readonly PriceOption[],
  currency: string | null,
): string | null {
  if (option.min_quantity <= 1) return null;
  const singleUnits = options.filter(candidate => candidate.min_quantity === 1);
  if (singleUnits.length !== 1) return null;

  const singleUnitMinor = priceToMinor(singleUnits[0].total_price);
  const offerMinor = priceToMinor(option.total_price);
  if (singleUnitMinor === null || offerMinor === null) return null;

  const baselineMinor = singleUnitMinor * option.min_quantity;
  if (!Number.isSafeInteger(baselineMinor) || baselineMinor <= 0) return null;
  const differenceMinor = baselineMinor - offerMinor;
  if (!Number.isSafeInteger(differenceMinor)) return null;

  const baseline = `${option.min_quantity} × ${formatListingPrice(singleUnitMinor, currency)}`;
  const percentage = `${(Math.abs(differenceMinor) / baselineMinor * 100).toFixed(2)}%`;
  if (differenceMinor > 0) {
    return `Calculated savings: ${formatListingPrice(differenceMinor, currency)} (${percentage}) vs. ${baseline}`;
  }
  if (differenceMinor < 0) {
    return `Calculated cost: ${formatListingPrice(-differenceMinor, currency)} (${percentage}) above ${baseline}`;
  }
  return `Calculated savings: ${formatListingPrice(0, currency)} (0.00%) vs. ${baseline}`;
}

export function buildChartSegments(history: readonly PriceObservation[]): ChartPoint[][] {
  const segments: ChartPoint[][] = [];
  let current: ChartPoint[] = [];

  for (const observation of deduplicateObservationsByUtcDay(history)) {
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

function movingAverageAt(
  history: readonly PriceObservation[],
  index: number,
  windowDays: number,
): number | null {
  const current = history[index];
  const timestamp = Date.parse(current.observed_at);
  if (!Number.isFinite(timestamp)) return null;
  const currentDay = utcDayStart(timestamp);
  const firstDay = currentDay - (windowDays - 1) * dayMilliseconds;
  let total = 0;
  let count = 0;
  for (let candidateIndex = index; candidateIndex >= 0; candidateIndex--) {
    const candidate = history[candidateIndex];
    const candidateTimestamp = Date.parse(candidate.observed_at);
    if (!Number.isFinite(candidateTimestamp) || utcDayStart(candidateTimestamp) < firstDay) break;
    if (candidate.currency !== current.currency
      || candidate.current_price_minor === null
      || !Number.isSafeInteger(candidate.current_price_minor)
      || candidate.current_price_minor < 0) continue;
    total += candidate.current_price_minor;
    count++;
  }
  return count ? total / count : null;
}

function buildMovingAverageSegments(
  history: readonly PriceObservation[],
  windowDays: number,
): ChartPoint[][] {
  const segments: ChartPoint[][] = [];
  let current: ChartPoint[] = [];
  const finish = (): void => {
    if (current.length) segments.push(current);
    current = [];
  };
  history.forEach((observation, index) => {
    const timestamp = Date.parse(observation.observed_at);
    const average = movingAverageAt(history, index, windowDays);
    if (!Number.isFinite(timestamp)
      || observation.current_price_minor === null
      || !Number.isSafeInteger(observation.current_price_minor)
      || observation.current_price_minor < 0
      || average === null) {
      finish();
      return;
    }
    current.push({
      observedAt: observation.observed_at,
      timestamp,
      priceMinor: Math.round(average),
      currency: observation.currency,
    });
  });
  finish();
  return segments;
}

function hasQualifyingMultiBuyOption(observation: PriceObservation | null): boolean {
  return (observation?.price_options ?? []).some(option =>
    option.min_quantity > 1 && priceToMinor(option.total_price) !== null,
  );
}

export function productHasOffer(product: Product, history: readonly PriceObservation[]): boolean {
  const dailyHistory = deduplicateObservationsByUtcDay([
    ...history,
    ...(product.latest_price ? [product.latest_price] : []),
  ]);
  const current = dailyHistory.at(-1) ?? product.latest_price;
  if (!current) return false;
  if (current.on_sale === true || hasQualifyingMultiBuyOption(current)) return true;
  if (current.current_price_minor === null
    || !Number.isSafeInteger(current.current_price_minor)
    || current.current_price_minor < 0) return false;
  const currentIndex = dailyHistory.lastIndexOf(current);
  if (currentIndex < 0) return false;
  return [7, 14].some(windowDays => {
    const average = movingAverageAt(dailyHistory, currentIndex, windowDays);
    return average !== null && current.current_price_minor! < average;
  });
}

function selectedSingleUnitOption(observation: PriceObservation): PriceOption | undefined {
  return (observation.price_options ?? []).find(option =>
    option.min_quantity === 1 && priceToMinor(option.total_price) !== null,
  );
}

function samePriceOption(left: PriceOption, right: PriceOption): boolean {
  return left.min_quantity === right.min_quantity
    && left.total_price === right.total_price
    && left.unit_price === right.unit_price
    && left.unit_price_basis?.quantity === right.unit_price_basis?.quantity
    && left.unit_price_basis?.unit === right.unit_price_basis?.unit
    && left.expires_at === right.expires_at;
}

function selectedListingPriceHistory(history: readonly PriceObservation[]): PriceObservation[] {
  return history.map(observation => {
    const listingOption = selectedSingleUnitOption(observation);
    const listingPriceMinor = listingOption ? priceToMinor(listingOption.total_price) : null;
    return listingPriceMinor === null
      ? observation
      : { ...observation, current_price_minor: listingPriceMinor };
  });
}

export function buildChartPriceSeries(history: readonly PriceObservation[]): ChartPriceSeries[] {
  const dailyHistory = deduplicateObservationsByUtcDay(history);
  const listingHistory = selectedListingPriceHistory(dailyHistory);
  const series: ChartPriceSeries[] = [];
  const listingSegments = buildChartSegments(listingHistory);
  if (listingSegments.length) {
    series.push({ kind: "listing", label: "Listing total · current listed price", segments: listingSegments });
  }

  const optionBaseKey = (option: PriceOption): string => JSON.stringify([
    option.min_quantity,
    option.unit_price_basis?.quantity ?? null,
    option.unit_price_basis?.unit ?? null,
  ]);
  const optionSlots = new Map<string, {
    baseKey: string;
    minQuantity: number;
    unitPriceBasis: PriceOption["unit_price_basis"];
    occurrence: number;
  }>();
  const maximumOccurrences = new Map<string, number>();
  for (const observation of dailyHistory) {
    const occurrences = new Map<string, number>();
    for (const option of observation.price_options ?? []) {
      const baseKey = optionBaseKey(option);
      const occurrence = occurrences.get(baseKey) ?? 0;
      occurrences.set(baseKey, occurrence + 1);
      const key = JSON.stringify([baseKey, occurrence]);
      if (!optionSlots.has(key)) {
        optionSlots.set(key, {
          baseKey,
          minQuantity: option.min_quantity,
          unitPriceBasis: option.unit_price_basis,
          occurrence,
        });
      }
    }
    for (const [baseKey, count] of occurrences) {
      maximumOccurrences.set(baseKey, Math.max(maximumOccurrences.get(baseKey) ?? 0, count));
    }
  }

  for (const slot of optionSlots.values()) {
    const unitLabel = slot.minQuantity === 1 ? "unit" : "units";
    const quantityLabel = `Min. buy ${slot.minQuantity} ${unitLabel}`;
    const basisLabel = slot.unitPriceBasis
      ? ` · offer basis ${slot.unitPriceBasis.quantity} ${slot.unitPriceBasis.unit}`
      : "";
    const optionLabel = (maximumOccurrences.get(slot.baseKey) ?? 0) > 1
      ? ` · option ${slot.occurrence + 1}`
      : "";
    const matchingOption = (observation: PriceObservation): PriceOption | undefined =>
      (observation.price_options ?? [])
        .filter(option => optionBaseKey(option) === slot.baseKey)[slot.occurrence];
    const optionSegments = (
      priceFor: (option: PriceOption) => number | null,
      includeOption: (observation: PriceObservation, option: PriceOption) => boolean = () => true,
    ): ChartPoint[][] => {
      const segments: ChartPoint[][] = [];
      let current: ChartPoint[] = [];
      const finish = (): void => {
        if (current.length) segments.push(current);
        current = [];
      };
      for (const observation of dailyHistory) {
        const timestamp = Date.parse(observation.observed_at);
        const option = matchingOption(observation);
        const price = option && includeOption(observation, option) ? priceFor(option) : null;
        const priceMinor = price === null ? null : priceToMinor(price);
        if (priceMinor === null || !Number.isFinite(timestamp)) {
          finish();
          continue;
        }
        current.push({ observedAt: observation.observed_at, timestamp, priceMinor, currency: observation.currency });
      }
      finish();
      return segments;
    };
    const totalKind = slot.minQuantity === 1 ? "option-total" : "offer-total";
    const totalLabel = `${slot.minQuantity === 1 ? "Single-unit option total" : "Offer total"} · ${quantityLabel}${basisLabel}${optionLabel}`;
    const totalSegments = optionSegments(
      option => option.total_price,
      (observation, option) => {
        if (slot.minQuantity !== 1) return true;
        const selected = selectedSingleUnitOption(observation);
        return !selected || !samePriceOption(option, selected);
      },
    );
    if (totalSegments.length) series.push({ kind: totalKind, label: totalLabel, segments: totalSegments });

    if (slot.minQuantity > 1) {
      const perUnitSegments = optionSegments(option => option.total_price / option.min_quantity);
      if (perUnitSegments.length) {
        series.push({
          kind: "offer-per-item",
          label: `Calculated per-item offer · ${quantityLabel}${basisLabel}${optionLabel}`,
          segments: perUnitSegments,
        });
      }
    }
    if (slot.unitPriceBasis) {
      const basisSegments = optionSegments(option => option.unit_price);
      if (basisSegments.length) {
        series.push({
          kind: "explicit-unit-basis",
          label: `Normalized unit-basis price · ${slot.unitPriceBasis.quantity} ${slot.unitPriceBasis.unit} · ${quantityLabel}${optionLabel}`,
          segments: basisSegments,
        });
      }
    }
  }
  const sevenDaySegments = buildMovingAverageSegments(listingHistory, 7);
  if (sevenDaySegments.length) {
    series.push({ kind: "moving-average-7", label: "7-day moving average", segments: sevenDaySegments });
  }
  const fourteenDaySegments = buildMovingAverageSegments(listingHistory, 14);
  if (fourteenDaySegments.length) {
    series.push({ kind: "moving-average-14", label: "14-day moving average", segments: fourteenDaySegments });
  }
  return series;
}

export function formatObservedAt(value: string): string {
  const date = new Date(value);
  if (!Number.isFinite(date.getTime())) return value || "Time unavailable";
  return new Intl.DateTimeFormat("en-CA", {
    dateStyle: "medium",
    timeStyle: "short",
  }).format(date);
}
