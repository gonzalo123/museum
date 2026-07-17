import { createHash, randomUUID } from "node:crypto";
import { mkdir, mkdtemp, readFile, rename, rm, stat, writeFile, copyFile } from "node:fs/promises";
import { basename, dirname, join, resolve } from "node:path";

import {
  completeBuildReportSchema,
  museumContentSchema,
  viewerAssetsSchema,
  type ViewerAssets,
} from "../src/contracts";

const SOURCE_FILES = ["museum.glb", "museum-content.json", "complete-build-report.json"] as const;

export type SyncResult = {
  target: string;
  manifest: ViewerAssets;
};

export async function syncViewerAssets(source: string, target: string): Promise<SyncResult> {
  const sourceRoot = resolve(source);
  const targetRoot = resolve(target);
  const sourceReportPath = safeChild(sourceRoot, "complete-build-report.json");
  const reportBytes = await readFile(sourceReportPath);
  const report = completeBuildReportSchema.parse(JSON.parse(reportBytes.toString("utf8")));
  const contentBytes = await readFile(safeChild(sourceRoot, "museum-content.json"));
  const content = museumContentSchema.parse(JSON.parse(contentBytes.toString("utf8")));
  const sceneBytes = await readFile(safeChild(sourceRoot, "museum.glb"));
  const artifacts = new Map(report.artifacts.map((artifact) => [artifact.path, artifact]));
  verifyReportedFile("museum.glb", sceneBytes, artifacts.get("museum.glb"));
  verifyReportedFile(
    "museum-content.json",
    contentBytes,
    artifacts.get("museum-content.json"),
  );
  if (sha256(contentBytes) !== report.source_hashes.content) {
    throw new Error("ASSET_HASH_MISMATCH: museum-content.json differs from source hashes");
  }
  const contentIds = content.artworks.map((artwork) => artwork.id);
  if (JSON.stringify(contentIds) !== JSON.stringify(report.artwork_ids)) {
    throw new Error("ASSET_IDENTITY_MISMATCH: content and report artwork IDs differ");
  }

  const manifest = viewerAssetsSchema.parse({
    schema_version: "1.0",
    build_kind: "complete_nymph_museum",
    scene: fileIdentity("museum.glb", sceneBytes),
    content: fileIdentity("museum-content.json", contentBytes),
    report: fileIdentity("complete-build-report.json", reportBytes),
    artwork_ids: contentIds,
    semantic_scene_sha256: report.semantic_scene_sha256,
  });
  await publish(sourceRoot, targetRoot, manifest);
  return { target: targetRoot, manifest };
}

async function publish(sourceRoot: string, targetRoot: string, manifest: ViewerAssets): Promise<void> {
  const parent = dirname(targetRoot);
  await mkdir(parent, { recursive: true });
  const staging = await mkdtemp(join(parent, `.${basename(targetRoot)}.staging-`));
  const backup = join(parent, `.${basename(targetRoot)}.backup-${randomUUID()}`);
  let backedUp = false;
  let published = false;
  try {
    for (const filename of SOURCE_FILES) {
      await copyFile(safeChild(sourceRoot, filename), safeChild(staging, filename));
    }
    await writeFile(
      safeChild(staging, "viewer-assets.json"),
      `${JSON.stringify(manifest, null, 2)}\n`,
      "utf8",
    );
    await writeFile(safeChild(staging, ".gitignore"), "*\n!.gitignore\n", "utf8");
    if (await exists(targetRoot)) {
      await rename(targetRoot, backup);
      backedUp = true;
    }
    await rename(staging, targetRoot);
    published = true;
    if (backedUp) await rm(backup, { recursive: true, force: true });
  } catch (error) {
    if (backedUp && (await exists(backup))) {
      if (published && (await exists(targetRoot))) {
        await rm(targetRoot, { recursive: true, force: true });
      }
      await rename(backup, targetRoot);
    }
    throw error;
  } finally {
    await rm(staging, { recursive: true, force: true });
    if (await exists(backup)) await rm(backup, { recursive: true, force: true });
  }
}

function verifyReportedFile(
  name: string,
  bytes: Buffer,
  expected: { size: number; sha256: string } | undefined,
): void {
  if (expected === undefined) throw new Error(`ASSET_MISSING_REPORT_ENTRY: ${name}`);
  if (bytes.byteLength !== expected.size || sha256(bytes) !== expected.sha256) {
    throw new Error(`ASSET_HASH_MISMATCH: ${name}`);
  }
}

function fileIdentity(path: string, bytes: Buffer): { path: string; size: number; sha256: string } {
  return { path, size: bytes.byteLength, sha256: sha256(bytes) };
}

function sha256(bytes: Buffer): string {
  return createHash("sha256").update(bytes).digest("hex");
}

function safeChild(root: string, filename: string): string {
  if (basename(filename) !== filename || filename === "..") {
    throw new Error(`ASSET_PATH_UNSAFE: ${filename}`);
  }
  const path = resolve(root, filename);
  if (dirname(path) !== root) throw new Error(`ASSET_PATH_UNSAFE: ${filename}`);
  return path;
}

async function exists(path: string): Promise<boolean> {
  try {
    await stat(path);
    return true;
  } catch (error) {
    if ((error as NodeJS.ErrnoException).code === "ENOENT") return false;
    throw error;
  }
}
