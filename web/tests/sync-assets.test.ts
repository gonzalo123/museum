// @vitest-environment node

import { createHash } from "node:crypto";
import { mkdtemp, mkdir, readFile, readdir, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";

import { afterEach, describe, expect, it } from "vitest";

import { syncViewerAssets } from "../scripts/sync-assets-lib";
import { ARTWORK_IDS } from "../src/contracts";
import { validContent, validReport } from "./fixtures";

const roots: string[] = [];
afterEach(async () => Promise.all(roots.splice(0).map((root) => rm(root, { recursive: true, force: true }))));

describe("transactional viewer asset sync", () => {
  it("validates, copies only public assets and writes a deterministic manifest", async () => {
    const { source, target } = await fixture();
    const result = await syncViewerAssets(source, target);
    expect(result.manifest.artwork_ids).toEqual([...ARTWORK_IDS]);
    expect((await readdir(target)).sort()).toEqual([
      ".gitignore",
      "complete-build-report.json",
      "museum-content.json",
      "museum.glb",
      "viewer-assets.json",
    ]);
    const first = await readFile(join(target, "viewer-assets.json"));
    await syncViewerAssets(source, target);
    expect(await readFile(join(target, "viewer-assets.json"))).toEqual(first);
  });

  it("preserves accepted public assets when validation fails", async () => {
    const { source, target, root } = await fixture();
    await mkdir(target, { recursive: true });
    await writeFile(join(target, "accepted.txt"), "keep");
    await writeFile(join(source, "museum.glb"), "corrupt");
    await expect(syncViewerAssets(source, target)).rejects.toThrow(/ASSET_HASH_MISMATCH/u);
    expect(await readFile(join(target, "accepted.txt"), "utf8")).toBe("keep");
    expect((await readdir(root)).filter((name) => name.includes("staging") || name.includes("backup"))).toEqual([]);
  });
});

async function fixture(): Promise<{ root: string; source: string; target: string }> {
  const root = await mkdtemp(join(tmpdir(), "museum-web-"));
  roots.push(root);
  const source = join(root, "source");
  const target = join(root, "generated");
  await mkdir(source);
  const scene = Buffer.from("glTF mock");
  const content = Buffer.from(`${JSON.stringify(validContent())}\n`);
  const sceneHash = hash(scene);
  const contentHash = hash(content);
  const report = validReport(sceneHash, contentHash);
  const artifacts = report.artifacts as { path: string; size: number; sha256: string }[];
  const sceneEntry = artifacts.find((item) => item.path === "museum.glb");
  const contentEntry = artifacts.find((item) => item.path === "museum-content.json");
  if (sceneEntry === undefined || contentEntry === undefined) throw new Error("fixture failure");
  Object.assign(sceneEntry, { size: scene.length, sha256: sceneHash });
  Object.assign(contentEntry, { size: content.length, sha256: contentHash });
  await writeFile(join(source, "museum.glb"), scene);
  await writeFile(join(source, "museum-content.json"), content);
  await writeFile(join(source, "complete-build-report.json"), JSON.stringify(report));
  return { root, source, target };
}

function hash(value: Buffer): string {
  return createHash("sha256").update(value).digest("hex");
}
