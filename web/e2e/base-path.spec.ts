import { expect, test } from "@playwright/test";

test("loads every visitor asset from the same origin under a nested base path", async ({ page }) => {
  test.skip(process.env.NESTED_BASE !== "1", "explicit nested-base acceptance gate");
  const requests: URL[] = [];
  page.on("request", (request) => requests.push(new URL(request.url())));
  await page.goto("/museum/?exhibition=ninfas");
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeEnabled({
    timeout: 30_000,
  });
  expect(requests.length).toBeGreaterThan(4);
  expect(requests.every((url) => url.origin === "http://127.0.0.1:4173")).toBe(true);
  expect(
    requests.some(
      (url) => url.pathname === "/museum/generated/exhibitions/ninfas/museum.glb",
    ),
  ).toBe(true);
});
