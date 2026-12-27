import assert from "node:assert/strict";
import test from "node:test";
import * as explorer from "../src/explorer.ts";
import {
  buildChartSegments,
  formatListingPrice,
  filterProducts,
  formatPriceOption,
  parseProducts,
  type Product,
} from "../src/explorer.ts";
import "./product-flow.test.mjs";

function observation(observedAt: string, currentPriceMinor: number | null) {
  return {
    observed_at: observedAt,
    current_price_minor: currentPriceMinor,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
  };
}

test("listing prices use observed integer cents and keep missing prices unavailable", () => {
  assert.equal(formatListingPrice(349, "CAD"), "CAD $3.49");
  assert.equal(formatListingPrice(0, "CAD"), "CAD $0.00");
  assert.equal(formatListingPrice(null, "CAD"), "Price unavailable");
});

test("price options label calculated per-unit offers separately from explicit unit bases", () => {
  const [product] = parseProducts({
    products: [{
      product_code: "029145081064",
      name: "Package-priced product",
      sources: ["favorites"],
      first_seen_at: null,
      last_seen_at: null,
      latest_price: {
        current_price_minor: 1058,
        regular_price_minor: 629,
        currency: "CAD",
        on_sale: true,
        source: "favorites",
        observed_at: "2025-04-01T12:00:00Z",
        price_options: [{
          total_price: 10.58,
          min_quantity: 2,
          unit_price: null,
          unit_price_basis: null,
          expires_at: null,
        }, {
          total_price: 10.58,
          min_quantity: 2,
          unit_price: 1.058,
          unit_price_basis: { quantity: 100, unit: "g" },
          expires_at: null,
        }],
      },
    }],
  });
  const options = product.latest_price?.price_options ?? [];

  assert.equal(
    formatPriceOption(options[0], "CAD"),
    "Min. buy 2 units: CAD $10.58 total offer · Calculated per unit: CAD $5.29 (total ÷ 2)",
  );
  assert.equal(
    formatPriceOption(options[1], "CAD"),
    "Min. buy 2 units: CAD $10.58 total offer · Calculated per unit: CAD $5.29 (total ÷ 2) · Explicit unit basis: CAD $1.06 / 100 g",
  );
  assert.doesNotMatch(formatPriceOption(options[0], "CAD"), /Explicit unit basis/);
});

test("price chart segments preserve observations and leave gaps for missing prices", () => {
  const history = [
    observation("2025-03-01T10:00:00Z", 100),
    observation("2025-03-02T10:00:00Z", null),
    observation("2025-03-03T10:00:00Z", 0),
    observation("2025-03-04T10:00:00Z", 250),
  ];

  const segments = buildChartSegments(history);
  assert.deepEqual(
    segments.map(segment => segment.map(point => point.priceMinor)),
    [[100], [0, 250]],
  );
  assert.deepEqual(
    segments.flatMap(segment => segment.map(point => point.observedAt)),
    [
      "2025-03-01T10:00:00Z",
      "2025-03-03T10:00:00Z",
      "2025-03-04T10:00:00Z",
    ],
  );
});

test("chart series use min-buy-1 totals for listings and keep multi-buy series distinct", () => {
  const buildPriceSeries = (explorer as unknown as {
    buildChartPriceSeries?: (history: readonly ReturnType<typeof observation>[]) => {
      kind: string;
      label: string;
      segments: { observedAt: string; priceMinor: number }[][];
    }[];
  }).buildChartPriceSeries;
  assert.equal(typeof buildPriceSeries, "function", "all listing and option series are exposed for the chart");
  if (!buildPriceSeries) return;

  const single = {
    total_price: 5.99,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const firstOffer = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const secondOffer = {
    total_price: 12,
    min_quantity: 2,
    unit_price: 1.2,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const history = [
    { ...observation("2025-03-01T10:00:00Z", 599), price_options: [single, firstOffer, secondOffer] },
    { ...observation("2025-03-02T10:00:00Z", 1058), price_options: [single, firstOffer] },
  ];

  const series = buildPriceSeries(history);
  const listed = series.find(item => item.kind === "listing");
  const offers = series.filter(item => item.kind === "offer-total");
  const perUnit = series.filter(item => item.kind === "offer-per-item");
  const explicitBasis = series.filter(item => item.kind === "explicit-unit-basis");

  assert.deepEqual(listed?.segments.flat().map(point => point.priceMinor), [599, 599]);
  assert.deepEqual(series.filter(item => item.kind === "option-total"), [],
    "the selected min-buy-1 total is not duplicated as an option total");
  assert.equal(offers.length, 2, "same-quantity offers remain separate series");
  assert.deepEqual(offers.map(item => item.segments.flat().map(point => point.priceMinor)), [[1058, 1058], [1200]]);
  assert.deepEqual(perUnit.map(item => item.segments.flat().map(point => point.priceMinor)), [[529, 529], [600]]);
  assert.deepEqual(explicitBasis.map(item => item.segments.flat().map(point => point.priceMinor)), [[106, 106], [120]]);
  assert.match(offers[0].label, /Min\. buy 2.*100 g.*option 1/);
  assert.match(offers[1].label, /Min\. buy 2.*100 g.*option 2/);
  assert.deepEqual(offers[1].segments.flat().map(point => point.observedAt), ["2025-03-01T10:00:00Z"]);
});

test("029145081064 chart uses min-buy-1 total for listing and moving-average series", () => {
  const buildPriceSeries = (explorer as unknown as {
    buildChartPriceSeries?: (history: readonly ReturnType<typeof observation>[]) => {
      kind: string;
      segments: { priceMinor: number }[][];
    }[];
  }).buildChartPriceSeries;
  assert.equal(typeof buildPriceSeries, "function");
  if (!buildPriceSeries) return;

  const listingOption = {
    total_price: 6.29,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const twoUnitOffer = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const priorListingOption = { ...listingOption, total_price: 7.29 };
  const priorTwoUnitOffer = { ...twoUnitOffer, total_price: 12.58, unit_price: 1.26 };
  const series = buildPriceSeries([
    {
      ...observation("2026-12-26T15:46:00Z", 1258),
      price_options: [priorListingOption, priorTwoUnitOffer],
    },
    {
      ...observation("2026-12-27T15:46:00Z", 1058),
      price_options: [listingOption, twoUnitOffer],
    },
  ]);
  const listing = series.find(item => item.kind === "listing");

  assert.deepEqual(listing?.segments.flat().map(point => point.priceMinor), [729, 629],
    "product 029145081064 uses the one-unit total, not the two-unit offer total");
  assert.deepEqual(
    series.filter(item => item.kind === "offer-total").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[1258, 1058]],
  );
  assert.deepEqual(
    series.filter(item => item.kind === "offer-per-item").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[629, 529]],
  );
  assert.deepEqual(
    series.filter(item => item.kind === "explicit-unit-basis").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[126, 106]],
  );
  assert.equal(series.some(item => item.kind === "option-total"), false,
    "the min-buy-1 total is not drawn a second time as an option total");
  assert.deepEqual(series.find(item => item.kind === "moving-average-7")?.segments.flat().map(point => point.priceMinor), [729, 679]);
  assert.deepEqual(series.find(item => item.kind === "moving-average-14")?.segments.flat().map(point => point.priceMinor), [729, 679]);

  const fallback = buildPriceSeries([{
    ...observation("2026-12-27T15:46:00Z", 1058),
    price_options: [twoUnitOffer],
  }]);
  assert.deepEqual(fallback.find(item => item.kind === "listing")?.segments.flat().map(point => point.priceMinor), [1058],
    "without a min-buy-1 option the current listing price remains the fallback");
  assert.deepEqual(fallback.find(item => item.kind === "moving-average-7")?.segments.flat().map(point => point.priceMinor), [1058]);
  assert.deepEqual(
    fallback.filter(item => item.kind === "offer-total").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[1058]],
  );
});

test("equivalent duplicate min-buy-1 options are suppressed from chart series", () => {
  const buildPriceSeries = (explorer as unknown as {
    buildChartPriceSeries?: (history: readonly ReturnType<typeof observation>[]) => {
      kind: string;
      segments: { priceMinor: number }[][];
    }[];
  }).buildChartPriceSeries;
  assert.equal(typeof buildPriceSeries, "function");
  if (!buildPriceSeries) return;

  const single = {
    total_price: 6.29,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const offer = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const series = buildPriceSeries([{
    ...observation("2025-04-01T10:00:00Z", 1058),
    price_options: [single, { ...single }, offer],
  }]);

  assert.deepEqual(series.find(item => item.kind === "listing")?.segments.flat().map(point => point.priceMinor), [629]);
  assert.deepEqual(series.filter(item => item.kind === "option-total"), [],
    "all min-buy-1 options identical to the selected listing option are suppressed");
  assert.deepEqual(series.filter(item => item.kind === "offer-total").map(item => item.segments.flat().map(point => point.priceMinor)), [[1058]]);
  assert.deepEqual(series.filter(item => item.kind === "offer-per-item").map(item => item.segments.flat().map(point => point.priceMinor)), [[529]]);
  assert.deepEqual(series.filter(item => item.kind === "explicit-unit-basis").map(item => item.segments.flat().map(point => point.priceMinor)), [[106]]);
});

test("selected min-buy-1 option is not duplicated while multi-buy totals remain plotted", () => {
  const buildPriceSeries = (explorer as unknown as {
    buildChartPriceSeries?: (history: readonly ReturnType<typeof observation>[]) => {
      kind: string;
      segments: { priceMinor: number }[][];
    }[];
  }).buildChartPriceSeries;
  assert.equal(typeof buildPriceSeries, "function");
  if (!buildPriceSeries) return;

  const matchingSingle = {
    total_price: 10.58,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const matchingOffer = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const distinctOffer = {
    total_price: 11.58,
    min_quantity: 2,
    unit_price: 1.16,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const series = buildPriceSeries([{
    ...observation("2025-04-01T10:00:00Z", 1058),
    price_options: [matchingSingle, matchingOffer, distinctOffer],
  }]);

  assert.deepEqual(series.find(item => item.kind === "listing")?.segments.flat().map(point => point.priceMinor), [1058]);
  assert.deepEqual(
    series.filter(item => item.kind === "option-total").map(item => item.segments.flat().map(point => point.priceMinor)),
    [],
    "the min-buy-1 total is already represented by the listing series",
  );
  assert.deepEqual(
    series.filter(item => item.kind === "offer-total").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[1058], [1158]],
    "both multi-buy totals remain plotted, including one equal to the listing",
  );
  assert.deepEqual(
    series.filter(item => item.kind === "offer-per-item").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[529], [579]],
  );
  assert.deepEqual(
    series.filter(item => item.kind === "explicit-unit-basis").map(item => item.segments.flat().map(point => point.priceMinor)),
    [[106], [116]],
  );
});

test("history with no available current listing prices has no chart segments", () => {
  assert.deepEqual(buildChartSegments([
    observation("2025-03-01T10:00:00Z", null),
    observation("2025-03-02T10:00:00Z", null),
  ]), []);
});

test("client-side product filtering handles accents, variants, codes, stores, empty queries, and no matches", () => {
  const products = [
    { store: "metro", product_code: "065633132115", name: "Céréales à la cannelle", isOffer: true },
    { store: "metro", product_code: "059749984287", name: "Yogourt Skyr nature 2 %", isOffer: false },
    { store: "iga", product_code: "000123", name: "Pommes rouges", isOffer: true },
  ] as Product[];

  assert.deepEqual(filterProducts(products, "cereales"), [products[0]]);
  assert.deepEqual(filterProducts(products, "yogurt skyr"), [products[1]]);
  assert.deepEqual(filterProducts(products, "059749984287"), [products[1]]);
  assert.deepEqual(filterProducts(products, "IGA"), [products[2]]);
  assert.deepEqual(filterProducts(products, ""), products);
  assert.deepEqual(filterProducts(products, "nothing matches"), []);
  assert.deepEqual(filterProducts(products, "", true), [products[0], products[2]]);
  assert.deepEqual(filterProducts(products, "cereales", true), [products[0]]);
});

test("daily history selection uses the latest timestamp in each UTC calendar day", () => {
  const deduplicate = (explorer as unknown as {
    deduplicateObservationsByUtcDay?: (history: readonly ReturnType<typeof observation>[]) => ReturnType<typeof observation>[];
  }).deduplicateObservationsByUtcDay;
  assert.equal(typeof deduplicate, "function", "daily observation selection is exposed for offer calculations and charts");
  if (!deduplicate) return;

  const history = [
    observation("2025-03-01T10:00:00Z", 100),
    observation("2025-03-01T23:00:00Z", 200),
    observation("2025-03-02T00:30:00+02:00", 250),
    observation("2025-03-01T22:45:00Z", 225),
    observation("2025-03-02T09:00:00Z", 300),
    observation("not-a-date", 999),
  ];

  assert.deepEqual(deduplicate(history).map(item => [item.observed_at, item.current_price_minor]), [
    ["2025-03-01T23:00:00Z", 200],
    ["2025-03-02T09:00:00Z", 300],
  ]);
});

test("offer classification combines current sale evidence, multi-buy options, and either rolling average", () => {
  const hasOffer = (explorer as unknown as {
    productHasOffer?: (product: Product, history: readonly ReturnType<typeof observation>[]) => boolean;
  }).productHasOffer;
  assert.equal(typeof hasOffer, "function", "offer status calculation is available to product filtering");
  if (!hasOffer) return;

  const emptyProduct = { product_code: "000123", name: "Apples", latest_price: null } as Product;
  assert.equal(hasOffer({
    ...emptyProduct,
    latest_price: { ...observation("2025-04-01T12:00:00Z", 500), on_sale: true },
  }, []), true, "explicit current on-sale evidence marks an offer");
  assert.equal(hasOffer({
    ...emptyProduct,
    latest_price: {
      ...observation("2025-04-01T12:00:00Z", 500),
      price_options: [{ total_price: 8, min_quantity: 2, unit_price: null, unit_price_basis: null, expires_at: null }],
    },
  }, []), true, "a valid current multi-buy option marks an offer");
  assert.equal(hasOffer({
    ...emptyProduct,
    latest_price: {
      ...observation("2025-04-01T12:00:00Z", 500),
      price_options: [{ total_price: 5, min_quantity: 1, unit_price: null, unit_price_basis: null, expires_at: null }],
    },
  }, []), false, "a single-unit option alone is not a multi-buy offer");

  const fourteenDays = Array.from({ length: 14 }, (_, index) => observation(
    `2025-03-${String(index + 1).padStart(2, "0")}T12:00:00Z`,
    index < 7 ? 1000 : index < 13 ? 500 : 700,
  ));
  const latest = fourteenDays.at(-1)!;
  assert.equal(hasOffer({ ...emptyProduct, latest_price: latest }, fourteenDays), true,
    "a current price below the 14-day average is an offer even when it exceeds the 7-day average");

  const sevenOnly = Array.from({ length: 14 }, (_, index) => observation(
    `2025-04-${String(index + 1).padStart(2, "0")}T12:00:00Z`,
    index < 7 ? 0 : index < 13 ? 1000 : 700,
  ));
  assert.equal(hasOffer({ ...emptyProduct, latest_price: sevenOnly.at(-1)! }, sevenOnly), true,
    "a current price below the 7-day average is an offer even when it exceeds the 14-day average");
  assert.equal(hasOffer({
    ...emptyProduct,
    latest_price: observation("2025-04-14T12:00:00Z", 1200),
  }, sevenOnly), false, "a price above both averages is not an offer");
});

test("offer classification uses the latest same-day history signal over stale snapshot evidence", () => {
  const hasOffer = (explorer as unknown as {
    productHasOffer?: (product: Product, history: readonly ReturnType<typeof observation>[]) => boolean;
  }).productHasOffer;
  assert.equal(typeof hasOffer, "function");
  if (!hasOffer) return;

  const staleOnSale = {
    product_code: "000123",
    name: "Apples",
    latest_price: { ...observation("2025-04-01T10:00:00Z", 500), on_sale: true },
  } as Product;
  const newerNoSale = { ...observation("2025-04-01T23:00:00Z", 500), on_sale: false };
  assert.equal(hasOffer(staleOnSale, [newerNoSale]), false,
    "a newer same-day source signal supersedes stale snapshot on-sale evidence");

  const staleMultiBuy = {
    ...staleOnSale,
    latest_price: {
      ...observation("2025-04-01T10:00:00Z", 500),
      price_options: [{ total_price: 8, min_quantity: 2, unit_price: null, unit_price_basis: null, expires_at: null }],
    },
  } as Product;
  assert.equal(hasOffer(staleMultiBuy, [{ ...newerNoSale, price_options: [] }]), false,
    "a newer same-day observation without a multi-buy option supersedes stale snapshot options");
});

test("daily chart series plot both moving averages without retaining duplicate-day prices", () => {
  const buildPriceSeries = (explorer as unknown as {
    buildChartPriceSeries?: (history: readonly ReturnType<typeof observation>[]) => {
      kind: string;
      segments: { observedAt: string; priceMinor: number }[][];
    }[];
  }).buildChartPriceSeries;
  assert.equal(typeof buildPriceSeries, "function");
  if (!buildPriceSeries) return;

  const history = Array.from({ length: 14 }, (_, index) => observation(
    `2025-03-${String(index + 1).padStart(2, "0")}T12:00:00Z`,
    index < 7 ? 1000 : index < 13 ? 500 : 700,
  ));
  history.splice(4, 0, observation("2025-03-05T23:00:00Z", 800));
  const series = buildPriceSeries(history);
  const listing = series.find(item => item.kind === "listing");
  const sevenDay = series.find(item => item.kind === "moving-average-7");
  const fourteenDay = series.find(item => item.kind === "moving-average-14");

  assert.equal(listing?.segments.flat().length, 14, "only one listing per UTC day is plotted");
  assert.equal(sevenDay?.segments.flat().length, 14);
  assert.equal(fourteenDay?.segments.flat().length, 14);
  assert.deepEqual(sevenDay?.segments.flat().at(-1)?.priceMinor, 529);
  assert.deepEqual(fourteenDay?.segments.flat().at(-1)?.priceMinor, 750);
});

test("chart visibility reveals its SVG by removing the hidden attribute", () => {
  type VisibilityTarget = {
    setAttribute(name: string, value: string): void;
    removeAttribute(name: string): void;
  };
  const setChartVisibility = (explorer as unknown as {
    setChartVisibility?: (chart: VisibilityTarget, visible: boolean) => void;
  }).setChartVisibility;
  assert.equal(typeof setChartVisibility, "function", "SVG visibility behavior is implemented");
  if (!setChartVisibility) return;

  const attributes = new Set(["hidden"]);
  const chart = {
    setAttribute(name: string) { attributes.add(name); },
    removeAttribute(name: string) { attributes.delete(name); },
  };
  setChartVisibility(chart, true);
  assert.equal(attributes.has("hidden"), false, "visible SVG is not left hidden");
  setChartVisibility(chart, false);
  assert.equal(attributes.has("hidden"), true, "empty-state SVG is hidden again");
});

test("navigation toggle updates its collapsed state and accessible label", () => {
  type Shell = { classList: { toggle(name: string): boolean } };
  type ToggleButton = {
    addEventListener(type: "click", listener: () => void): void;
    setAttribute(name: string, value: string): void;
    querySelector(selector: string): { textContent: string } | null;
  };
  const bindNavigationToggle = (explorer as unknown as {
    bindNavigationToggle?: (shell: Shell, button: ToggleButton) => void;
  }).bindNavigationToggle;
  assert.equal(typeof bindNavigationToggle, "function", "navigation toggle behavior is implemented");
  if (!bindNavigationToggle) return;

  const classes = new Set<string>();
  const shell = {
    classList: {
      toggle(name: string) {
        if (classes.has(name)) classes.delete(name);
        else classes.add(name);
        return classes.has(name);
      },
    },
  };
  const attributes = new Map([[
    "aria-expanded", "true",
  ], ["aria-label", "Collapse navigation"]]);
  const label = { textContent: "Collapse navigation" };
  let click: (() => void) | undefined;
  const button = {
    addEventListener(_type: "click", listener: () => void) { click = listener; },
    setAttribute(name: string, value: string) { attributes.set(name, value); },
    querySelector(selector: string) { return selector === ".collapse-label" ? label : null; },
  };

  bindNavigationToggle(shell, button);
  assert.ok(click, "native button click handler is registered");
  click?.();
  assert.equal(attributes.get("aria-expanded"), "false");
  assert.equal(attributes.get("aria-label"), "Expand navigation");
  assert.equal(label.textContent, "Expand navigation");
  assert.equal(classes.has("is-collapsed"), true);

  click?.();
  assert.equal(attributes.get("aria-expanded"), "true");
  assert.equal(attributes.get("aria-label"), "Collapse navigation");
  assert.equal(label.textContent, "Collapse navigation");
  assert.equal(classes.has("is-collapsed"), false);
});
