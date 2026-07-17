import { Box3, Vector3 } from "three";
import { describe, expect, it } from "vitest";

import { isBlocked, moveWithCollisions, type CollisionBody } from "../src/collision";

const wall = (name: string, min: [number, number, number], max: [number, number, number]): CollisionBody => ({
  name,
  kind: "wall",
  bounds: new Box3(new Vector3(...min), new Vector3(...max)),
});

describe("visitor collision", () => {
  it("blocks walls and slides along the free axis", () => {
    const result = moveWithCollisions(
      new Vector3(0, 1.65, 0),
      new Vector3(2, 0, 1),
      [wall("east", [1, 0, -5], [1.2, 4.2, 5])],
    );
    expect(result.x).toBeLessThan(0.71);
    expect(result.z).toBeCloseTo(1);
  });

  it("subdivides adversarial displacement to prevent tunnelling", () => {
    const result = moveWithCollisions(
      new Vector3(0, 1.65, 0),
      new Vector3(5, 0, 0),
      [wall("thin", [1, 0, -2], [1.01, 4, 2])],
    );
    expect(result.x).toBeLessThan(0.71);
  });

  it("allows the documented doorway centre and ignores a high lintel", () => {
    const doorwaySides = [
      wall("before", [5.5, 0, -4], [5.7, 4.2, -0.9]),
      wall("after", [5.5, 0, 0.9], [5.7, 4.2, 4]),
      { name: "lintel", kind: "lintel" as const, bounds: new Box3(new Vector3(5.5, 2.4, -0.9), new Vector3(5.7, 4.2, 0.9)) },
    ];
    expect(isBlocked(new Vector3(5.6, 1.65, 0), doorwaySides)).toBe(false);
    const result = moveWithCollisions(new Vector3(5, 1.65, 0), new Vector3(3, 0, 0), doorwaySides);
    expect(result.x).toBeCloseTo(8);
  });
});
