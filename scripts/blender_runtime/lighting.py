"""Semantic atmosphere, painting spots and preview camera."""

import bpy
from mathutils import Vector

from blender_runtime.geometry import PAINTING_OFFSET, north_wall_x

LIGHTING = {
    "soft": (450.0, 1.30),
    "standard": (650.0, 1.20),
    "focal": (900.0, 1.10),
}

# Adapter-owned RGB intent mapping. Blender converts these values for the active view transform.
TEMPERATURE = {
    "cool": (0.78, 0.86, 1.0),
    "neutral": (1.0, 0.93, 0.80),
    "warm": (1.0, 0.72, 0.50),
}


def configure_world(room_spec):
    """Create a low-strength semantic ambient world."""
    world = bpy.data.worlds.new("VM_WORLD")
    bpy.context.scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    atmosphere = room_spec["atmosphere"]
    background.inputs["Color"].default_value = (*TEMPERATURE[atmosphere["light_temperature"]], 1.0)
    background.inputs["Strength"].default_value = 0.05 + 0.25 * atmosphere["ambient_brightness"]


def add_spotlight(painting, room_spec, collection):
    """Create and aim one deterministic SPOT light for a painting."""
    dimensions = room_spec["dimensions"]
    target = Vector(
        (
            north_wall_x(painting["position"], dimensions["width"]),
            dimensions["depth"] / 2 - PAINTING_OFFSET,
            painting["center_height"],
        )
    )
    data = bpy.data.lights.new(f"light_data_{painting['artwork_id']}", type="SPOT")
    energy, spot_size = LIGHTING[painting["lighting"]]
    data.energy = energy
    data.spot_size = spot_size
    data.spot_blend = 0.35
    data.color = TEMPERATURE[room_spec["atmosphere"]["light_temperature"]]
    item = bpy.data.objects.new(f"light_{painting['artwork_id']}", data)
    item.location = (target.x, target.y - 2.0, min(target.z + 1.5, dimensions["height"] - 0.25))
    item.rotation_euler = (target - item.location).to_track_quat("-Z", "Y").to_euler()
    item["artwork_id"] = painting["artwork_id"]
    item["lighting_intent"] = painting["lighting"]
    collection.objects.link(item)
    return item


def add_preview_camera(spec, collection):
    """Place one fixed-lens camera framing both north-wall paintings."""
    room = spec["room"]
    dimensions = room["dimensions"]
    centers = [
        north_wall_x(painting["position"], dimensions["width"]) for painting in spec["paintings"]
    ]
    mean_x = sum(centers) / len(centers)
    mean_z = sum(painting["center_height"] for painting in spec["paintings"]) / len(
        spec["paintings"]
    )
    target = Vector((mean_x, dimensions["depth"] / 2 - PAINTING_OFFSET, mean_z))
    data = bpy.data.cameras.new("camera_preview_data")
    data.lens = 45.0
    data.clip_start = 0.05
    data.clip_end = 100.0
    item = bpy.data.objects.new("camera_preview", data)
    item.location = (mean_x, -dimensions["depth"] / 2 + 1.5, 1.65)
    item.rotation_euler = (target - item.location).to_track_quat("-Z", "Y").to_euler()
    collection.objects.link(item)
    bpy.context.scene.camera = item
    return item
