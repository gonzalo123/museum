import { Mesh, MeshBasicMaterial, PerspectiveCamera, PlaneGeometry, Vector3 } from "three";
import { describe, expect, it } from "vitest";

import { FirstPersonController } from "../src/navigation";

describe("navigation presets", () => {
  it("moves to a safe horizontal preset and faces its artwork", () => {
    const camera = new PerspectiveCamera(60, 1, 0.1, 20);
    camera.position.set(0, 1.65, 0);
    const controller = new FirstPersonController(camera, []);

    controller.navigateTo(new Vector3(2, 0.05, 3), new Vector3(2, 1.55, 5));

    expect(camera.position.toArray()).toEqual([2, 1.65, 3]);
    const forward = camera.getWorldDirection(new Vector3());
    expect(forward.z).toBeGreaterThan(0.99);
    expect(Math.abs(forward.x)).toBeLessThan(0.001);
  });

  it("backs away enough to frame tall artwork", () => {
    const camera = new PerspectiveCamera(60, 16 / 9, 0.1, 20);
    camera.position.set(0, 1.65, 0);
    const painting = new Mesh(new PlaneGeometry(0.9, 2.24), new MeshBasicMaterial());
    painting.position.set(0, 1.55, 5);
    painting.updateMatrixWorld(true);
    const controller = new FirstPersonController(camera, []);

    controller.navigateToArtwork(new Vector3(0, 0.05, 3.5), painting);

    expect(5 - camera.position.z).toBeCloseTo(3.2);
    expect(camera.getWorldDirection(new Vector3()).z).toBeGreaterThan(0.99);
  });

  it("leaves enough room for wide artwork on a portrait screen", () => {
    const camera = new PerspectiveCamera(60, 9 / 16, 0.1, 20);
    camera.position.set(0, 1.65, 0);
    const painting = new Mesh(new PlaneGeometry(2.6, 1.56), new MeshBasicMaterial());
    painting.position.set(0, 1.55, 6);
    painting.updateMatrixWorld(true);
    const controller = new FirstPersonController(camera, []);

    controller.navigateToArtwork(new Vector3(0, 0.05, 4.5), painting);

    expect(6 - camera.position.z).toBeGreaterThan(5.2);
  });

  it("centres a physical label beside its artwork on a portrait screen", () => {
    const camera = new PerspectiveCamera(60, 9 / 16, 0.1, 20);
    camera.position.set(0, 1.65, 0);
    const painting = new Mesh(new PlaneGeometry(1.3, 1.6), new MeshBasicMaterial());
    painting.position.set(0, 1.55, 6);
    const label = new Mesh(new PlaneGeometry(0.44, 0.2), new MeshBasicMaterial());
    label.position.set(0.95, 1.55, 6);
    painting.updateMatrixWorld(true);
    label.updateMatrixWorld(true);
    const controller = new FirstPersonController(camera, []);

    controller.navigateToArtwork(new Vector3(0, 0.05, 4.5), painting, label);

    expect(camera.position.x).toBeGreaterThan(0.2);
    expect(6 - camera.position.z).toBeGreaterThanOrEqual(3.2);
  });
});
