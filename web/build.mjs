import { copyFile, mkdir, readFile, writeFile } from "node:fs/promises";
import { stripTypeScriptTypes } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const output = join(root, "dist");
const sourceModules = ["src/explorer.ts", "src/main.ts"];

await mkdir(join(output, "src"), { recursive: true });
for (const sourcePath of sourceModules) {
  const source = await readFile(join(root, sourcePath), "utf8");
  const javascript = stripTypeScriptTypes(source, { mode: "strip" });
  const outputPath = join(output, sourcePath.replace(/\.ts$/, ".js"));
  await writeFile(outputPath, javascript, "utf8");
}
await copyFile(join(root, "index.html"), join(output, "index.html"));
await copyFile(join(root, "styles.css"), join(output, "styles.css"));
await copyFile(join(root, "favicon.svg"), join(output, "favicon.svg"));
console.log("Built the product explorer in web/dist using Node's TypeScript type stripping.");
