import { Mesh, MeshBasicMaterial, PerspectiveCamera, PlaneGeometry, Raycaster, Scene } from "three";
import { describe, expect, it } from "vitest";

import { selectArtwork } from "../src/interaction";

function sceneWithLabel(distance = 2): { scene: Scene; camera: PerspectiveCamera } {
  const scene = new Scene();
  const camera = new PerspectiveCamera(60, 1, 0.1, 20);
  camera.updateMatrixWorld();
  const label = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial());
  label.name = "viewer_label_test";
  label.position.z = -distance;
  label.userData = {
    interactive: true,
    interaction_kind: "artwork_label",
    artwork_id: "a".repeat(32),
    title: "Aretusa",
  };
  scene.add(label);
  scene.updateMatrixWorld(true);
  return { scene, camera };
}

describe("artwork-label raycasting", () => {
  it("selects a visible interactive label within six metres", () => {
    const { scene, camera } = sceneWithLabel(5.4);
    expect(selectArtwork(new Raycaster(), camera, scene)?.title).toBe("Aretusa");
  });

  it("rejects distant and occluded labels", () => {
    const distant = sceneWithLabel(7);
    expect(selectArtwork(new Raycaster(), distant.camera, distant.scene)).toBeNull();
    const occluded = sceneWithLabel(2);
    const blocker = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial());
    blocker.position.z = -1;
    occluded.scene.add(blocker);
    occluded.scene.updateMatrixWorld(true);
    expect(selectArtwork(new Raycaster(), occluded.camera, occluded.scene)).toBeNull();
  });

  it("does not select the painting itself", () => {
    const scene = new Scene();
    const camera = new PerspectiveCamera(60, 1, 0.1, 20);
    const painting = new Mesh(new PlaneGeometry(1, 1), new MeshBasicMaterial());
    painting.position.z = -2;
    painting.userData = { artwork_id: "a".repeat(32), title: "Aretusa" };
    scene.add(painting);
    scene.updateMatrixWorld(true);
    expect(selectArtwork(new Raycaster(), camera, scene)).toBeNull();
  });
});
