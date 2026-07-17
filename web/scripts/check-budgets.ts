import { gzipSync } from "node:zlib";
import { readdir, readFile, stat } from "node:fs/promises";
import { dirname, extname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const dist = resolve(webRoot, "dist");
const files = await walk(dist);
const scripts = files.filter((path) => extname(path) === ".js");
const scriptGzip = scripts.reduce(
  async (totalPromise, path) =>
    (await totalPromise) + gzipSync(await readFile(path), { level: 9 }).byteLength,
  Promise.resolve(0),
);
const assetFiles = files.filter((path) => path.includes(`${join("dist", "generated")}/`));
const assetBytes = assetFiles.reduce(
  async (totalPromise, path) => (await totalPromise) + (await stat(path)).size,
  Promise.resolve(0),
);
const [javascriptBytes, visitorBytes] = await Promise.all([scriptGzip, assetBytes]);
console.log(`Budget: JavaScript ${javascriptBytes} / ${300 * 1024} gzip bytes.`);
console.log(`Budget: visitor assets ${visitorBytes} / ${25 * 1024 * 1024} bytes.`);
if (javascriptBytes > 300 * 1024) throw new Error("BUNDLE_BUDGET_EXCEEDED: JavaScript");
if (visitorBytes > 25 * 1024 * 1024) throw new Error("ASSET_BUDGET_EXCEEDED: generated assets");

async function walk(root: string): Promise<string[]> {
  const entries = await readdir(root, { withFileTypes: true });
  const nested = await Promise.all(
    entries.map((entry) => {
      const path = join(root, entry.name);
      return entry.isDirectory() ? walk(path) : Promise.resolve([path]);
    }),
  );
  return nested.flat().sort();
}
