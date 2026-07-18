import { describe, expect, it } from "vitest";

import { readExhibitionSelection, selectionUrl } from "../src/selection";

describe("exhibition URL selection", () => {
  it("distinguishes menu, valid selection and invalid duplicates", () => {
    expect(readExhibitionSelection("")).toEqual({ kind: "menu" });
    expect(readExhibitionSelection("?exhibition=ninfas")).toEqual({
      kind: "exhibition",
      slug: "ninfas",
    });
    expect(readExhibitionSelection("?exhibition=")).toEqual({ kind: "invalid" });
    expect(readExhibitionSelection("?exhibition=ninfas&exhibition=otra")).toEqual({
      kind: "invalid",
    });
    expect(readExhibitionSelection("?exhibition=Ninfas")).toEqual({ kind: "invalid" });
  });

  it("preserves unrelated parameters and clears artwork fragments", () => {
    expect(selectionUrl("otra", "https://example.test/museum/?source=mail#artwork=abc")).toBe(
      "/museum/?source=mail&exhibition=otra",
    );
    expect(
      selectionUrl(null, "https://example.test/museum/?source=mail&exhibition=ninfas#artwork=abc"),
    ).toBe("/museum/?source=mail");
  });
});
