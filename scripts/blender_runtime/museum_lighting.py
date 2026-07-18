"""Per-room fill, generic painting spots and visitor spawn."""

import bpy
from mathutils import Vector

from blender_runtime.lighting import LIGHTING, TEMPERATURE
from blender_runtime.museum_paintings import INWARD, wall_center

ROOM_FILL_BASE_ENERGY = 40.0
ROOM_FILL_BRIGHTNESS_ENERGY = 160.0


def configure_complete_world():
    world = bpy.data.worlds.new("VM_WORLD")
    bpy.context.scene.world = world
    world.use_nodes = True
    background = world.node_tree.nodes.get("Background")
    background.inputs["Color"].default_value = (0.72, 0.75, 0.80, 1.0)
    background.inputs["Strength"].default_value = 0.03


def add_room_fill(room, collection):
    # KHR_lights_punctual cannot represent Blender AREA lights. A large,
    # low-energy POINT keeps the fill Blender-authored and exports it to GLB.
    data = bpy.data.lights.new(f"fill_data_{room['id']}", type="POINT")
    brightness = room["atmosphere"]["ambient_brightness"]
    data.energy = ROOM_FILL_BASE_ENERGY + ROOM_FILL_BRIGHTNESS_ENERGY * brightness
    data.shadow_soft_size = 0.30 * min(room["dimensions"]["width"], room["dimensions"]["depth"])
    data.color = TEMPERATURE[room["atmosphere"]["light_temperature"]]
    item = bpy.data.objects.new(f"fill_{room['id']}", data)
    ox, oy, _ = room["origin"]
    item.location = (ox, oy, room["dimensions"]["height"] - 0.35)
    item.rotation_euler = (0, 0, 0)
    item["room_id"] = room["id"]
    item["lighting_role"] = "room_fill"
    collection.objects.link(item)
    return item


def add_complete_spot(painting, room, collection):
    target = wall_center(painting, room, 0.04)
    inward = INWARD[painting["wall"]]
    location = target + inward * 2.0 + Vector((0, 0, 1.5))
    location.z = min(location.z, room["dimensions"]["height"] - 0.25)
    data = bpy.data.lights.new(f"light_data_{painting['artwork_id']}", type="SPOT")
    energy, size = LIGHTING[painting["lighting"]]
    data.energy = energy
    data.spot_size = size
    data.spot_blend = 0.65
    data.color = TEMPERATURE[room["atmosphere"]["light_temperature"]]
    item = bpy.data.objects.new(f"light_{painting['artwork_id']}", data)
    item.location = location
    item.rotation_euler = (target - location).to_track_quat("-Z", "Y").to_euler()
    item["artwork_id"] = painting["artwork_id"]
    item["room_id"] = painting["room_id"]
    item["lighting_intent"] = painting["lighting"]
    collection.objects.link(item)
    return item


def add_visitor_spawn(spec, collection):
    room = next(room for room in spec["rooms"] if room["id"] == spec["entrance_room_id"])
    first = next(painting for painting in spec["paintings"] if painting["room_id"] == room["id"])
    target = wall_center(first, room, 0.04)
    ox, oy, _ = room["origin"]
    location = Vector(
        (
            ox - min(3.0, room["dimensions"]["width"] * 0.28),
            oy - min(2.5, room["dimensions"]["depth"] * 0.28),
            1.65,
        )
    )
    rotation = (target - location).to_track_quat("-Z", "Y").to_euler()
    spawn = bpy.data.objects.new("visitor_spawn", None)
    spawn.location = location
    spawn.rotation_euler = rotation
    spawn["room_id"] = room["id"]
    spawn["spawn_kind"] = "visitor"
    collection.objects.link(spawn)
    data = bpy.data.cameras.new("camera_visitor_spawn_data")
    data.lens = 35.0
    camera = bpy.data.objects.new("camera_visitor_spawn", data)
    camera.location = location
    camera.rotation_euler = rotation
    camera["room_id"] = room["id"]
    camera["camera_kind"] = "visitor_spawn"
    collection.objects.link(camera)
    bpy.context.scene.camera = camera
    return spawn, camera
