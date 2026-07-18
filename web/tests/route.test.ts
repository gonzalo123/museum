import { Vector3 } from "three";
import { describe, expect, it } from "vitest";

import { museumContentSchema } from "../src/contracts";
import { RouteManager } from "../src/route";
import { TEST_ARTWORK_IDS, validContent } from "./fixtures";

const passage = {
  axis: "x" as const,
  min: 2,
  max: 3,
  crossAxisValue: 0,
  minRoomId: "bodies-of-nature",
  maxRoomId: "desire-and-response",
};

function manager(): RouteManager {
  const positions = new Map<string, Vector3>(
    TEST_ARTWORK_IDS.map((id, index) => [id, new Vector3(index, 0, 0)]),
  );
  return new RouteManager(museumContentSchema.parse(validContent()), positions, passage);
}

describe("curatorial route", () => {
  it("is bounded and never wraps", () => {
    const route = manager();
    route.previous();
    expect(route.activeOrder).toBe(1);
    for (let index = 0; index < 12; index += 1) route.next();
    expect(route.activeOrder).toBe(8);
  });

  it("advances after visiting the active work and completes at Las Oceánides", () => {
    const route = manager();
    TEST_ARTWORK_IDS.forEach((id, index) => {
      route.setActive(index + 1);
      route.visit(id);
    });
    expect(route.completed).toBe(true);
    expect(route.visited.size).toBe(8);
    expect(route.active.title).toBe("Las Oceánides");
  });

  it("computes horizontal guidance without moving the visitor", () => {
    const route = manager();
    route.setActive(2);
    const visitor = new Vector3(0, 1.65, 0);
    const guidance = route.guidance(visitor);
    expect(guidance.distance).toBe(1);
    expect(visitor.toArray()).toEqual([0, 1.65, 0]);
  });

  it("guides cross-room targets through the passage instead of through a wall", () => {
    const route = manager();
    route.setActive(5);
    const beforePassage = route.guidance(new Vector3(0, 1.65, 2));
    expect(beforePassage.viaPassage).toBe(true);
    expect(beforePassage.direction.x).toBeGreaterThan(0);
    expect(beforePassage.direction.z).toBeLessThan(0);

    const insideTargetRoom = route.guidance(new Vector3(4, 1.65, 0));
    expect(insideTargetRoom.viaPassage).toBe(false);

    route.setActive(1);
    const returning = route.guidance(new Vector3(5, 1.65, 2));
    expect(returning.viaPassage).toBe(true);
    expect(returning.direction.x).toBeLessThan(0);
    expect(returning.direction.z).toBeLessThan(0);
  });
});
