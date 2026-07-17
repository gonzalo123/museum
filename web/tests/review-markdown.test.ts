import { describe, expect, it } from "vitest";

import { renderReviewMarkdown } from "../src/review-markdown";

describe("safe review Markdown", () => {
  it("preserves prose and safe emphasis", () => {
    const rendered = renderReviewMarkdown("## Lectura\n\nUna **ninfa** marina.");
    expect(rendered).toContain("<h2>Lectura</h2>");
    expect(rendered).toContain("<strong>ninfa</strong>");
  });

  it("removes raw HTML, scripts, events, styles, SVG and images", () => {
    const rendered = renderReviewMarkdown(
      '<script>alert(1)</script><svg onload="alert(2)"></svg>\n\n![remote](https://evil.example/a.png)\n\n<a style="color:red" onclick="x()">x</a>',
    );
    const template = document.createElement("template");
    template.innerHTML = rendered;
    expect(template.content.querySelector("script, svg, img, [onload], [onclick], [style]")).toBeNull();
  });

  it("hardens external links", () => {
    const rendered = renderReviewMarkdown("[Fuente](https://example.com)");
    expect(rendered).toContain('target="_blank"');
    expect(rendered).toContain('rel="noopener noreferrer"');
  });
});
