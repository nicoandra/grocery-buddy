import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { stripTypeScriptTypes } from "node:module";
import { fileURLToPath } from "node:url";
import test from "node:test";

const indexPath = new URL("../index.html", import.meta.url);
const mainPath = new URL("../src/main.ts", import.meta.url);
const explorerPath = new URL("../src/explorer.ts", import.meta.url);
const stylesPath = new URL("../styles.css", import.meta.url);
const indexHtml = await readFile(indexPath, "utf8");
const stylesCss = await readFile(stylesPath, "utf8");
const mainSource = stripTypeScriptTypes(await readFile(mainPath, "utf8"), { mode: "strip" })
  .replace('from "./explorer.js"', `from "${explorerPath.href}"`);
let mountNumber = 0;

class FakeElement {
  constructor(tagName = "div", attributes = {}) {
    this.tagName = tagName.toUpperCase();
    this.attributes = new Map(Object.entries(attributes));
    this.children = [];
    this.listeners = new Map();
    this._text = "";
    this.className = this.attributes.get("class") ?? "";
    this.hidden = this.attributes.has("hidden");
    this.disabled = this.attributes.has("disabled");
    this.checked = this.attributes.has("checked");
    this.value = this.attributes.get("value") ?? "";
    this.dataset = {};
    this.style = {};
    this.boundingClientRect = { width: 760, height: 218 };
    this.classList = {
      toggle: name => {
        const classes = new Set(this.className.split(/\s+/).filter(Boolean));
        const enabled = !classes.has(name);
        if (enabled) classes.add(name);
        else classes.delete(name);
        this.className = [...classes].join(" ");
        return enabled;
      },
      add: name => {
        const classes = new Set(this.className.split(/\s+/).filter(Boolean));
        classes.add(name);
        this.className = [...classes].join(" ");
      },
      contains: name => this.className.split(/\s+/).includes(name),
    };
  }

  set textContent(value) {
    this._text = String(value ?? "");
    this.children = [];
  }

  get textContent() {
    return this._text + this.children.map(child => child.textContent ?? "").join("");
  }

  setAttribute(name, value) {
    this.attributes.set(name, String(value));
  }

  removeAttribute(name) {
    this.attributes.delete(name);
  }

  getAttribute(name) {
    return this.attributes.get(name) ?? null;
  }

  append(...nodes) {
    this.children.push(...nodes);
  }

  replaceChildren(...nodes) {
    this._text = "";
    this.children = [...nodes];
  }

  addEventListener(type, listener) {
    const listeners = this.listeners.get(type) ?? [];
    listeners.push(listener);
    this.listeners.set(type, listeners);
  }

  dispatch(type) {
    for (const listener of this.listeners.get(type) ?? []) listener({ target: this, currentTarget: this });
  }

  click() {
    if (!this.disabled) this.dispatch("click");
  }

  querySelector() {
    return null;
  }

  getBoundingClientRect() {
    return this.boundingClientRect;
  }

  setBoundingClientRect(width, height) {
    this.boundingClientRect = { width, height };
  }
}

const resizeObservers = new Set();

class FakeResizeObserver {
  constructor(callback) {
    this.callback = callback;
    this.targets = new Set();
  }

  observe(target) {
    this.targets.add(target);
    resizeObservers.add(this);
  }

  trigger() {
    this.callback([...this.targets].map(target => ({
      target,
      contentRect: target.getBoundingClientRect(),
    })), this);
  }
}

function makeDocument() {
  const elements = new Map();
  for (const match of indexHtml.matchAll(/<([a-z][\w-]*)\b([^>]*)>/gi)) {
    const [, tagName, rawAttributes] = match;
    const id = /\bid="([^"]+)"/.exec(rawAttributes)?.[1];
    if (!id) continue;
    const attributes = {};
    for (const attribute of rawAttributes.matchAll(/([\w-]+)(?:="([^"]*)")?/g)) {
      attributes[attribute[1]] = attribute[2] ?? "";
    }
    elements.set(id, new FakeElement(tagName, attributes));
  }
  return {
    getElementById: id => elements.get(id) ?? null,
    createElement: tagName => new FakeElement(tagName),
    createElementNS: (_namespace, tagName) => new FakeElement(tagName),
  };
}

function clone(value) {
  return JSON.parse(JSON.stringify(value));
}

function jsonResponse(body, status = 200) {
  return {
    ok: status >= 200 && status < 300,
    status,
    async json() { return clone(body); },
  };
}

function createApis({
  failNextWishlistWrite = false,
  failWishlistRefreshAfterPut = false,
  failWishlistRefreshAfterOffer = false,
  failFirstProductHistoryRequest = false,
  extraProducts = [],
  monitorCurrentPriceMinor = 479,
  monitorProductCode = "000123",
  monitorPriceOptions = [],
  monitorHistory = null,
  initialWishlistItem = null,
  initialSimulatedCartItems = [],
  eligibleSimulatedCartQuantities = [],
  failNextSimulatedCartMove = false,
} = {}) {
  const calls = [];
  const productCode = monitorProductCode;
  let latestObservationId = 71;
  let latestObservedAt = "2025-04-01T12:00:00Z";
  let item = initialWishlistItem === null ? null : clone(initialWishlistItem);
  let simulatedCartItems = clone(initialSimulatedCartItems);
  let nextBatchId = 1;
  let shouldFailWrite = failNextWishlistWrite;
  let shouldFailRefreshAfterPut = failWishlistRefreshAfterPut;
  let shouldFailRefreshAfterOffer = failWishlistRefreshAfterOffer;
  let shouldFailNextWishlistListRead = false;
  let shouldFailSimulatedCartMove = failNextSimulatedCartMove;
  let shouldFailProductHistoryRequest = failFirstProductHistoryRequest;
  const defaults = new Map();
  const batches = [];
  const product = () => ({
    product_code: productCode,
    name: "Organic Gala apples",
    sources: ["favorites"],
    first_seen_at: "2025-03-01T12:00:00Z",
    last_seen_at: latestObservedAt,
    latest_price: {
      current_price_minor: monitorCurrentPriceMinor,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: latestObservedAt,
      price_options: clone(monitorPriceOptions),
    },
  });
  const history = () => monitorHistory === null ? [{
    current_price_minor: monitorCurrentPriceMinor,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
    observed_at: latestObservedAt,
    price_options: clone(monitorPriceOptions),
  }] : clone(monitorHistory);
  const identityKey = (store, code) => `${store}\u0000${code}`;
  const currentItem = () => {
    if (!item) return null;
    const currentBatch = batches.find(batch => batch.observation_id === latestObservationId);
    const matchingRules = [];
    if (item.mode === "when_convenient" && currentBatch) {
      const offer = currentBatch.offers[0];
      for (const rule of item.rules) {
        if (!rule.enabled) continue;
        const saving = offer.single_unit_baseline_minor * offer.intended_quantity - offer.offer_total_minor;
        const matches = rule.method === "target_total"
          ? rule.currency === offer.currency && offer.offer_total_minor <= rule.threshold_minor
          : rule.method === "savings"
            ? rule.threshold_percent !== null
              && saving * 100 >= Number(rule.threshold_percent) * offer.single_unit_baseline_minor * offer.intended_quantity
            : false;
        if (matches) {
          matchingRules.push({
            rule,
            rule_key: `${rule.method}-test-key`,
            observation_id: latestObservationId,
            observed_at: latestObservedAt,
            details: {
              method: rule.method,
              observation_id: latestObservationId,
              intended_quantity: offer.intended_quantity,
              offer_total_minor: offer.offer_total_minor,
              currency: offer.currency,
            },
          });
        }
      }
    }
    return {
      ...clone(item),
      current_observation_id: latestObservationId,
      current_offer_batch_id: currentBatch?.batch_id ?? null,
      offer_batches: batches.map(batch => ({
        ...clone(batch),
        is_current: batch.observation_id === latestObservationId,
      })),
      readiness: {
        ready: item.mode === "add_now" || matchingRules.length > 0,
        matching_rules: matchingRules,
        new_alerts: [],
      },
    };
  };

  async function fetchLocal(input, init = {}) {
    const url = new URL(String(input));
    const method = (init.method ?? "GET").toUpperCase();
    const body = typeof init.body === "string" ? JSON.parse(init.body) : null;
    calls.push({ origin: url.origin, pathname: url.pathname, method, body });

    if (url.origin === "http://127.0.0.1:8765") {
      if (method !== "GET") return jsonResponse({ error: "method_not_allowed" }, 405);
      if (url.pathname === "/api/products") return jsonResponse({ products: [product(), ...clone(extraProducts)] });
      if (url.pathname === `/api/products/${productCode}/history`) {
        if (shouldFailProductHistoryRequest) {
          shouldFailProductHistoryRequest = false;
          return jsonResponse({ error: "transient_history_failure" }, 503);
        }
        return jsonResponse({ product_code: productCode, history: history() });
      }
      return jsonResponse({ error: "not_found" }, 404);
    }
    if (url.origin !== "http://127.0.0.1:8766") {
      throw new Error(`Unexpected external request to ${url.origin}`);
    }

    const path = url.pathname.split("/").map(segment => decodeURIComponent(segment));
    if (method === "GET" && url.pathname === "/api/simulated-cart") {
      return jsonResponse({ items: clone(simulatedCartItems) });
    }
    if (method === "POST" && path.length === 6 && path[1] === "api" && path[2] === "wishlist" && path[5] === "simulated-cart") {
      if (shouldFailSimulatedCartMove) {
        shouldFailSimulatedCartMove = false;
        return jsonResponse({ error: "database_unavailable" }, 503);
      }
      if (!item || item.store !== path[3] || item.product_code !== path[4]) {
        return jsonResponse({ error: "wishlist_item_not_found" }, 404);
      }
      if (!currentItem().readiness.ready) return jsonResponse({ error: "wishlist_item_not_ready" }, 409);
      if (eligibleSimulatedCartQuantities.length > 1 && body?.effective_quantity === undefined) {
        return jsonResponse({
          error: "quantity_choice_required",
          eligible_quantities: clone(eligibleSimulatedCartQuantities),
        }, 409);
      }
      const effectiveQuantity = body?.effective_quantity ?? eligibleSimulatedCartQuantities[0] ?? item.desired_quantity;
      if (eligibleSimulatedCartQuantities.length && !eligibleSimulatedCartQuantities.includes(effectiveQuantity)) {
        return jsonResponse({ error: "invalid_quantity_choice" }, 400);
      }
      const moved = {
        store: item.store,
        product_code: item.product_code,
        desired_quantity: item.desired_quantity,
        effective_quantity: effectiveQuantity,
      };
      simulatedCartItems.push(moved);
      item = null;
      return jsonResponse({ item: moved });
    }
    if (method === "GET" && url.pathname === "/api/wishlist") {
      if (shouldFailNextWishlistListRead) {
        shouldFailNextWishlistListRead = false;
        return jsonResponse({ error: "database_unavailable" }, 503);
      }
      return jsonResponse({ items: currentItem() ? [currentItem()] : [] });
    }
    if (method === "GET" && path.length === 6 && path[1] === "api" && path[2] === "wishlist" && path[5] === "rules") {
      return jsonResponse({ rules: clone(defaults.get(identityKey(path[3], path[4])) ?? null) });
    }
    if (method === "PUT" && url.pathname === "/api/wishlist") {
      if (shouldFailWrite) {
        shouldFailWrite = false;
        return jsonResponse({ error: "database_unavailable" }, 503);
      }
      item = clone(body);
      if (item.mode === "when_convenient") defaults.set(identityKey(item.store, item.product_code), clone(item.rules));
      if (shouldFailRefreshAfterPut) {
        shouldFailRefreshAfterPut = false;
        shouldFailNextWishlistListRead = true;
      }
      return jsonResponse({ item });
    }
    if (method === "DELETE" && path.length === 5 && path[1] === "api" && path[2] === "wishlist") {
      const [store, code] = [path[3], path[4]];
      if (!item || item.store !== store || item.product_code !== code) {
        return jsonResponse({ error: "wishlist_item_not_found" }, 404);
      }
      item = null;
      return jsonResponse({ removed: true });
    }
    if (method === "POST" && path.length === 6 && path[1] === "api" && path[2] === "wishlist" && path[5] === "offers") {
      const batch = {
        batch_id: nextBatchId++,
        store: path[3],
        product_code: path[4],
        observation_id: body.observation_id,
        recorded_at: "2025-04-01T12:05:00Z",
        offers: body.offers.map((offer, position) => ({
          position,
          intended_quantity: offer.minimum_quantity * Math.ceil(item.desired_quantity / offer.minimum_quantity),
          ...offer,
        })),
      };
      batches.push(batch);
      if (shouldFailRefreshAfterOffer) {
        shouldFailRefreshAfterOffer = false;
        shouldFailNextWishlistListRead = true;
      }
      return jsonResponse({ batch: { batch_id: batch.batch_id, observation_id: batch.observation_id } }, 201);
    }
    return jsonResponse({ error: "not_found" }, 404);
  }

  return {
    calls,
    fetch: fetchLocal,
    currentItem: () => clone(item),
    simulatedCartItems: () => clone(simulatedCartItems),
    offerBatches: () => clone(batches),
    setLatestObservation(id, observedAt) {
      latestObservationId = id;
      latestObservedAt = observedAt;
    },
  };
}

async function settle() {
  for (let index = 0; index < 12; index++) await Promise.resolve();
  await new Promise(resolve => setImmediate(resolve));
}

async function mount(options, chartViewport = { width: 760, height: 218 }) {
  const document = makeDocument();
  resizeObservers.clear();
  for (const id of ["price-chart", "unit-price-chart"]) {
    element(document, id).setBoundingClientRect(chartViewport.width, chartViewport.height);
  }
  const apis = createApis(options);
  globalThis.document = document;
  globalThis.fetch = apis.fetch;
  globalThis.ResizeObserver = FakeResizeObserver;
  const source = `${mainSource}\n//# sourceURL=product-flow-${++mountNumber}.mjs`;
  await import(`data:text/javascript;base64,${Buffer.from(source).toString("base64")}`);
  await settle();
  return {
    document,
    apis,
    resizeCharts() {
      for (const observer of resizeObservers) observer.trigger();
    },
  };
}

function element(document, id) {
  const result = document.getElementById(id);
  assert.ok(result, `expected Product Explorer element #${id}`);
  return result;
}

function setValue(document, id, value) {
  const control = element(document, id);
  control.value = String(value);
  control.dispatch("input");
  return control;
}

function setChecked(document, id, checked) {
  const control = element(document, id);
  control.checked = checked;
  control.dispatch("change");
  return control;
}

function click(document, id) {
  element(document, id).click();
}

function fillRuleDefaults(document, { target = "17.00", savings = "15", historyDrop = "8" } = {}) {
  setChecked(document, "rule-target-total-enabled", true);
  setValue(document, "rule-target-total-threshold", target);
  setValue(document, "rule-target-total-currency", "CAD");
  setChecked(document, "rule-savings-enabled", true);
  setValue(document, "rule-savings-threshold", savings);
  setChecked(document, "rule-history-drop-enabled", true);
  setValue(document, "rule-history-drop-threshold", historyDrop);
}

function selectMode(document, mode) {
  setChecked(document, "wishlist-mode-add-now", mode === "add_now");
  setChecked(document, "wishlist-mode-convenient", mode === "when_convenient");
}

test("ready wishlist items move only by explicit action into a local simulated cart", async () => {
  const { document, apis } = await mount({
    initialWishlistItem: {
      store: "metro",
      product_code: "000123",
      desired_quantity: 2,
      mode: "add_now",
      rules: [],
    },
    eligibleSimulatedCartQuantities: [4],
  });

  element(document, "simulated-cart-panel");
  assert.match(indexHtml, /Local simulated cart/);
  assert.match(indexHtml, /Simulation only\. This does not change Metro/);
  assert.equal(element(document, "simulated-cart-move-button").hidden, false);
  assert.equal(element(document, "simulated-cart-quantity-choice").hidden, true);
  assert.deepEqual(apis.simulatedCartItems(), []);
  assert.equal(apis.calls.some(call => call.method === "POST" && call.pathname.endsWith("/simulated-cart")), false);

  click(document, "simulated-cart-move-button");
  await settle();

  assert.equal(apis.currentItem(), null);
  assert.deepEqual(apis.simulatedCartItems(), [{
    store: "metro",
    product_code: "000123",
    desired_quantity: 2,
    effective_quantity: 4,
  }]);
  assert.match(element(document, "simulated-cart-items").textContent, /desired quantity: 2.*effective quantity: 4/i);
  assert.match(element(document, "monitor-favorite").textContent, /Present · monitor favorite/);
  assert.equal(apis.calls.filter(call => call.method === "POST" && call.pathname.endsWith("/simulated-cart")).length, 1);
  assert.equal(apis.calls.filter(call => call.origin === "http://127.0.0.1:8765").every(call => call.method === "GET"), true);
});

test("different effective offer quantities require a user choice before local cart persistence", async () => {
  const { document, apis } = await mount({
    initialWishlistItem: {
      store: "metro",
      product_code: "000123",
      desired_quantity: 2,
      mode: "add_now",
      rules: [],
    },
    eligibleSimulatedCartQuantities: [2, 4],
  });

  click(document, "simulated-cart-move-button");
  await settle();

  const choice = element(document, "simulated-cart-quantity-choice");
  const moveButton = element(document, "simulated-cart-move-button");
  assert.equal(choice.hidden, false);
  assert.match(element(document, "simulated-cart-quantity").textContent, /2 units.*4 units/);
  assert.equal(moveButton.disabled, true);
  assert.equal(apis.simulatedCartItems().length, 0);
  assert.notEqual(apis.currentItem(), null);

  const quantity = element(document, "simulated-cart-quantity");
  quantity.value = "4";
  quantity.dispatch("change");
  assert.equal(moveButton.disabled, false);
  click(document, "simulated-cart-move-button");
  await settle();

  assert.deepEqual(apis.simulatedCartItems(), [{
    store: "metro",
    product_code: "000123",
    desired_quantity: 2,
    effective_quantity: 4,
  }]);
  assert.equal(apis.currentItem(), null);
  assert.deepEqual(
    apis.calls.filter(call => call.method === "POST" && call.pathname.endsWith("/simulated-cart")).map(call => call.body),
    [{}, { effective_quantity: 4 }],
  );
});

test("waiting wishlist items stay waiting and cannot be moved to the local simulated cart", async () => {
  const { document, apis } = await mount({ initialWishlistItem: {
    store: "metro",
    product_code: "000123",
    desired_quantity: 3,
    mode: "when_convenient",
    rules: [],
  } });

  assert.match(element(document, "wishlist-readiness").textContent, /Waiting · When in a deal/);
  assert.equal(element(document, "simulated-cart-move-button").hidden, true);
  click(document, "simulated-cart-move-button");
  await settle();

  assert.notEqual(apis.currentItem(), null);
  assert.deepEqual(apis.simulatedCartItems(), []);
  assert.equal(apis.calls.some(call => call.method === "POST" && call.pathname.endsWith("/simulated-cart")), false);
  assert.match(element(document, "monitor-favorite").textContent, /Present · monitor favorite/);
  assert.equal(apis.calls.filter(call => call.origin === "http://127.0.0.1:8765").every(call => call.method === "GET"), true);
});

test("unconfirmed local simulated-cart writes keep the wishlist item visible", async () => {
  const { document, apis } = await mount({
    failNextSimulatedCartMove: true,
    initialWishlistItem: {
      store: "metro",
      product_code: "000123",
      desired_quantity: 2,
      mode: "add_now",
      rules: [],
    },
  });

  click(document, "simulated-cart-move-button");
  await settle();

  assert.notEqual(apis.currentItem(), null);
  assert.deepEqual(apis.simulatedCartItems(), []);
  assert.equal(element(document, "simulated-cart-error").hidden, false);
  assert.match(element(document, "wishlist-membership").textContent, /Saved locally/);
  assert.match(element(document, "monitor-favorite").textContent, /Present · monitor favorite/);
});

test("Product Explorer filters loaded products in place without issuing API requests", async () => {
  const { document, apis } = await mount({ extraProducts: [{
    product_code: "000456",
    name: "Pommes rouges",
    store: "iga",
    sources: ["favorites"],
    first_seen_at: "2025-03-01T12:00:00Z",
    last_seen_at: "2025-04-01T12:00:00Z",
    latest_price: null,
  }] });
  const search = element(document, "product-search");
  assert.equal(search.disabled, false, "the accessible in-place search is enabled");
  assert.match(indexHtml, /Filter loaded products by name, product code, or store/);
  const requestCount = apis.calls.length;

  setValue(document, "product-search", "organic");
  assert.match(element(document, "product-list").textContent, /Organic Gala apples/);
  assert.doesNotMatch(element(document, "product-list").textContent, /Pommes rouges/);
  setValue(document, "product-search", "000456");
  assert.match(element(document, "product-list").textContent, /Pommes rouges/);
  assert.doesNotMatch(element(document, "product-list").textContent, /Organic Gala apples/);
  setValue(document, "product-search", "IGA");
  assert.match(element(document, "product-list").textContent, /Pommes rouges/);
  setValue(document, "product-search", "not a loaded product");
  assert.match(element(document, "product-list").textContent, /No products match/);
  assert.equal(apis.calls.length, requestCount, "typing only filters the already-loaded snapshot");
});

test("Product Explorer keeps explicit multi-buy totals distinct in current and historical views", async () => {
  const singleUnit = {
    total_price: 6.29,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const multiBuy = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const { document, apis } = await mount({
    monitorCurrentPriceMinor: 1058,
    monitorProductCode: "029145081064",
    monitorPriceOptions: [multiBuy],
    monitorHistory: [{
      current_price_minor: 629,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-03-01T12:00:00Z",
      price_options: [singleUnit],
    }, {
      current_price_minor: 1058,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [multiBuy],
    }],
  });

  assert.ok(element(document, "selected-price").textContent.includes("CAD $10.58"));
  assert.ok(element(document, "product-list").textContent.includes("Offer total for minimum purchase 2 units"));
  assert.match(element(document, "selected-observed").textContent, /minimum purchase 2 units|offer total.*2 units/i);
  assert.ok(element(document, "selected-options").textContent.includes("Min. buy 2 units: CAD $10.58 total offer"));
  assert.ok(element(document, "selected-options").textContent.includes("CAD $1.06 / 100 g"));
  assert.equal(element(document, "selected-options").textContent.includes("CAD $5.29 / unit"), false);
  assert.ok(element(document, "observation-list").textContent.includes("Min. buy 2 units: CAD $10.58 total offer"));
  assert.ok(element(document, "observation-list").textContent.includes("Min. buy 1 unit: CAD $6.29"));
  assert.equal(element(document, "price-chart").getAttribute("hidden"), null);
  assert.match(element(document, "chart-legend").textContent, /Offer total · Min\. buy 2 units/);
  assert.match(element(document, "chart-legend").textContent, /Calculated per-item offer.*Min\. buy 2/);
  assert.doesNotMatch(element(document, "chart-legend").textContent, /Explicit unit basis/);
  assert.match(element(document, "unit-price-chart-legend").textContent, /Normalized unit-basis price · 100 g/);
  assert.match(indexHtml, /Listing and offer prices with 7-day and 14-day moving averages/);
  assert.match(indexHtml, /Explicit normalized unit-basis prices/);
  assert.match(indexHtml, /Chart points are captured monitor listings, explicit offer totals, calculated per-unit offers, or explicit unit bases—not prices paid or checkout records\./);
  assert.equal(element(document, "chart-empty").hidden, true);
  assert.equal(element(document, "unit-price-chart-empty").hidden, true);
  assert.equal(element(document, "observation-list").textContent.includes("CAD $5.29 / unit"), false);
  assert.match(element(document, "offer-current-evidence").textContent, /No current offer evidence/);
  assert.equal(apis.offerBatches().length, 0);
});

function assertChartViewportAspect(document, width, height) {
  const expectedViewBoxWidth = width * 240 / height;
  for (const id of ["price-chart", "unit-price-chart"]) {
    const chart = element(document, id);
    const [minX, minY, viewBoxWidth, viewBoxHeight] = chart.getAttribute("viewBox").split(" ").map(Number);
    const axis = chart.children.find(child => child.getAttribute("class") === "chart-axis");
    const markers = chart.children.filter(child => child.tagName === "CIRCLE");

    assert.equal(minX, 0);
    assert.equal(minY, 0);
    assert.equal(viewBoxHeight, 240);
    assert.ok(Math.abs(viewBoxWidth - expectedViewBoxWidth) < 0.01, `${id} viewBox matches its rendered viewport aspect`);
    assert.notEqual(chart.getAttribute("preserveAspectRatio"), "none");
    assert.equal(axis?.getAttribute("x1"), "64");
    assert.ok(Math.abs(Number(axis?.getAttribute("x2")) - (viewBoxWidth - 8)) < 0.01, `${id} plot bounds use the responsive width`);
    assert.ok(markers.length > 0, `${id} has circular markers to verify`);

    const scaleX = width / viewBoxWidth;
    const scaleY = height / viewBoxHeight;
    assert.ok(Math.abs(scaleX - scaleY) < 0.000001, `${id} marker width and height use the same scale`);
  }
}

test("detail charts match desktop and mobile viewport aspects and recalculate after resize", async () => {
  const unitBasisOption = {
    total_price: 5,
    min_quantity: 1,
    unit_price: 5,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const desktopViewport = { width: 1180, height: 218 };
  const mobileViewport = { width: 360, height: 190 };
  const { document, resizeCharts } = await mount({
    monitorHistory: [{
      current_price_minor: 500,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [unitBasisOption],
    }, {
      current_price_minor: 450,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-02T12:00:00Z",
      price_options: [unitBasisOption],
    }],
  }, desktopViewport);

  assertChartViewportAspect(document, desktopViewport.width, desktopViewport.height);
  const desktopViewBoxes = ["price-chart", "unit-price-chart"].map(id => element(document, id).getAttribute("viewBox"));
  for (const id of ["price-chart", "unit-price-chart"]) {
    element(document, id).setBoundingClientRect(mobileViewport.width, mobileViewport.height);
  }
  resizeCharts();

  assertChartViewportAspect(document, mobileViewport.width, mobileViewport.height);
  assert.notDeepEqual(
    ["price-chart", "unit-price-chart"].map(id => element(document, id).getAttribute("viewBox")),
    desktopViewBoxes,
    "both viewBoxes are recalculated when the rendered viewport changes",
  );
  assert.match(stylesCss, /\.chart-wrap\s*\{[^}]*width:\s*calc\(100% \+ 24px\);[^}]*margin-inline:\s*-12px;/s);
  assert.match(stylesCss, /\.chart-svg\s*\{[^}]*width:\s*100%;/s);
});

test("hidden graph series are removed from display by chart CSS", () => {
  assert.match(stylesCss, /\.chart-svg\s+\[hidden\]\s*\{\s*display:\s*none;\s*\}/s);
});

test("moving-average lines use a slightly transparent stroke", async () => {
  const history = Array.from({ length: 14 }, (_, index) => ({
    current_price_minor: 1000 - index * 10,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
    observed_at: `2025-03-${String(index + 1).padStart(2, "0")}T12:00:00Z`,
    price_options: [],
  }));
  const { document } = await mount({ monitorHistory: history });
  const averageLines = element(document, "price-chart").children.filter(child =>
    child.tagName === "PATH" && child.getAttribute("class")?.includes("chart-line-average"),
  );

  assert.equal(averageLines.length, 2, "both moving-average series render as lines");
  assert.ok(averageLines.every(line => line.style.opacity === "0.72"));
});

test("legend references are accessible buttons that toggle their matching series", async () => {
  const { document } = await mount({
    monitorHistory: [{
      current_price_minor: 500,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [],
    }, {
      current_price_minor: 450,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-02T12:00:00Z",
      price_options: [],
    }],
  });
  const button = element(document, "chart-legend").children[0]?.children[0];
  const seriesNodes = element(document, "price-chart").children.filter(child =>
    (child.tagName === "PATH" || child.tagName === "CIRCLE")
    && child.getAttribute("data-series-index") === "0",
  );
  const seriesLines = seriesNodes.filter(node => node.tagName === "PATH");
  const seriesMarkers = seriesNodes.filter(node => node.tagName === "CIRCLE");

  assert.equal(button?.tagName, "BUTTON");
  assert.equal(button?.getAttribute("type"), "button");
  assert.equal(button?.getAttribute("aria-pressed"), "true");
  assert.equal(button?.getAttribute("aria-label"), "Toggle Listing total · current listed price");
  assert.ok(seriesLines.length > 0, "the selected series includes at least one SVG path");
  assert.ok(seriesMarkers.length > 0, "the selected series includes at least one SVG marker");
  assert.doesNotMatch(button?.textContent ?? "", /Shown|Hidden/);
  assert.ok(seriesNodes.every(node => node.getAttribute("hidden") === null));
  button?.click();
  assert.equal(button?.getAttribute("aria-pressed"), "false");
  assert.doesNotMatch(button?.textContent ?? "", /Shown|Hidden/);
  assert.ok(seriesNodes.every(node => node.getAttribute("hidden") !== null));
  button?.click();
  assert.equal(button?.getAttribute("aria-pressed"), "true");
  assert.doesNotMatch(button?.textContent ?? "", /Shown|Hidden/);
  assert.ok(seriesNodes.every(node => node.getAttribute("hidden") === null));
});

test("each visible series has at most one marker per UTC day and keeps the latest observation", async () => {
  const multiBuy = {
    total_price: 9,
    min_quantity: 2,
    unit_price: 1.25,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const history = [{
    current_price_minor: 500,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
    observed_at: "2025-04-01T10:00:00Z",
    price_options: [multiBuy],
  }, {
    current_price_minor: 450,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
    observed_at: "2025-04-01T23:00:00Z",
    price_options: [multiBuy],
  }, {
    current_price_minor: 400,
    regular_price_minor: null,
    currency: "CAD",
    on_sale: null,
    source: "favorites",
    observed_at: "2025-04-02T12:00:00Z",
    price_options: [multiBuy],
  }];
  const { document } = await mount({ monitorHistory: history, monitorPriceOptions: [multiBuy] });
  const chartPoints = element(document, "price-chart").children.filter(child => child.tagName === "CIRCLE");
  const unitPoints = element(document, "unit-price-chart").children.filter(child => child.tagName === "CIRCLE");

  assert.ok(chartPoints.length > 0);
  for (const points of [chartPoints, unitPoints]) {
    const datesBySeries = new Map();
    for (const point of points) {
      const seriesIndex = point.getAttribute("data-series-index");
      const day = point.getAttribute("data-observed-day");
      const key = `${seriesIndex}:${day}`;
      assert.equal(datesBySeries.has(key), false, `series ${seriesIndex} has no duplicate marker for ${day}`);
      datesBySeries.set(key, point);
    }
  }
  const latestListingPoint = chartPoints.find(point => point.getAttribute("data-series-index") === "0"
    && point.getAttribute("data-observed-day") === "2025-04-01");
  assert.equal(latestListingPoint?.getAttribute("data-observed-at"), "2025-04-01T23:00:00Z");
  assert.equal(latestListingPoint?.children[0]?.textContent.includes("CAD $4.50"), true);
});

test("chart markers provide clear series labels plus date, amount, and price basis in their popup", async () => {
  const multiBuy = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const { document } = await mount({
    monitorPriceOptions: [multiBuy],
    monitorHistory: [{
      current_price_minor: 1058,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [multiBuy],
    }, {
      current_price_minor: 1000,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-02T12:00:00Z",
      price_options: [multiBuy],
    }],
  });
  const offerLegend = element(document, "chart-legend").textContent;
  const unitLegend = element(document, "unit-price-chart-legend").textContent;
  const offerPopups = element(document, "price-chart").children
    .filter(child => child.tagName === "CIRCLE")
    .map(circle => circle.children[0]?.textContent ?? "");
  const unitPopups = element(document, "unit-price-chart").children
    .filter(child => child.tagName === "CIRCLE")
    .map(circle => circle.children[0]?.textContent ?? "");

  assert.match(offerLegend, /Listing total · current listed price/);
  assert.match(offerLegend, /Offer total · Min\. buy 2 units/);
  assert.match(offerLegend, /Calculated per-item offer · Min\. buy 2 units/);
  assert.match(offerLegend, /7-day moving average/);
  assert.match(offerLegend, /14-day moving average/);
  assert.doesNotMatch(offerLegend, /Normalized unit-basis price/);
  assert.match(unitLegend, /Normalized unit-basis price · 100 g/);
  assert.ok(offerPopups.some(text => text.includes("Offer total")
    && text.includes("offer basis 100 g")
    && text.includes("Date: ")
    && text.includes("Amount: CAD $10.58")));
  assert.ok(unitPopups.some(text => text.includes("Normalized unit-basis price · 100 g")
    && text.includes("Date: ")
    && text.includes("Amount: CAD $1.06")));
});

test("all S7 copy is absent from the page and dynamic monitor status", async () => {
  const removedCopy = [
    "LISTING OBSERVATION\nNot a price paid",
    "Wishlist add, edit, and remove actions never change monitor source membership.",
    "Selected product · latest observation",
    "Listing observations, not checkout totals",
    "Local snapshot",
    "Read-only data",
    "Refresh is separate",
    "Read-only monitor snapshot",
  ];
  for (const text of removedCopy) {
    assert.equal(indexHtml.includes(text), false, `page markup does not include ${JSON.stringify(text)}`);
    assert.equal(mainSource.includes(text), false, `page behavior does not include ${JSON.stringify(text)}`);
  }
  const { document } = await mount();
  assert.doesNotMatch(element(document, "source-status").textContent, /Read-only monitor snapshot/);
});

test("Product Explorer plots min-buy-1 totals as listings and keeps multi-buy series distinct", async () => {
  const singleUnit = {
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
  const { document } = await mount({
    monitorCurrentPriceMinor: 1058,
    monitorProductCode: "029145081064",
    monitorPriceOptions: [singleUnit, firstOffer],
    monitorHistory: [{
      current_price_minor: 599,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-03-01T12:00:00Z",
      price_options: [singleUnit, firstOffer, secondOffer],
    }, {
      current_price_minor: 1058,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [singleUnit, firstOffer],
    }],
  });
  const chart = element(document, "price-chart");

  assert.equal(chart.getAttribute("hidden"), null);
  const legend = element(document, "chart-legend").textContent;
  assert.match(legend, /Listing total · current listed price/);
  assert.doesNotMatch(legend, /Single-unit option total/);
  assert.match(legend, /Offer total · Min\. buy 2 units · offer basis 100 g · option 1/);
  assert.match(legend, /Offer total · Min\. buy 2 units · offer basis 100 g · option 2/);
  assert.match(legend, /Calculated per-item offer · Min\. buy 2 units/);
  assert.match(legend, /7-day moving average/);
  assert.match(legend, /14-day moving average/);
  assert.doesNotMatch(legend, /Explicit unit basis/);
  assert.match(element(document, "unit-price-chart-legend").textContent, /Normalized unit-basis price · 100 g · Min\. buy 2 units/);
  const pointTitles = chart.children
    .filter(child => child.tagName === "CIRCLE")
    .map(circle => circle.children[0]?.textContent ?? "");
  assert.equal(pointTitles.length, 12, "listing, multi-buy offer, and daily-average values share the offer chart");
  assert.equal(pointTitles.filter(title => title.includes("Listing total") && title.includes("CAD $5.99")).length, 2,
    "the min-buy-1 total is shown through the listing series");
  assert.equal(pointTitles.some(title => title.includes("Single-unit option total")), false,
    "the min-buy-1 total is not duplicated as a separate option series");
  assert.equal(pointTitles.filter(title => title.includes("Offer total") && title.includes("CAD $10.58")).length, 2);
  assert.ok(pointTitles.some(title => title.includes("Offer total") && title.includes("CAD $12.00")));
  assert.ok(pointTitles.some(title => title.includes("Calculated per-item offer") && title.includes("CAD $5.29")));
  assert.equal(pointTitles.some(title => title.includes("Explicit unit basis")), false);
  const unitPointTitles = element(document, "unit-price-chart").children
    .filter(child => child.tagName === "CIRCLE")
    .map(circle => circle.children[0]?.textContent ?? "");
  assert.equal(unitPointTitles.length, 3, "normalized unit-basis values use a separate chart");
  assert.ok(unitPointTitles.some(title => title.includes("Normalized unit-basis price") && title.includes("CAD $1.06")));
  assert.equal(element(document, "chart-empty").hidden, true);
  assert.equal(element(document, "unit-price-chart-empty").hidden, true);
});

test("Product Explorer marks offers, filters to them, and deduplicates daily history before charts", async () => {
  const multiBuy = {
    total_price: 4.5,
    min_quantity: 2,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const extraProduct = (productCode, name, price, onSale = null, priceOptions = []) => ({
    product_code: productCode,
    name,
    store: "metro",
    sources: ["favorites"],
    first_seen_at: "2025-03-01T12:00:00Z",
    last_seen_at: "2025-04-01T12:00:00Z",
    latest_price: {
      current_price_minor: price,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: onSale,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: priceOptions,
    },
  });
  const { document } = await mount({
    monitorCurrentPriceMinor: 700,
    monitorProductCode: "000123",
    monitorHistory: [{
      current_price_minor: 1000,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-03-31T10:00:00Z",
      price_options: [],
    }, {
      current_price_minor: 900,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-03-31T23:00:00Z",
      price_options: [],
    }, {
      current_price_minor: 700,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: null,
      source: "favorites",
      observed_at: "2025-04-01T12:00:00Z",
      price_options: [],
    }],
    extraProducts: [
      extraProduct("000456", "Sale coffee", 899, true),
      extraProduct("000789", "Multi-buy pasta", 1000, null, [multiBuy]),
      extraProduct("000321", "Regular tea", 1200),
    ],
  });

  const offerFilter = element(document, "offers-only");
  assert.equal(offerFilter.checked, false);
  assert.match(element(document, "product-list").textContent, /Offer/);
  assert.match(element(document, "product-list").textContent, /Organic Gala apples/);
  assert.match(element(document, "product-list").textContent, /Sale coffee/);
  assert.match(element(document, "product-list").textContent, /Multi-buy pasta/);
  assert.match(element(document, "product-list").textContent, /Regular tea/);

  setChecked(document, "offers-only", true);
  assert.match(element(document, "product-list").textContent, /Organic Gala apples/);
  assert.match(element(document, "product-list").textContent, /Sale coffee/);
  assert.match(element(document, "product-list").textContent, /Multi-buy pasta/);
  assert.doesNotMatch(element(document, "product-list").textContent, /Regular tea/);
  assert.equal(element(document, "history-count").textContent, "2 observations");
  assert.doesNotMatch(element(document, "observation-list").textContent, /CAD \$10\.00/);
  assert.match(element(document, "observation-list").textContent, /CAD \$9\.00/);
  assert.match(element(document, "chart-legend").textContent, /7-day moving average/);
  assert.match(element(document, "chart-legend").textContent, /14-day moving average/);
  assert.doesNotMatch(element(document, "chart-legend").textContent, /Explicit unit basis/);
  assert.doesNotMatch(indexHtml, /LISTING OBSERVATION|Not a price paid/);
  assert.doesNotMatch(indexHtml, /Wishlist add, edit, and remove actions never change monitor source membership\./);
});

test("Product Explorer refreshes offer filtering after the preload fails and selection history retry succeeds", async () => {
  const { document, apis } = await mount({
    failFirstProductHistoryRequest: true,
    monitorCurrentPriceMinor: 479,
    monitorHistory: [{
      current_price_minor: 479,
      regular_price_minor: null,
      currency: "CAD",
      on_sale: true,
      source: "favorites",
      observed_at: "2025-04-01T23:00:00Z",
      price_options: [],
    }],
  });

  const historyRequests = apis.calls.filter(call =>
    call.origin === "http://127.0.0.1:8765" && call.pathname === "/api/products/000123/history",
  );
  assert.equal(historyRequests.length, 2, "failed status preload is retried by product selection");
  assert.match(element(document, "product-list").textContent, /Organic Gala apples.*Offer/);
  setChecked(document, "offers-only", true);
  assert.match(element(document, "product-list").textContent, /Organic Gala apples/);
  assert.equal(element(document, "history-count").textContent, "1 observation");
});

test("Product Explorer calculates per-unit offer price and savings from same-observation options", async () => {
  const singleUnit = {
    total_price: 5.99,
    min_quantity: 1,
    unit_price: null,
    unit_price_basis: null,
    expires_at: null,
  };
  const multiBuy = {
    total_price: 10.58,
    min_quantity: 2,
    unit_price: 1.06,
    unit_price_basis: { quantity: 100, unit: "g" },
    expires_at: null,
  };
  const { document } = await mount({
    monitorCurrentPriceMinor: 1058,
    monitorProductCode: "029145081064",
    monitorPriceOptions: [singleUnit, multiBuy],
  });
  const summary = element(document, "selected-options").textContent;

  assert.match(summary, /Min\. buy 1 unit: CAD \$5\.99/);
  assert.match(summary, /Min\. buy 2 units: CAD \$10\.58 total offer/);
  assert.match(summary, /Calculated per unit: CAD \$5\.29/);
  assert.match(summary, /Calculated savings: CAD \$1\.40 \(11\.69%\) vs\. 2 × CAD \$5\.99/);
  assert.match(summary, /Explicit unit basis: CAD \$1\.06 \/ 100 g/);

  const withoutBaseline = await mount({
    monitorCurrentPriceMinor: 1058,
    monitorProductCode: "029145081064",
    monitorPriceOptions: [multiBuy],
  });
  const unpairedSummary = element(withoutBaseline.document, "selected-options").textContent;
  assert.match(unpairedSummary, /Calculated per unit: CAD \$5\.29/);
  assert.match(unpairedSummary, /Explicit unit basis: CAD \$1\.06 \/ 100 g/);
  assert.doesNotMatch(unpairedSummary, /Calculated savings|%/);
});

test("Product Explorer labels raw listing amounts as unknown and unnormalized when option metadata is absent", async () => {
  const { document } = await mount({ monitorCurrentPriceMinor: 1058 });

  assert.equal(element(document, "selected-price").textContent, "CAD $10.58");
  assert.ok(element(document, "product-list").textContent.includes("Basis unknown / unnormalized"));
  assert.match(element(document, "selected-observed").textContent, /Basis unknown \/ unnormalized/);
  assert.match(element(document, "observation-list").textContent, /Basis unknown \/ unnormalized/);
});

test("Product Explorer uses S10 wishlist wording and preserves the stored quantity and mode values", async () => {
  assert.match(indexHtml, /<label class="field-label" for="desired-quantity">Minimum quantity to buy<\/label>/);
  assert.match(indexHtml, /<span>Next order<small>Ready immediately; move to the simulated cart only with its separate manual action\.<\/small><\/span>/);
  assert.match(indexHtml, /<span>When in a deal<small>Waits for any current matching rule, including a qualifying history drop\.<\/small><\/span>/);
  assert.match(indexHtml, /name="desired_quantity"/);
  assert.match(indexHtml, /id="wishlist-mode-add-now" type="radio" name="wishlist-mode" value="add_now"/);
  assert.match(indexHtml, /id="wishlist-mode-convenient" type="radio" name="wishlist-mode" value="when_convenient"/);

  const { document, apis } = await mount();
  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 3);
  selectMode(document, "add_now");
  click(document, "wishlist-save");
  await settle();
  assert.deepEqual(
    { desired_quantity: apis.currentItem().desired_quantity, mode: apis.currentItem().mode },
    { desired_quantity: 3, mode: "add_now" },
  );
  assert.match(element(document, "wishlist-summary").textContent, /Next order is ready immediately/);
  assert.match(element(document, "wishlist-summary").textContent, /does not move automatically to the simulated cart/);

  click(document, "wishlist-edit");
  setValue(document, "desired-quantity", 4);
  selectMode(document, "when_convenient");
  click(document, "wishlist-save");
  await settle();
  assert.deepEqual(
    { desired_quantity: apis.currentItem().desired_quantity, mode: apis.currentItem().mode },
    { desired_quantity: 4, mode: "when_convenient" },
  );
  assert.match(element(document, "wishlist-summary").textContent, /When in a deal waits for any current matching rule, including a qualifying history drop/);
  assert.ok(apis.calls.every(call => call.method !== "POST" || !call.pathname.endsWith("/simulated-cart")));
});

test("Product Explorer explicitly adds, edits, removes, and restores exact-identity rule defaults", async () => {
  const { document, apis } = await mount();
  const panel = document.getElementById("wishlist-panel");
  assert.ok(panel, "Product Explorer renders the local wishlist panel");

  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 3);
  selectMode(document, "when_convenient");
  fillRuleDefaults(document, { target: "16.50", savings: "14", historyDrop: "9" });
  setChecked(document, "rule-history-drop-enabled", false);
  click(document, "wishlist-save");
  await settle();

  assert.equal(apis.currentItem().store, "metro");
  assert.equal(apis.currentItem().product_code, "000123");
  assert.equal(apis.currentItem().desired_quantity, 3);
  assert.equal(apis.currentItem().mode, "when_convenient");
  assert.equal(apis.currentItem().rules.length, 3);
  assert.deepEqual(apis.currentItem().rules.map(rule => rule.enabled), [true, true, false]);
  assert.match(element(document, "wishlist-readiness").textContent, /Waiting/);

  click(document, "wishlist-edit");
  setValue(document, "desired-quantity", 5);
  selectMode(document, "add_now");
  click(document, "wishlist-save");
  await settle();
  assert.equal(apis.currentItem().desired_quantity, 5);
  assert.equal(apis.currentItem().mode, "add_now");
  assert.match(element(document, "wishlist-readiness").textContent, /Ready/);

  click(document, "wishlist-remove");
  await settle();
  assert.equal(apis.currentItem(), null);
  click(document, "wishlist-add");
  await settle();
  assert.equal(element(document, "rule-target-total-threshold").value, "16.50");
  assert.equal(element(document, "rule-savings-threshold").value, "14");
  assert.equal(element(document, "rule-history-drop-threshold").value, "9");
  assert.ok(apis.calls.some(call => call.pathname === "/api/wishlist/metro/000123/rules" && call.method === "GET"));

  selectMode(document, "when_convenient");
  click(document, "wishlist-save");
  await settle();
  assert.equal(apis.currentItem().rules[0].threshold_minor, 1650);
  assert.equal(apis.currentItem().rules[1].threshold_percent, "14");
  assert.equal(apis.currentItem().rules[2].threshold_percent, "9");
  assert.equal(apis.currentItem().rules[2].enabled, false);
});

test("Product Explorer distinguishes add-now from conditional readiness and current from historical offers", async () => {
  const { document, apis } = await mount();
  const panel = document.getElementById("wishlist-panel");
  assert.ok(panel, "Product Explorer renders the local wishlist panel");

  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 3);
  selectMode(document, "add_now");
  fillRuleDefaults(document);
  click(document, "wishlist-save");
  await settle();
  assert.match(element(document, "wishlist-readiness").textContent, /Ready/);
  assert.match(element(document, "wishlist-summary").textContent, /Next order/);

  click(document, "wishlist-edit");
  selectMode(document, "when_convenient");
  setChecked(document, "rule-target-total-enabled", false);
  setChecked(document, "rule-savings-enabled", true);
  setChecked(document, "rule-history-drop-enabled", false);
  click(document, "wishlist-save");
  await settle();
  assert.match(element(document, "wishlist-readiness").textContent, /Waiting/);

  setValue(document, "offer-minimum-quantity", 2);
  setValue(document, "offer-total", "16.00");
  setValue(document, "offer-baseline", "4.79");
  setValue(document, "offer-currency", "CAD");
  assert.match(element(document, "offer-intended-preview").textContent, /intended quantity: 4/);
  assert.match(element(document, "offer-intended-preview").textContent, /19\.16/);
  click(document, "offer-save");
  await settle();

  const offerWrite = apis.calls.find(call => call.method === "POST" && call.pathname.endsWith("/offers"));
  assert.ok(offerWrite);
  assert.equal(offerWrite.body.observation_id, 71);
  assert.equal(offerWrite.body.offers[0].minimum_quantity, 2);
  assert.equal(offerWrite.body.offers[0].offer_total_quantity, 4);
  assert.match(element(document, "wishlist-readiness").textContent, /Ready/);
  assert.match(element(document, "wishlist-alert").textContent, /Savings/);
  assert.match(element(document, "wishlist-alert").textContent, /71/);
  assert.match(element(document, "offer-current-evidence").textContent, /Current evidence/);

  apis.setLatestObservation(72, "2025-04-02T12:00:00Z");
  element(document, "product-list").children[0].children[0].click();
  await settle();
  assert.match(element(document, "offer-history").textContent, /Historical/);
  assert.match(element(document, "offer-current-evidence").textContent, /No current offer evidence/);
  assert.match(element(document, "wishlist-readiness").textContent, /Waiting/);
});

test("confirmed wishlist PUT with a failed list refresh keeps membership and marks readiness for refresh", async () => {
  const { document, apis } = await mount({ failWishlistRefreshAfterPut: true });
  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 3);
  selectMode(document, "when_convenient");
  fillRuleDefaults(document);
  click(document, "wishlist-save");
  await settle();

  const writeIndex = apis.calls.findIndex(call => call.method === "PUT" && call.pathname === "/api/wishlist");
  assert.ok(writeIndex >= 0);
  assert.deepEqual(apis.currentItem(), apis.calls[writeIndex].body);
  assert.ok(apis.calls.some((call, index) => index > writeIndex && call.method === "GET" && call.pathname === "/api/wishlist"));
  assert.match(element(document, "wishlist-membership").textContent, /Saved locally.*3/);
  assert.match(element(document, "wishlist-readiness").textContent, /refresh/i);
  assert.doesNotMatch(element(document, "wishlist-readiness").textContent, /^(Ready|Waiting)/);
  assert.match(element(document, "wishlist-write-error").textContent, /confirmed|saved/i);
  assert.doesNotMatch(element(document, "wishlist-write-error").textContent, /Wishlist save failed/i);
});

test("confirmed offer POST with a failed list refresh discourages duplicate submission", async () => {
  const { document, apis } = await mount({ failWishlistRefreshAfterOffer: true });
  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 3);
  selectMode(document, "when_convenient");
  fillRuleDefaults(document);
  click(document, "wishlist-save");
  await settle();

  setValue(document, "offer-minimum-quantity", 2);
  setValue(document, "offer-total", "16.00");
  setValue(document, "offer-baseline", "4.79");
  setValue(document, "offer-currency", "CAD");
  click(document, "offer-save");
  await settle();

  assert.equal(apis.offerBatches().length, 1);
  const postIndex = apis.calls.findIndex(call => call.method === "POST" && call.pathname.endsWith("/offers"));
  assert.ok(postIndex >= 0);
  assert.ok(apis.calls.some((call, index) => index > postIndex && call.method === "GET" && call.pathname === "/api/wishlist"));
  assert.match(element(document, "offer-current-evidence").textContent, /batch #1.*observation #71/i);
  assert.match(element(document, "offer-current-evidence").textContent, /refresh/i);
  assert.match(element(document, "wishlist-readiness").textContent, /refresh/i);
  assert.doesNotMatch(element(document, "wishlist-readiness").textContent, /^(Ready|Waiting)/);
  assert.equal(element(document, "offer-entry-form").hidden, true);
  assert.doesNotMatch(element(document, "offer-write-error").textContent, /Local offer save failed/i);
  assert.equal(apis.calls.filter(call => call.method === "POST" && call.pathname.endsWith("/offers")).length, 1);
});

test("rejected wishlist writes show feedback without optimistic state or non-local calls", async () => {
  const { document, apis } = await mount({ failNextWishlistWrite: true });
  const panel = document.getElementById("wishlist-panel");
  assert.ok(panel, "Product Explorer renders the local wishlist panel");

  click(document, "wishlist-add");
  setValue(document, "desired-quantity", 4);
  selectMode(document, "when_convenient");
  fillRuleDefaults(document);
  click(document, "wishlist-save");
  await settle();

  assert.equal(apis.currentItem(), null);
  assert.match(element(document, "wishlist-write-error").textContent, /503|unavailable|failed/i);
  assert.doesNotMatch(element(document, "wishlist-membership").textContent, /Saved locally/);
  assert.ok(apis.calls.every(call => ["http://127.0.0.1:8765", "http://127.0.0.1:8766"].includes(call.origin)));
  assert.ok(apis.calls.filter(call => call.origin === "http://127.0.0.1:8765").every(call => call.method === "GET"));
  assert.deepEqual(apis.calls.filter(call => call.origin === "http://127.0.0.1:8765").map(call => call.method), ["GET", "GET"]);
});
