"""Generic room shells, doorway segmentation and optional connecting corridor."""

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
    """Build one or two room shells and their optional open corridor."""
    collections = {}
    connection = spec["connections"][0] if spec["connections"] else None
    for room in spec["rooms"]:
        collection = bpy.data.collections.new(f"VM_ROOM_{room['id']}")
        bpy.context.scene.collection.children.link(collection)
        collections[room["id"]] = collection
        _create_room(
            room,
            connection,
            collection,
            materials[room["id"]],
            materials["floor"],
        )
    connection_collection = None
    if connection is not None:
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
    endpoint = _room_endpoint(room["id"], connection)
    connected_wall = endpoint["wall"] if endpoint is not None else None
    for wall in ("north", "east", "south", "west"):
        if wall == connected_wall:
            _create_door_wall(room, connection, endpoint, wall, collection, wall_material)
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


def _create_door_wall(room, connection, endpoint, wall, collection, material):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    height = room["dimensions"]["height"]
    ox, oy, _ = room["origin"]
    half_door = connection["doorway_width"] / 2
    wall_length = depth if wall in {"east", "west"} else width
    door_center = (endpoint["position"] - 0.5) * wall_length
    before_length = door_center + wall_length / 2 - half_door
    after_length = wall_length / 2 - door_center - half_door
    segments = (
        ("before", -wall_length / 2 + before_length / 2, before_length),
        ("after", wall_length / 2 - after_length / 2, after_length),
    )
    for suffix, tangent, segment_length in segments:
        if wall in {"east", "west"}:
            sign = 1 if wall == "east" else -1
            location = (ox + sign * (width / 2 + WALL_THICKNESS / 2), oy + tangent, height / 2)
            dimensions = (WALL_THICKNESS, segment_length, height)
        else:
            sign = 1 if wall == "north" else -1
            location = (ox + tangent, oy + sign * (depth / 2 + WALL_THICKNESS / 2), height / 2)
            dimensions = (segment_length, WALL_THICKNESS, height)
        item = create_box(
            f"VM_ARCH_{room['id']}_wall_{wall}_{suffix}",
            location,
            dimensions,
            collection,
            material,
        )
        _architecture_properties(item, "wall", room_id=room["id"])
        item["wall"] = wall
    doorway_height = connection["doorway_height"]
    lintel_height = height - doorway_height
    if wall in {"east", "west"}:
        sign = 1 if wall == "east" else -1
        lintel_location = (
            ox + sign * (width / 2 + WALL_THICKNESS / 2),
            oy + door_center,
            doorway_height + lintel_height / 2,
        )
        lintel_dimensions = (WALL_THICKNESS, connection["doorway_width"], lintel_height)
    else:
        sign = 1 if wall == "north" else -1
        lintel_location = (
            ox + door_center,
            oy + sign * (depth / 2 + WALL_THICKNESS / 2),
            doorway_height + lintel_height / 2,
        )
        lintel_dimensions = (connection["doorway_width"], WALL_THICKNESS, lintel_height)
    lintel = create_box(
        f"VM_ARCH_{room['id']}_wall_{wall}_lintel",
        lintel_location,
        lintel_dimensions,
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
    axis_x = connection["axis"] == "x"
    floor_dimensions = (
        (length, width, FLOOR_THICKNESS) if axis_x else (width, length, FLOOR_THICKNESS)
    )
    side_dimensions = (
        (inner_length, WALL_THICKNESS, height) if axis_x else (WALL_THICKNESS, inner_length, height)
    )
    side_a = (
        (ox, oy + width / 2 + WALL_THICKNESS / 2, height / 2)
        if axis_x
        else (
            ox + width / 2 + WALL_THICKNESS / 2,
            oy,
            height / 2,
        )
    )
    side_b = (
        (ox, oy - width / 2 - WALL_THICKNESS / 2, height / 2)
        if axis_x
        else (
            ox - width / 2 - WALL_THICKNESS / 2,
            oy,
            height / 2,
        )
    )
    ceiling_dimensions = (
        (inner_length, width, FLOOR_THICKNESS)
        if axis_x
        else (
            width,
            inner_length,
            FLOOR_THICKNESS,
        )
    )
    parts = [
        (
            "VM_CORRIDOR_floor",
            (ox, oy, -FLOOR_THICKNESS / 2),
            floor_dimensions,
            materials["floor"],
            "floor",
        ),
        (
            "VM_CORRIDOR_wall_a",
            side_a,
            side_dimensions,
            materials["corridor"],
            "wall",
        ),
        (
            "VM_CORRIDOR_wall_b",
            side_b,
            side_dimensions,
            materials["corridor"],
            "wall",
        ),
        (
            "VM_CORRIDOR_ceiling",
            (ox, oy, height + FLOOR_THICKNESS / 2),
            ceiling_dimensions,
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


def _room_endpoint(room_id, connection):
    if connection is None:
        return None
    if connection["from_endpoint"]["room_id"] == room_id:
        return connection["from_endpoint"]
    if connection["to_endpoint"]["room_id"] == room_id:
        return connection["to_endpoint"]
    raise ValueError(f"Connection does not reference room {room_id}.")
