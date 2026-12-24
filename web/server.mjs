import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { stripTypeScriptTypes } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
export const DEV_HOST = "127.0.0.1";
export const DEV_PORT = 5173;
const staticFiles = new Map([
  ["/", ["index.html", "text/html; charset=utf-8"]],
  ["/product-explorer", ["index.html", "text/html; charset=utf-8"]],
  ["/styles.css", ["styles.css", "text/css; charset=utf-8"]],
  ["/favicon.svg", ["favicon.svg", "image/svg+xml; charset=utf-8"]],
  ["/favicon.ico", ["favicon.svg", "image/svg+xml; charset=utf-8"]],
]);
const TypeScriptFiles = new Map([
  ["/src/main.js", "src/main.ts"],
  ["/src/explorer.js", "src/explorer.ts"],
]);

export function createDevServer() {
  return createServer(async (request, response) => {
    if (request.method !== "GET" && request.method !== "HEAD") {
      response.writeHead(405, { Allow: "GET, HEAD", "Cache-Control": "no-store" }).end();
      return;
    }

    let pathname;
    try {
      pathname = new URL(request.url ?? "/", "http://127.0.0.1:5173").pathname;
    } catch {
      response.writeHead(400, { "Cache-Control": "no-store" }).end();
      return;
    }

    const staticFile = staticFiles.get(pathname);
    const sourceFile = TypeScriptFiles.get(pathname);
    if (!staticFile && !sourceFile) {
      response.writeHead(404, { "Cache-Control": "no-store" }).end("Not found");
      return;
    }

    try {
      const filename = join(root, sourceFile ?? staticFile[0]);
      const contents = await readFile(filename);
      const body = sourceFile
        ? stripTypeScriptTypes(contents.toString("utf8"), { mode: "strip" })
        : contents;
      response.writeHead(200, {
        "Content-Type": sourceFile ? "text/javascript; charset=utf-8" : staticFile[1],
        "Cache-Control": "no-store",
        "X-Content-Type-Options": "nosniff",
        "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; connect-src 'self' http://127.0.0.1:8765 http://127.0.0.1:8766; object-src 'none'; base-uri 'none'",
        "Referrer-Policy": "no-referrer",
      });
      response.end(request.method === "HEAD" ? undefined : body);
    } catch {
      response.writeHead(500, { "Cache-Control": "no-store" }).end("Unable to serve the local app");
    }
  });
}
