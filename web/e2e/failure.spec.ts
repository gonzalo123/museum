import { expect, test } from "@playwright/test";

test("rejects a hash-mismatched scene before entry", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one browser is sufficient for failure state");
  await page.route("**/generated/exhibitions/ninfas/exhibition-manifest.json", async (route) => {
    const response = await route.fetch();
    const manifest = (await response.json()) as { scene: { sha256: string } };
    manifest.scene.sha256 = "0".repeat(64);
    await route.fulfill({ response, json: manifest });
  });
  await page.goto("/?exhibition=ninfas");
  await expect(page.getByRole("alert")).toContainText("no pertenecen a la misma construcción", {
    timeout: 30_000,
  });
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeHidden();
});

test("retains the accessible route when WebGL2 is unavailable", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one browser is sufficient for failure state");
  await page.addInitScript(() => {
    // Browser prototype method must retain its dynamic canvas receiver.
    // eslint-disable-next-line @typescript-eslint/unbound-method
    const original = HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext = function getContext(
      this: HTMLCanvasElement,
      contextId: string,
      options?: unknown,
    ) {
      if (contextId === "webgl2") return null;
      return original.call(this, contextId, options as never);
    } as typeof HTMLCanvasElement.prototype.getContext;
  });
  await page.goto("/?exhibition=ninfas");
  await expect(page.getByRole("alert")).toContainText("no ofrece WebGL2", { timeout: 30_000 });
  await page.getByRole("button", { name: "Consultar recorrido" }).click();
  await expect(page.locator("[data-route-list] button")).toHaveCount(8);
});

test("pauses and offers recovery after WebGL context loss", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "desktop", "one browser is sufficient for failure state");
  await page.goto("/?exhibition=ninfas");
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeEnabled({
    timeout: 30_000,
  });
  await page.locator(".museum-canvas").dispatchEvent("webglcontextlost");
  await expect(page.getByRole("alert")).toContainText("perdió el contexto gráfico");
  await expect(page.getByRole("button", { name: "Reintentar" })).toBeVisible();
});
