import assert from "node:assert/strict";
import test from "node:test";
import * as explorer from "../src/explorer.ts";
import { buildChartSegments, formatListingPrice } from "../src/explorer.ts";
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

test("history with no available current listing prices has no chart segments", () => {
  assert.deepEqual(buildChartSegments([
    observation("2025-03-01T10:00:00Z", null),
    observation("2025-03-02T10:00:00Z", null),
  ]), []);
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
