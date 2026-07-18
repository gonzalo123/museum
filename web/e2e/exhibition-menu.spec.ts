import { expect, test } from "@playwright/test";

test("menu loads lazily, opens Ninfas and browser history returns focus", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one browser is sufficient for shell state");
  const requests: string[] = [];
  page.on("request", (request) => requests.push(new URL(request.url()).pathname));
  await page.goto("/");
  await expect(page.getByRole("heading", { name: "Exposiciones" })).toBeVisible();
  await expect(page.getByRole("heading", { name: /Ninfas/u })).toBeVisible();
  expect(requests.some((path) => path.endsWith(".glb"))).toBe(false);
  expect(requests.some((path) => path.endsWith("exhibition-manifest.json"))).toBe(false);
  expect(requests.some((path) => path.endsWith("museum-content.json"))).toBe(false);

  const open = page.getByRole("button", { name: "Abrir exposición" });
  await expect(open).toBeVisible();
  await page.locator(".exhibition-card img").click();
  await expect(page).toHaveURL(/\?exhibition=ninfas/u);
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeEnabled({
    timeout: 30_000,
  });
  await page.goBack();
  await expect(page.getByRole("heading", { name: "Exposiciones" })).toBeVisible();
  await expect(page.getByRole("button", { name: "Abrir exposición" })).toBeFocused();
  await page.goForward();
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeEnabled({
    timeout: 30_000,
  });
});

test("unknown exhibition is recoverable without loading a scene", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one browser is sufficient for shell state");
  const sceneRequests: string[] = [];
  page.on("request", (request) => {
    if (new URL(request.url()).pathname.endsWith(".glb")) sceneRequests.push(request.url());
  });
  await page.goto("/?exhibition=no-existe");
  await expect(page.getByRole("heading", { name: "Exposición no encontrada" })).toBeVisible();
  expect(sceneRequests).toEqual([]);
  await page.getByRole("button", { name: "Volver a exposiciones" }).click();
  await expect(page.getByRole("heading", { name: "Exposiciones" })).toBeVisible();
});
