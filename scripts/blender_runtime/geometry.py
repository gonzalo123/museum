"""Deterministic Blender geometry primitives for the vertical slice."""

import bpy

WALL_THICKNESS = 0.20
FLOOR_THICKNESS = 0.10
FRAME_BORDER = 0.03
FRAME_DEPTH = 0.06
PAINTING_OFFSET = 0.04


def reset_scene():
    """Remove factory-startup objects and collections."""
    bpy.ops.object.select_all(action="SELECT")
    bpy.ops.object.delete(use_global=False)
    for collection in list(bpy.data.collections):
        bpy.data.collections.remove(collection)


def create_room(spec, wall_material, floor_material):
    """Create one floor and four wall boxes extending outside exact interior bounds."""
    dimensions = spec["room"]["dimensions"]
    width = dimensions["width"]
    depth = dimensions["depth"]
    height = dimensions["height"]
    collection = bpy.data.collections.new("VM_ROOM_bodies-of-nature")
    bpy.context.scene.collection.children.link(collection)

    floor = create_box(
        "VM_ARCH_floor",
        (0.0, 0.0, -FLOOR_THICKNESS / 2),
        (width, depth, FLOOR_THICKNESS),
        collection,
        floor_material,
    )
    floor["room_id"] = spec["room"]["id"]
    walls = {
        "north": (
            (0.0, depth / 2 + WALL_THICKNESS / 2, height / 2),
            (width, WALL_THICKNESS, height),
        ),
        "east": (
            (width / 2 + WALL_THICKNESS / 2, 0.0, height / 2),
            (WALL_THICKNESS, depth, height),
        ),
        "south": (
            (0.0, -depth / 2 - WALL_THICKNESS / 2, height / 2),
            (width, WALL_THICKNESS, height),
        ),
        "west": (
            (-width / 2 - WALL_THICKNESS / 2, 0.0, height / 2),
            (WALL_THICKNESS, depth, height),
        ),
    }
    for wall, (location, size) in walls.items():
        item = create_box(
            f"VM_ARCH_wall_{wall}",
            location,
            size,
            collection,
            wall_material,
        )
        item["room_id"] = spec["room"]["id"]
        item["wall"] = wall
    return collection


def create_box(name, location, dimensions, collection, material):
    """Create one applied-scale box and move it into the room collection."""
    bpy.ops.mesh.primitive_cube_add(location=location)
    item = bpy.context.object
    item.name = name
    item.dimensions = dimensions
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to_collection(item, collection)
    item.data.materials.append(material)
    return item


def move_to_collection(item, collection):
    """Ensure an object belongs only to the deterministic room collection."""
    for current in list(item.users_collection):
        current.objects.unlink(item)
    collection.objects.link(item)


def north_wall_x(position, width):
    """Translate normalized north-wall position to world X."""
    return -width / 2 + position * width
