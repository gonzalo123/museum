import { beforeEach, describe, expect, it } from "vitest";

import { exhibitionLocalizationSchema, museumContentSchema } from "../src/contracts";
import { copyFor, localizeContent, readLanguage, storeLanguage } from "../src/i18n";
import { validContent, validLocalization } from "./fixtures";

describe("visitor language", () => {
  beforeEach(() => localStorage.clear());

  it("defaults safely to Spanish and remembers English", () => {
    expect(readLanguage()).toBe("es");
    localStorage.setItem("virtual-museum-language", "fr");
    expect(readLanguage()).toBe("es");
    storeLanguage("en");
    expect(readLanguage()).toBe("en");
  });

  it("localizes curatorial content without changing stable artwork identity", () => {
    const content = museumContentSchema.parse(validContent());
    const overlay = exhibitionLocalizationSchema.parse(validLocalization());
    const english = localizeContent(content, overlay);
    expect(localizeContent(content, null)).toBe(content);
    expect(english.title).toBe("Nymphs: Body, Landscape, and Desire");
    expect(english.artworks[0]?.id).toBe(content.artworks[0]?.id);
    expect(english.artworks[0]?.title).toBe("Arethusa");
    expect(english.artworks[0]?.styles).toEqual(["Romanticism"]);
    expect(english.artworks[0]?.review_markdown).toContain("water nymph");
  });

  it("provides complete interface copy for both languages", () => {
    expect(copyFor("es").enter).toBe("Entrar al museo");
    expect(copyFor("en").enter).toBe("Enter the museum");
    expect(copyFor("en").artworkKicker(2, 8, "Gallery")).toBe(
      "Artwork 2 of 8 · Gallery",
    );
    expect(copyFor("en").artworkImageLabel("Arethusa", "Benjamin West")).toBe(
      "Arethusa, by Benjamin West",
    );
    expect(copyFor("es").viewFullscreen("Aretusa", "Benjamin West")).toContain(
      "pantalla completa",
    );
    expect(copyFor("en").exitFullscreen("Arethusa")).toContain("Exit");
  });
});
