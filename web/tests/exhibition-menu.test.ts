import { describe, expect, it, vi } from "vitest";

import { exhibitionRegistrySchema } from "../src/contracts";
import { renderExhibitionMenu } from "../src/exhibition-menu";
import { copyFor } from "../src/i18n";

const descriptor = (path: string) => ({ path, size: 1, sha256: "a".repeat(64) });

function registry() {
  return exhibitionRegistrySchema.parse({
    schema_version: "1.0",
    exhibitions: [
      {
        slug: "ninfas",
        title: "Ninfas",
        summary: "Primera exposición.",
        room_count: 2,
        artwork_count: 8,
        manifest: descriptor("ninfas/exhibition-manifest.json"),
        cover: descriptor("ninfas/cover.png"),
        localizations: { en: { title: "Nymphs", summary: "First exhibition." } },
      },
      {
        slug: "mares",
        title: "Mares",
        summary: "Segunda exposición.",
        room_count: 1,
        artwork_count: 3,
        manifest: descriptor("mares/exhibition-manifest.json"),
        cover: descriptor("mares/cover.webp"),
        localizations: {},
      },
    ],
  });
}

describe("exhibition menu", () => {
  it("renders registry order and selects by stable slug", () => {
    const root = document.createElement("div");
    const onSelect = vi.fn();
    renderExhibitionMenu(root, registry(), "es", copyFor("es"), {
      onLanguage: vi.fn(),
      onSelect,
    });
    expect([...root.querySelectorAll("h2")].map((heading) => heading.textContent)).toEqual([
      "Ninfas",
      "Mares",
    ]);
    root.querySelector<HTMLButtonElement>('button[data-exhibition-slug="mares"]')?.click();
    expect(onSelect).toHaveBeenCalledWith("mares");
    root.querySelector<HTMLImageElement>(".exhibition-card img")?.click();
    expect(onSelect).toHaveBeenCalledWith("ninfas");
  });

  it("uses localized menu data and exposes an empty state", () => {
    const root = document.createElement("div");
    renderExhibitionMenu(root, registry(), "en", copyFor("en"), {
      onLanguage: vi.fn(),
      onSelect: vi.fn(),
    });
    expect(root.querySelector("h2")?.textContent).toBe("Nymphs");

    renderExhibitionMenu(
      root,
      { schema_version: "1.0", exhibitions: [] },
      "es",
      copyFor("es"),
      { onLanguage: vi.fn(), onSelect: vi.fn() },
    );
    expect(root.textContent).toContain("Todavía no hay exposiciones publicadas");
  });
});
