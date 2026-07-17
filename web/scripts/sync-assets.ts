import { fileURLToPath } from "node:url";
import { dirname, resolve } from "node:path";

import { syncViewerAssets } from "./sync-assets-lib";

const webRoot = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const repositoryRoot = resolve(webRoot, "..");
const source = process.env.MUSEUM_OUTPUT ?? resolve(repositoryRoot, "output/generated");
const target = process.env.VIEWER_PUBLIC_OUTPUT ?? resolve(webRoot, "public/generated");

try {
  const result = await syncViewerAssets(source, target);
  console.log(
    `Synced ${result.manifest.artwork_ids.length} artworks to ${result.target} ` +
      `(${result.manifest.scene.size} GLB bytes).`,
  );
} catch (error) {
  const message = error instanceof Error ? error.message : String(error);
  console.error(`Viewer asset sync failed: ${message}`);
  process.exitCode = 1;
}
