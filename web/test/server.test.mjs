import assert from "node:assert/strict";
import test from "node:test";
import { createDevServer, DEV_HOST, DEV_PORT } from "../server.mjs";

test("development UI is pinned to the exact loopback origin allowed by the API", () => {
  assert.equal(DEV_HOST, "127.0.0.1");
  assert.equal(DEV_PORT, 5173);
});

test("development server serves the product route and type-stripped app only", async () => {
  const server = createDevServer();
  await new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(0, DEV_HOST, resolve);
  });
  const address = server.address();
  assert.ok(address && typeof address !== "string");
  const origin = `http://${DEV_HOST}:${address.port}`;

  try {
    const page = await fetch(`${origin}/product-explorer`);
    assert.equal(page.status, 200);
    assert.match(page.headers.get("content-type") ?? "", /text\/html/);
    const connectSrcDirectives = (page.headers.get("content-security-policy") ?? "")
      .split(";")
      .map(directive => directive.trim())
      .filter(directive => directive.startsWith("connect-src "));
    assert.deepEqual(connectSrcDirectives, [
      "connect-src 'self' http://127.0.0.1:8765 http://127.0.0.1:8766",
    ]);
    const favicon = await fetch(`${origin}/favicon.svg`);
    assert.equal(favicon.status, 200);
    assert.match(favicon.headers.get("content-type") ?? "", /image\/svg\+xml/);
    assert.match(await favicon.text(), /<svg/);
    const legacyFavicon = await fetch(`${origin}/favicon.ico`);
    assert.equal(legacyFavicon.status, 200);
    assert.match(legacyFavicon.headers.get("content-type") ?? "", /image\/svg\+xml/);

    const html = await page.text();
    assert.match(html, /Product explorer/);
    assert.match(html, /<link rel="icon" href="\/favicon\.svg">/);
    assert.doesNotMatch(html, /href="data:image\/svg\+xml,/);
    assert.doesNotMatch(html, /href="\/favicon\.ico"/);
    const navTogglePosition = html.indexOf('id="nav-toggle"');
    const workspaceNavPosition = html.indexOf('<nav class="workspace-nav" id="workspace-navigation"');
    assert.ok(navTogglePosition >= 0 && navTogglePosition < workspaceNavPosition,
      "collapse toggle stays near the sidebar top, before its navigation links");

    const stylesResponse = await fetch(`${origin}/styles.css`);
    assert.equal(stylesResponse.status, 200);
    const styles = await stylesResponse.text();
    assert.match(styles, /\.chart-svg \{ display: block; width: 100%; height: 218px; overflow: visible; \}/);
    assert.match(styles, /@media \(max-width: 760px\)[\s\S]*?\.chart-svg \{ height: 190px; \}/);

    const app = await fetch(`${origin}/src/main.js`);
    assert.equal(app.status, 200);
    const javascript = await app.text();
    assert.match(javascript, /http:\/\/127\.0\.0\.1:8765/);
    assert.match(javascript, /credentials: "omit"/);
    assert.doesNotMatch(javascript, /type PriceObservation/);

    const unavailable = await fetch(`${origin}/README.md`);
    assert.equal(unavailable.status, 404);
    const write = await fetch(`${origin}/product-explorer`, { method: "POST" });
    assert.equal(write.status, 405);
  } finally {
    await new Promise((resolve, reject) => server.close(error => error ? reject(error) : resolve()));
  }
});
