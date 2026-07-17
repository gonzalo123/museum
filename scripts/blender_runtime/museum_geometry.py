"""Two-room shell, doorway segmentation and connecting corridor."""

import bpy

from blender_runtime.geometry import (
    FLOOR_THICKNESS,
    WALL_THICKNESS,
    create_box,
    reset_scene,
)


def reset_complete_scene():
    reset_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0


def create_complete_architecture(spec, materials):
    """Build both room shells and the exact open corridor."""
    collections = {}
    for room in spec["rooms"]:
        collection = bpy.data.collections.new(f"VM_ROOM_{room['id']}")
        bpy.context.scene.collection.children.link(collection)
        collections[room["id"]] = collection
        _create_room(
            room,
            spec["connections"][0],
            collection,
            materials[room["id"]],
            materials["floor"],
        )
    connection = spec["connections"][0]
    connection_collection = bpy.data.collections.new(f"VM_CONNECTION_{connection['id']}")
    bpy.context.scene.collection.children.link(connection_collection)
    _create_corridor(connection, connection_collection, materials)
    return collections, connection_collection


def _create_room(room, connection, collection, wall_material, floor_material):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    ox, oy, _ = room["origin"]
    floor = create_box(
        f"VM_ARCH_{room['id']}_floor",
        (ox, oy, -FLOOR_THICKNESS / 2),
        (width, depth, FLOOR_THICKNESS),
        collection,
        floor_material,
    )
    _architecture_properties(floor, "floor", room_id=room["id"])
    connected_wall = "east" if room["id"] == "bodies-of-nature" else "west"
    for wall in ("north", "east", "south", "west"):
        if wall == connected_wall:
            _create_door_wall(room, connection, wall, collection, wall_material)
        else:
            location, dimensions = _full_wall_transform(room, wall)
            item = create_box(
                f"VM_ARCH_{room['id']}_wall_{wall}",
                location,
                dimensions,
                collection,
                wall_material,
            )
            _architecture_properties(item, "wall", room_id=room["id"])
            item["wall"] = wall


def _create_door_wall(room, connection, wall, collection, material):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    height = room["dimensions"]["height"]
    ox, oy, _ = room["origin"]
    half_door = connection["doorway_width"] / 2
    segment_length = depth / 2 - half_door
    x = ox + (width / 2 + WALL_THICKNESS / 2) * (1 if wall == "east" else -1)
    for suffix, y in (
        ("before", oy - (depth / 2 + half_door) / 2),
        ("after", oy + (depth / 2 + half_door) / 2),
    ):
        item = create_box(
            f"VM_ARCH_{room['id']}_wall_{wall}_{suffix}",
            (x, y, height / 2),
            (WALL_THICKNESS, segment_length, height),
            collection,
            material,
        )
        _architecture_properties(item, "wall", room_id=room["id"])
        item["wall"] = wall
    doorway_height = connection["doorway_height"]
    lintel_height = height - doorway_height
    lintel = create_box(
        f"VM_ARCH_{room['id']}_wall_{wall}_lintel",
        (x, oy, doorway_height + lintel_height / 2),
        (WALL_THICKNESS, connection["doorway_width"], lintel_height),
        collection,
        material,
    )
    _architecture_properties(lintel, "lintel", room_id=room["id"])
    lintel["wall"] = wall


def _create_corridor(connection, collection, materials):
    ox, oy, _ = connection["corridor_origin"]
    length = connection["corridor_length"]
    inner_length = length - 2 * WALL_THICKNESS
    width = connection["doorway_width"]
    height = connection["doorway_height"]
    parts = [
        (
            "VM_CORRIDOR_floor",
            (ox, oy, -FLOOR_THICKNESS / 2),
            (length, width, FLOOR_THICKNESS),
            materials["floor"],
            "floor",
        ),
        (
            "VM_CORRIDOR_wall_north",
            (ox, oy + width / 2 + WALL_THICKNESS / 2, height / 2),
            (inner_length, WALL_THICKNESS, height),
            materials["corridor"],
            "wall",
        ),
        (
            "VM_CORRIDOR_wall_south",
            (ox, oy - width / 2 - WALL_THICKNESS / 2, height / 2),
            (inner_length, WALL_THICKNESS, height),
            materials["corridor"],
            "wall",
        ),
        (
            "VM_CORRIDOR_ceiling",
            (ox, oy, height + FLOOR_THICKNESS / 2),
            (inner_length, width, FLOOR_THICKNESS),
            materials["corridor"],
            "ceiling",
        ),
    ]
    for name, location, dimensions, material, kind in parts:
        item = create_box(name, location, dimensions, collection, material)
        _architecture_properties(item, kind, connection_id=connection["id"])


def _full_wall_transform(room, wall):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    height = room["dimensions"]["height"]
    ox, oy, _ = room["origin"]
    if wall == "north":
        return (ox, oy + depth / 2 + WALL_THICKNESS / 2, height / 2), (
            width,
            WALL_THICKNESS,
            height,
        )
    if wall == "south":
        return (ox, oy - depth / 2 - WALL_THICKNESS / 2, height / 2), (
            width,
            WALL_THICKNESS,
            height,
        )
    sign = 1 if wall == "east" else -1
    return (ox + sign * (width / 2 + WALL_THICKNESS / 2), oy, height / 2), (
        WALL_THICKNESS,
        depth,
        height,
    )


def _architecture_properties(item, kind, *, room_id=None, connection_id=None):
    item["collider"] = True
    item["structure_kind"] = kind
    if room_id is not None:
        item["room_id"] = room_id
    if connection_id is not None:
        item["connection_id"] = connection_id
