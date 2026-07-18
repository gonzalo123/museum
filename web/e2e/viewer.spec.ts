import { expect, test } from "@playwright/test";
import type { Page } from "@playwright/test";

const TITLES = [
  "Aretusa",
  "La dríade",
  "Oceánide",
  "Ninfa Abducida por un Fauno",
  "Ninfas y sátiro",
  "Hylas y las ninfas",
  "Las Nereidas",
  "Las Oceánides",
];

const consoleFailures = new WeakMap<Page, string[]>();

test.beforeEach(async ({ page }) => {
  const failures: string[] = [];
  consoleFailures.set(page, failures);
  page.on("console", (message) => {
    if (
      (message.type() === "error" || message.type() === "warning") &&
      !message.text().includes("GL Driver Message")
    ) {
      failures.push(message.text());
    }
  });
  page.on("pageerror", (error) => failures.push(error.message));
  await page.goto("/?exhibition=ninfas");
  await expect(page.getByRole("button", { name: "Entrar al museo" })).toBeEnabled({
    timeout: 30_000,
  });
});

test.afterEach(({ page }) => {
  expect(consoleFailures.get(page) ?? []).toEqual([]);
});

test("loads the real Blender scene and exposes exact semantic counts", async ({ page }) => {
  await expect(
    page.getByRole("heading", { name: "Ninfas: del cuerpo observado a la agencia colectiva" }),
  ).toBeVisible();
  const counts = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.counts);
  expect(counts).toEqual({ paintings: 8, labels: 8, routeStops: 8, colliders: 18, roomFills: 2 });
  await expect(page.locator(".museum-canvas")).toBeVisible();
});

test("opens all complete reviews from the accessible curatorial route", async ({ page }) => {
  test.setTimeout(90_000);
  await page.getByRole("button", { name: "Recorrido y obras" }).click({ force: true });
  for (const [index, title] of TITLES.entries()) {
    const routeButton = page.locator("[data-route-list] button").nth(index);
    await routeButton.click({ force: true });
    const dialog = page.getByRole("dialog", { name: title });
    await expect(dialog).toBeVisible();
    const image = dialog.locator("[data-artwork-image]");
    await expect(image).toBeVisible();
    await expect(image).toHaveAttribute("aria-label", new RegExp(title, "u"));
    await expect(image).toHaveAttribute("data-rendered", "true");
    await expect(dialog.locator("[data-artwork-review] p").first()).not.toBeEmpty();
    await dialog.getByRole("button", { name: "Cerrar información" }).click({ force: true });
    if (index === 0) await expect(routeButton).toBeFocused();
  }
});

test("keeps the artwork visible while its description scrolls", async ({ page }) => {
  await page.getByRole("button", { name: "Recorrido y obras" }).click({ force: true });
  await page.locator("[data-route-list] button").first().click({ force: true });
  const dialog = page.getByRole("dialog", { name: "Aretusa" });
  const image = dialog.locator("[data-artwork-image]");
  const content = dialog.locator("[data-artwork-review]");
  await expect(image).toHaveAttribute("data-rendered", "true");
  const before = await image.boundingBox();
  await content.evaluate((element) => {
    element.scrollTop = element.scrollHeight;
  });
  await expect.poll(() => content.evaluate((element) => element.scrollTop)).toBeGreaterThan(0);
  const after = await image.boundingBox();
  expect(after?.x).toBeCloseTo(before?.x ?? 0, 1);
  expect(after?.y).toBeCloseTo(before?.y ?? 0, 1);
});

test("expands an artwork image to the full screen and restores the record", async ({ page }) => {
  await page.getByRole("button", { name: "Recorrido y obras" }).click({ force: true });
  await page.locator("[data-route-list] button").first().click({ force: true });
  const image = page.getByRole("dialog", { name: "Aretusa" }).locator("[data-artwork-image]");
  await image.click();
  await expect.poll(() => page.evaluate(() => document.fullscreenElement?.hasAttribute("data-artwork-image"))).toBe(true);
  const viewport = page.viewportSize();
  const fullscreenBounds = await image.boundingBox();
  expect(fullscreenBounds?.width).toBeCloseTo(viewport?.width ?? 0, 0);
  expect(fullscreenBounds?.height).toBeCloseTo(viewport?.height ?? 0, 0);
  await expect(image).toHaveAttribute("aria-label", /Salir de la vista/u);
  await image.click();
  await expect.poll(() => page.evaluate(() => document.fullscreenElement)).toBeNull();
  await expect(page.getByRole("dialog", { name: "Aretusa" })).toBeVisible();
});

test("supports a stable artwork deep link and browser history", async ({ page }) => {
  const aretusa = "242071c1640a803bba34c7829e4cb2d7";
  const oceanids = "314071c1640a802e8db1eea183048bdc";
  await page.goto(`/?exhibition=ninfas#artwork=${aretusa}`);
  await expect(page.getByRole("dialog", { name: "Aretusa" })).toBeVisible({ timeout: 30_000 });
  await page.evaluate((id) => {
    window.location.hash = `artwork=${id}`;
  }, oceanids);
  await expect(page.getByRole("dialog", { name: "Las Oceánides" })).toBeVisible({
    timeout: 30_000,
  });
  await page.goBack();
  await expect(page.getByRole("dialog", { name: "Aretusa" })).toBeVisible();
  await page.goForward();
  await expect(page.getByRole("dialog", { name: "Las Oceánides" })).toBeVisible();
  await page.getByRole("button", { name: "Cerrar información" }).click();
  await expect(page).not.toHaveURL(/#artwork=/u);
});

test("switches the complete visit to English and remembers the preference", async ({ page }) => {
  await page.locator("[data-language]").first().selectOption("en");
  await expect(page.getByRole("button", { name: "Enter the museum" })).toBeEnabled({
    timeout: 30_000,
  });
  await expect(page).toHaveTitle(/Virtual Museum/u);
  await expect(page.getByRole("heading", { name: /Nymphs: From the Observed Body/u })).toBeVisible();
  await page.reload();
  await expect(page.locator("[data-language]").first()).toHaveValue("en");
  await expect(page.getByRole("button", { name: "Enter the museum" })).toBeEnabled({
    timeout: 30_000,
  });
  await page.getByRole("button", { name: "Tour and artworks" }).click({ force: true });
  await expect(page.getByRole("heading", { name: "Exhibition artworks" })).toBeVisible();
  await page.locator("[data-route-list] button").first().click({ force: true });
  const dialog = page.getByRole("dialog", { name: "Arethusa" });
  await expect(dialog).toBeVisible();
  await expect(dialog.locator("[data-artwork-review]")).toContainText("water nymph");
  await expect(dialog.locator("[data-artwork-metadata]")).toContainText("Artist");
});

test("enters, resets and keeps the responsive interface inside the viewport", async ({ page }) => {
  const start = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  await page.getByRole("button", { name: "Entrar al museo" }).click();
  await expect(page.locator("[data-hud]")).toBeVisible();
  await page.getByRole("button", { name: "Inicio" }).click();
  expect(await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition)).toEqual(start);
  const overflow = await page.evaluate(() => document.documentElement.scrollWidth > innerWidth);
  expect(overflow).toBe(false);
  if (await page.locator("[data-touch-controls]").isVisible()) {
    const targets = await page.locator("button:visible").evaluateAll((buttons) =>
      buttons.map((button) => button.getBoundingClientRect().height),
    );
    expect(targets.every((height) => height >= 44)).toBe(true);
  }
});

test("honours reduced-motion preferences without hiding the visit", async ({ page }) => {
  await page.emulateMedia({ reducedMotion: "reduce" });
  await page.getByRole("button", { name: "Entrar al museo" }).click();
  const duration = await page.locator("[data-guidance-arrow]").evaluate(
    (element) => getComputedStyle(element).transitionDuration,
  );
  expect(Number.parseFloat(duration)).toBeLessThanOrEqual(0.001);
  await expect(page.locator(".museum-canvas")).toBeVisible();
});

test("opens artwork details by touching its physical label", async ({ page }, testInfo) => {
  test.skip(testInfo.project.name !== "touch", "direct label taps exercise touch interaction");
  const aretusa = "242071c1640a803bba34c7829e4cb2d7";
  await page.getByRole("button", { name: "Entrar al museo" }).click();
  await page.locator("[data-minimap]").evaluate((element: HTMLDetailsElement) => {
    element.open = true;
  });
  await page.locator("[data-navigation-preset]").selectOption(aretusa);
  await page.locator("[data-minimap]").evaluate((element: HTMLDetailsElement) => {
    element.open = false;
  });
  const position = await page.evaluate(
    (artworkId) => window.__MUSEUM_DIAGNOSTICS__?.labelScreenPosition(artworkId),
    aretusa,
  );
  if (position === undefined || position === null) throw new Error("missing label position");
  expect(position[0]).toBeGreaterThan(0);
  expect(position[0]).toBeLessThan(360);
  expect(position[1]).toBeGreaterThan(0);
  expect(position[1]).toBeLessThan(640);
  await page.touchscreen.tap(position[0] ?? 0, position[1] ?? 0);
  const dialog = page.getByRole("dialog", { name: "Aretusa" });
  await expect(dialog).toBeVisible();
  await dialog.getByRole("button", { name: "Cerrar información" }).click();
  await expect(page.locator("[data-pause]")).toBeHidden();
});

test("renders the minimap and navigates with presets and number keys", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "touch", "touch mode avoids headless pointer-lock limits");
  const dryad = "53be594f9baa45aeaed520524097bcd4";
  const start = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  await page.getByRole("button", { name: "Entrar al museo" }).click();
  await page.locator("[data-minimap]").evaluate((element: HTMLDetailsElement) => {
    element.open = true;
  });
  await expect(page.locator("[data-minimap-canvas]")).toBeVisible();
  const mapPixel = await page.locator("[data-minimap-canvas]").evaluate((element) => {
    const canvas = element as HTMLCanvasElement;
    return canvas.getContext("2d")?.getImageData(10, 10, 1, 1).data[3];
  });
  expect(mapPixel).toBe(255);

  await page.locator("[data-navigation-preset]").selectOption(dryad);
  await expect(page.locator("[data-route-title]")).toHaveText("La dríade");
  await expect(page.locator("[data-pause]")).toBeHidden();
  const atDryad = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  expect(atDryad).not.toEqual(start);

  await page.keyboard.press("Digit3");
  await expect(page.locator("[data-route-title]")).toHaveText("Oceánide");
  await expect(page.locator("[data-navigation-preset]")).toHaveValue(
    "34c071c1640a8075ae37fb25cf8e6c73",
  );
});

test("walks through the corridor both ways and cannot cross an exterior wall", async ({
  page,
}, testInfo) => {
  test.skip(testInfo.project.name !== "touch", "touch controls avoid headless pointer-lock limits");
  test.setTimeout(75_000);
  await page.setViewportSize({ width: 320, height: 240 });
  await page.getByRole("button", { name: "Entrar al museo" }).click();
  for (let index = 0; index < 4; index += 1) {
    await page.getByRole("button", { name: "Obra siguiente" }).click();
  }
  await expect(page.locator("[data-guidance-label]")).toHaveText("Hacia el pasaje");

  await faceDirection(page, 0);
  expect((await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraForward))?.[2]).toBeLessThan(-0.9);
  await moveZToCentre(page);
  const centred = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  expect(Math.abs(centred?.[2] ?? 99)).toBeLessThan(0.6);
  await faceDirection(page, Math.PI / 2);
  await moveUntil(page, (position) => (position[0] ?? -99) > 8);
  const roomTwo = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  expect(roomTwo?.[0]).toBeGreaterThan(7.5);
  await expect(page.locator("[data-room]")).toHaveText(
    "Ninfas en acción: cerco, deseo y resistencia colectiva",
  );
  await expect(page.locator("[data-guidance-label]")).toHaveText("Hacia Ninfas y sátiro");

  await faceDirection(page, -Math.PI / 2);
  await moveUntil(page, (position) => (position[0] ?? 99) < 5);
  const roomOne = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  expect(roomOne?.[0]).toBeLessThan(5.5);

  await faceDirection(page, 0);
  for (let index = 0; index < 16; index += 1) await hold(page, "KeyW", 500);
  const blocked = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
  expect(blocked?.[2]).toBeGreaterThan(-3.8);
});

async function faceDirection(page: import("@playwright/test").Page, desiredYaw: number): Promise<void> {
  const forward = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraForward);
  if (forward === undefined) throw new Error("missing camera diagnostics");
  const current = Math.atan2(forward[0] ?? 0, -(forward[2] ?? -1));
  let delta = desiredYaw - current;
  while (delta > Math.PI) delta -= Math.PI * 2;
  while (delta < -Math.PI) delta += Math.PI * 2;
  await page.evaluate((movement) => {
    const canvas = document.querySelector("canvas");
    if (canvas === null) throw new Error("missing canvas");
    const init = { bubbles: true, pointerId: 99, pointerType: "touch", clientX: 0, clientY: 0 };
    canvas.dispatchEvent(new PointerEvent("pointerdown", init));
    canvas.dispatchEvent(new PointerEvent("pointermove", { ...init, clientX: movement }));
    canvas.dispatchEvent(new PointerEvent("pointerup", { ...init, clientX: movement }));
  }, delta / 0.002);
}

async function hold(page: import("@playwright/test").Page, code: string, milliseconds: number): Promise<void> {
  await page.keyboard.down(code);
  await page.waitForTimeout(milliseconds);
  await page.keyboard.up(code);
}

async function moveZToCentre(page: import("@playwright/test").Page): Promise<void> {
  for (let index = 0; index < 20; index += 1) {
    const position = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
    const z = position?.[2] ?? 99;
    if (Math.abs(z) < 0.6) return;
    await faceDirection(page, z > 0 ? 0 : Math.PI);
    await hold(page, "KeyW", 400);
  }
  throw new Error("visitor did not reach the doorway centre line");
}

async function moveUntil(
  page: import("@playwright/test").Page,
  reached: (position: number[]) => boolean,
): Promise<void> {
  for (let index = 0; index < 24; index += 1) {
    const position = await page.evaluate(() => window.__MUSEUM_DIAGNOSTICS__?.cameraPosition);
    if (position !== undefined && reached(position)) return;
    await hold(page, "KeyW", 600);
  }
  throw new Error("visitor did not reach the expected room");
}
