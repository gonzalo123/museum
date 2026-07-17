import {
  completeBuildReportSchema,
  museumContentSchema,
  viewerAssetsSchema,
  type CompleteBuildReport,
  type MuseumContent,
  type ViewerAssets,
} from "./contracts";

export type LoadPhase = "manifest" | "report" | "content" | "scene" | "validated";

export type LoadedAssets = {
  manifest: ViewerAssets;
  report: CompleteBuildReport;
  content: MuseumContent;
  glb: ArrayBuffer;
  assetBaseUrl: string;
};

export async function loadMuseumAssets(
  onPhase: (phase: LoadPhase) => void,
  baseUrl = import.meta.env.BASE_URL,
): Promise<LoadedAssets> {
  const generatedUrl = sameOriginUrl("generated/", baseUrl);
  onPhase("manifest");
  const manifest = viewerAssetsSchema.parse(
    await fetchJson(new URL("viewer-assets.json", generatedUrl)),
  );

  onPhase("report");
  const reportBytes = await fetchBytes(new URL(manifest.report.path, generatedUrl));
  await assertHash(reportBytes, manifest.report.sha256, manifest.report.path);
  assertSize(reportBytes, manifest.report.size, manifest.report.path);
  const report = completeBuildReportSchema.parse(parseJson(reportBytes, manifest.report.path));

  onPhase("content");
  const contentBytes = await fetchBytes(new URL(manifest.content.path, generatedUrl));
  await assertHash(contentBytes, manifest.content.sha256, manifest.content.path);
  assertSize(contentBytes, manifest.content.size, manifest.content.path);
  const content = museumContentSchema.parse(parseJson(contentBytes, manifest.content.path));

  onPhase("scene");
  const glb = await fetchBytes(new URL(manifest.scene.path, generatedUrl));
  await assertHash(glb, manifest.scene.sha256, manifest.scene.path);
  assertSize(glb, manifest.scene.size, manifest.scene.path);
  validateCrossContract(manifest, report, content);
  onPhase("validated");
  return { manifest, report, content, glb, assetBaseUrl: generatedUrl.href };
}

export async function sha256Hex(bytes: ArrayBuffer): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", bytes);
  return [...new Uint8Array(digest)].map((value) => value.toString(16).padStart(2, "0")).join("");
}

export function validateCrossContract(
  manifest: ViewerAssets,
  report: CompleteBuildReport,
  content: MuseumContent,
): void {
  const expected = JSON.stringify(manifest.artwork_ids);
  if (
    JSON.stringify(report.artwork_ids) !== expected ||
    JSON.stringify(content.route.map((stop) => stop.artwork_id)) !== expected ||
    JSON.stringify(content.artworks.map((artwork) => artwork.id)) !== expected
  ) {
    throw new Error("ASSET_IDENTITY_MISMATCH: la ruta de ocho obras no coincide");
  }
  if (manifest.semantic_scene_sha256 !== report.semantic_scene_sha256) {
    throw new Error("ASSET_IDENTITY_MISMATCH: la escena semántica no coincide");
  }
  const scene = report.artifacts.find((artifact) => artifact.path === manifest.scene.path);
  const contentArtifact = report.artifacts.find(
    (artifact) => artifact.path === manifest.content.path,
  );
  if (
    scene?.sha256 !== manifest.scene.sha256 ||
    scene.size !== manifest.scene.size ||
    contentArtifact?.sha256 !== manifest.content.sha256 ||
    contentArtifact.size !== manifest.content.size ||
    report.source_hashes.content !== manifest.content.sha256
  ) {
    throw new Error("ASSET_IDENTITY_MISMATCH: el informe y los archivos no coinciden");
  }
}

async function fetchJson(url: URL): Promise<unknown> {
  return parseJson(await fetchBytes(url), url.pathname);
}

async function fetchBytes(url: URL): Promise<ArrayBuffer> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`ASSET_HTTP_ERROR: ${url.pathname} (${response.status})`);
  return response.arrayBuffer();
}

function parseJson(bytes: ArrayBuffer, label: string): unknown {
  try {
    return JSON.parse(new TextDecoder().decode(bytes)) as unknown;
  } catch {
    throw new Error(`ASSET_JSON_INVALID: ${label}`);
  }
}

async function assertHash(bytes: ArrayBuffer, expected: string, label: string): Promise<void> {
  if ((await sha256Hex(bytes)) !== expected) throw new Error(`ASSET_HASH_MISMATCH: ${label}`);
}

function assertSize(bytes: ArrayBuffer, expected: number, label: string): void {
  if (bytes.byteLength !== expected) throw new Error(`ASSET_SIZE_MISMATCH: ${label}`);
}

function sameOriginUrl(path: string, baseUrl: string): URL {
  const base = new URL(baseUrl, window.location.href);
  const url = new URL(path, base);
  if (url.origin !== window.location.origin) {
    throw new Error("ASSET_ORIGIN_UNSAFE: los recursos deben pertenecer al mismo origen");
  }
  return url;
}
