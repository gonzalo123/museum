import { describe, expect, it } from "vitest";

import {
  completeBuildReportSchema,
  museumContentSchema,
  viewerAssetsSchema,
} from "../src/contracts";
import { validContent, validManifest, validReport } from "./fixtures";

describe("viewer contracts", () => {
  it("accepts the exact complete identities", () => {
    expect(museumContentSchema.parse(validContent()).artworks).toHaveLength(8);
    expect(viewerAssetsSchema.parse(validManifest()).artwork_ids).toHaveLength(8);
    expect(completeBuildReportSchema.parse(validReport()).object_counts.paintings).toBe(8);
  });

  it("rejects unknown fields and route drift", () => {
    expect(() => viewerAssetsSchema.parse({ ...validManifest(), invented: true })).toThrow();
    const content = validContent();
    const route = content.route as Record<string, unknown>[];
    route.reverse();
    expect(() => museumContentSchema.parse(content)).toThrow(/route differs/u);
  });

  it("rejects unsafe asset paths", () => {
    const manifest = validManifest();
    manifest.scene.path = "../museum.glb";
    expect(() => viewerAssetsSchema.parse(manifest)).toThrow();
  });
});
