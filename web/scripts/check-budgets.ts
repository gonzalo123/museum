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
const exhibitions = resolve(dist, "generated/exhibitions");
const entries = await readdir(exhibitions, { withFileTypes: true });
const bundleDirectories = entries.filter((entry) => entry.isDirectory()).map((entry) => entry.name).sort();
const bundleSizes = await Promise.all(
  bundleDirectories.map(async (slug) => {
    const bytes = await sumBytes(await walk(join(exhibitions, slug)));
    return { slug, bytes };
  }),
);
const javascriptBytes = await scriptGzip;
const visitorBytes = bundleSizes.reduce((total, bundle) => total + bundle.bytes, 0);
console.log(`Budget: JavaScript ${javascriptBytes} / ${300 * 1024} gzip bytes.`);
for (const bundle of bundleSizes) {
  console.log(`Budget: exhibition ${bundle.slug} ${bundle.bytes} / ${25 * 1024 * 1024} bytes.`);
}
console.log(`Publication size: ${visitorBytes} bytes across ${bundleSizes.length} exhibition(s).`);
if (javascriptBytes > 300 * 1024) throw new Error("BUNDLE_BUDGET_EXCEEDED: JavaScript");
const oversized = bundleSizes.find((bundle) => bundle.bytes > 25 * 1024 * 1024);
if (oversized !== undefined) throw new Error(`ASSET_BUDGET_EXCEEDED: exhibition ${oversized.slug}`);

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

async function sumBytes(paths: string[]): Promise<number> {
  const sizes = await Promise.all(paths.map(async (path) => (await stat(path)).size));
  return sizes.reduce((total, size) => total + size, 0);
}
