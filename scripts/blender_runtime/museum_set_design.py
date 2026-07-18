"""Procedural scenography layered over the deterministic museum shell."""

import math
import random

import bpy
from mathutils import Vector

from blender_runtime.geometry import WALL_THICKNESS, create_box, move_to_collection
from blender_runtime.museum_paintings import (
    INWARD,
    PAINTING_OFFSET,
    TANGENT,
    wall_center,
)
from blender_runtime.museum_theme import create_exhibition_themes


def create_complete_scenography(spec, collections, connection_collection, materials, themes):
    """Create a cohesive gallery set without changing navigation colliders."""
    rooms = {room["id"]: room for room in spec["rooms"]}
    connection = spec["connections"][0] if spec["connections"] else None
    for room in spec["rooms"]:
        collection = collections[room["id"]]
        theme = themes[room["id"]]
        _create_baseboards(room, connection, collection, materials["trim"])
        _create_ceiling_cove(room, collection, materials)
        _create_floor_medallion(room, collection, materials[f"metal:{room['id']}"])
        if theme["form"] == "radial":
            _create_radial_canopy(room, collection, materials, theme)
        else:
            _create_wave_canopy(room, collection, materials, theme)

    for painting in spec["paintings"]:
        room = rooms[painting["room_id"]]
        _create_artwork_backdrop(
            painting,
            room,
            collections[painting["room_id"]],
            materials,
        )

    if connection is not None:
        for room in spec["rooms"]:
            _create_portal(
                room,
                connection,
                collections[room["id"]],
                materials[f"metal:{room['id']}"],
            )
        _create_corridor_ribs(spec, connection, connection_collection, materials)
    route_collection = connection_collection or collections[spec["entrance_room_id"]]
    _create_route_inlay(spec, route_collection, materials["bronze"])


def expected_scenography_names(spec):
    themes = create_exhibition_themes(spec)
    connection = spec["connections"][0] if spec["connections"] else None
    names = {"VM_SET_route_inlay"}
    for room in spec["rooms"]:
        room_id = room["id"]
        names.add(f"VM_SET_floor_medallion_{room_id}")
        if connection is not None:
            names.update(
                {
                    f"VM_SET_portal_{room_id}_left",
                    f"VM_SET_portal_{room_id}_right",
                    f"VM_SET_portal_{room_id}_top",
                }
            )
        names.update(
            f"VM_SET_baseboard_{name.removeprefix('VM_ARCH_')}"
            for name in _wall_names(room, connection)
        )
        names.update(f"VM_SET_cove_{room_id}_{wall}" for wall in ("north", "east", "south", "west"))
        theme = themes[room_id]
        names.update(
            f"VM_SET_canopy_{room_id}_{index:02d}" for index in range(1, theme["element_count"] + 1)
        )
        if theme["form"] == "radial":
            names.add(f"VM_SET_canopy_halo_{room_id}")
    for painting in spec["paintings"]:
        artwork_id = painting["artwork_id"]
        names.update({f"VM_SET_backdrop_{artwork_id}", f"VM_SET_backdrop_accent_{artwork_id}"})
    if connection is not None:
        for index in range(1, 6):
            names.update(
                {
                    f"VM_SET_corridor_rib_{index:02d}_a",
                    f"VM_SET_corridor_rib_{index:02d}_b",
                    f"VM_SET_corridor_rib_{index:02d}_top",
                }
            )
    return names


def _create_baseboards(room, connection, collection, material):
    for name in _wall_names(room, connection):
        wall = bpy.data.objects[name]
        wall_name = wall["wall"]
        inward = INWARD[wall_name]
        location = wall.location + inward * (WALL_THICKNESS / 2 + 0.02)
        location.z = 0.09
        dimensions = (
            (wall.dimensions.x, 0.04, 0.18)
            if wall_name in {"north", "south"}
            else (0.04, wall.dimensions.y, 0.18)
        )
        _box(
            f"VM_SET_baseboard_{name.removeprefix('VM_ARCH_')}",
            location,
            dimensions,
            collection,
            material,
            "baseboard",
        )


def _create_artwork_backdrop(painting, room, collection, materials):
    center = wall_center(painting, room, PAINTING_OFFSET)
    inward = INWARD[painting["wall"]]
    tangent = TANGENT[painting["wall"]]
    width = painting["display_width"] + 0.55
    height = min(painting["display_height"] + 0.55, 3.45)
    accent_length = min(0.52, width * 0.24)
    location = center - inward * 0.028
    if painting["wall"] in {"north", "south"}:
        dimensions = (width, 0.024, height)
        accent_dimensions = (accent_length, 0.035, 0.028)
    else:
        dimensions = (0.024, width, height)
        accent_dimensions = (0.035, accent_length, 0.028)
    backdrop = _box(
        f"VM_SET_backdrop_{painting['artwork_id']}",
        location,
        dimensions,
        collection,
        materials[f"panel:{painting['room_id']}"],
        "artwork_backdrop",
    )
    _bevel(backdrop, 0.011)
    # Keep the wall area beside and below every painting clear for its physical
    # label. A short upper reveal adds hierarchy without crossing interactive UI.
    accent_location = (
        location
        - tangent * (width / 2 - accent_length / 2 - 0.08)
        + inward * 0.014
        + Vector((0, 0, height / 2 - 0.065))
    )
    _box(
        f"VM_SET_backdrop_accent_{painting['artwork_id']}",
        accent_location,
        accent_dimensions,
        collection,
        materials[f"metal:{painting['room_id']}"],
        "artwork_accent",
    )


def _create_ceiling_cove(room, collection, materials):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    height = room["dimensions"]["height"]
    ox, oy, _ = room["origin"]
    glow = materials[f"glow:{room['id']}"]
    wall_data = {
        "north": ((ox, oy + depth / 2 - 0.13, height - 0.18), (width - 0.25, 0.025, 0.025)),
        "south": ((ox, oy - depth / 2 + 0.13, height - 0.18), (width - 0.25, 0.025, 0.025)),
        "east": ((ox + width / 2 - 0.13, oy, height - 0.18), (0.025, depth - 0.25, 0.025)),
        "west": ((ox - width / 2 + 0.13, oy, height - 0.18), (0.025, depth - 0.25, 0.025)),
    }
    for wall, (location, dimensions) in wall_data.items():
        _box(
            f"VM_SET_cove_{room['id']}_{wall}",
            location,
            dimensions,
            collection,
            glow if wall in {"north", "south"} else materials[f"metal:{room['id']}"],
            "ceiling_cove",
        )


def _create_portal(room, connection, collection, material):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    ox, oy, _ = room["origin"]
    endpoint = (
        connection["from_endpoint"]
        if connection["from_endpoint"]["room_id"] == room["id"]
        else connection["to_endpoint"]
    )
    half_door = connection["doorway_width"] / 2
    height = connection["doorway_height"]
    wall = endpoint["wall"]
    tangent_length = depth if wall in {"east", "west"} else width
    center = (endpoint["position"] - 0.5) * tangent_length
    if wall in {"east", "west"}:
        sign = 1 if wall == "east" else -1
        surface = ox + sign * width / 2 - sign * 0.018
        side_locations = (
            ("left", (surface, oy + center - half_door - 0.045, height / 2)),
            ("right", (surface, oy + center + half_door + 0.045, height / 2)),
        )
        side_dimensions = (0.036, 0.075, height)
        top_location = (surface, oy + center, height + 0.045)
        top_dimensions = (0.036, connection["doorway_width"] + 0.15, 0.075)
    else:
        sign = 1 if wall == "north" else -1
        surface = oy + sign * depth / 2 - sign * 0.018
        side_locations = (
            ("left", (ox + center - half_door - 0.045, surface, height / 2)),
            ("right", (ox + center + half_door + 0.045, surface, height / 2)),
        )
        side_dimensions = (0.075, 0.036, height)
        top_location = (ox + center, surface, height + 0.045)
        top_dimensions = (connection["doorway_width"] + 0.15, 0.036, 0.075)
    for suffix, location in side_locations:
        _box(
            f"VM_SET_portal_{room['id']}_{suffix}",
            location,
            side_dimensions,
            collection,
            material,
            "portal",
        )
    _box(
        f"VM_SET_portal_{room['id']}_top",
        top_location,
        top_dimensions,
        collection,
        material,
        "portal",
    )


def _create_corridor_ribs(spec, connection, collection, materials):
    ox, oy, _ = connection["corridor_origin"]
    half_length = connection["corridor_length"] / 2 - WALL_THICKNESS - 0.05
    half_width = connection["doorway_width"] / 2
    height = connection["doorway_height"]
    axis_x = connection["axis"] == "x"
    for index in range(1, 6):
        coordinate = (ox if axis_x else oy) - half_length + (index - 1) * (half_length * 2 / 4)
        if index == 2:
            material = materials[f"glow:{spec['rooms'][0]['id']}"]
        elif index == 4:
            material = materials[f"glow:{spec['rooms'][1]['id']}"]
        else:
            material = materials["bronze"]
        sides = (
            (
                ("a", (coordinate, oy + half_width - 0.018, height / 2)),
                ("b", (coordinate, oy - half_width + 0.018, height / 2)),
            )
            if axis_x
            else (
                ("a", (ox + half_width - 0.018, coordinate, height / 2)),
                ("b", (ox - half_width + 0.018, coordinate, height / 2)),
            )
        )
        side_dimensions = (0.035, 0.03, height) if axis_x else (0.03, 0.035, height)
        for suffix, location in sides:
            _box(
                f"VM_SET_corridor_rib_{index:02d}_{suffix}",
                location,
                side_dimensions,
                collection,
                material,
                "corridor_rib",
            )
        top_location = (
            (coordinate, oy, height - 0.018) if axis_x else (ox, coordinate, height - 0.018)
        )
        top_dimensions = (
            (0.035, connection["doorway_width"] - 0.04, 0.03)
            if axis_x
            else (connection["doorway_width"] - 0.04, 0.035, 0.03)
        )
        _box(
            f"VM_SET_corridor_rib_{index:02d}_top",
            top_location,
            top_dimensions,
            collection,
            material,
            "corridor_rib",
        )


def _create_route_inlay(spec, collection, material):
    first = spec["rooms"][0]
    fox, foy, _ = first["origin"]
    if spec["connections"]:
        second = spec["rooms"][1]
        cox, coy, _ = spec["connections"][0]["corridor_origin"]
        sox, soy, _ = second["origin"]
        points = [
            (fox - 2.0, foy - 1.0, 0.012),
            (fox, foy, 0.012),
            (cox, coy, 0.012),
            (sox, soy, 0.012),
        ]
    else:
        points = [(fox - 2.0, foy, 0.012), (fox, foy, 0.012), (fox + 2.0, foy, 0.012)]
    _curve_mesh(
        "VM_SET_route_inlay",
        points,
        0.018,
        collection,
        material,
        "route_inlay",
        smooth=False,
    )


def _create_floor_medallion(room, collection, material):
    ox, oy, _ = room["origin"]
    _torus(
        f"VM_SET_floor_medallion_{room['id']}",
        (ox, oy, 0.016),
        0.72,
        0.018,
        collection,
        material,
        "floor_inlay",
    )


def _create_radial_canopy(room, collection, materials, theme):
    ox, oy, _ = room["origin"]
    center = Vector((ox, oy, 3.72))
    rng = random.Random(theme["seed"])
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    endpoints = []
    for index in range(theme["element_count"]):
        angle = index * math.tau / theme["element_count"] + rng.uniform(-0.18, 0.18)
        endpoints.append(
            (
                math.cos(angle) * width * rng.uniform(0.34, 0.43),
                math.sin(angle) * depth * rng.uniform(0.34, 0.43),
            )
        )
    for index, (dx, dy) in enumerate(endpoints, start=1):
        end = Vector((ox + dx, oy + dy, 3.68 + 0.08 * math.sin(index)))
        side = Vector((-dy, dx, 0)).normalized() * (0.28 if index % 2 else -0.28)
        _curve_mesh(
            f"VM_SET_canopy_{room['id']}_{index:02d}",
            [center, center.lerp(end, 0.48) + side, end],
            0.045,
            collection,
            materials[f"glow:{room['id']}"]
            if index in {3, theme["element_count"]}
            else materials[f"metal:{room['id']}"],
            "ceiling_canopy",
        )
    _torus(
        f"VM_SET_canopy_halo_{room['id']}",
        center,
        0.68,
        0.028,
        collection,
        materials[f"glow:{room['id']}"],
        "ceiling_halo",
    )


def _create_wave_canopy(room, collection, materials, theme):
    ox, oy, _ = room["origin"]
    count = theme["element_count"]
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    for index in range(1, count + 1):
        dx = -width * 0.38 + (index - 1) * (width * 0.76 / max(count - 1, 1))
        points = []
        for point_index in range(5):
            dy = -depth * 0.42 + point_index * depth * 0.21
            wave = 0.14 * math.sin(point_index * math.pi / 2 + index * 0.7 + theme["phase"])
            points.append((ox + dx, oy + dy, 3.7 + wave))
        material = (
            materials[f"glow:{room['id']}"]
            if index in {2, max(2, count - 1)}
            else materials[f"metal:{room['id']}"]
        )
        _curve_mesh(
            f"VM_SET_canopy_{room['id']}_{index:02d}",
            points,
            0.045,
            collection,
            material,
            "ceiling_wave",
        )


def _wall_names(room, connection):
    if connection is None:
        return [f"VM_ARCH_{room['id']}_wall_{wall}" for wall in ("north", "east", "south", "west")]
    endpoint = (
        connection["from_endpoint"]
        if connection["from_endpoint"]["room_id"] == room["id"]
        else connection["to_endpoint"]
    )
    connected = endpoint["wall"]
    names = []
    for wall in ("north", "east", "south", "west"):
        base = f"VM_ARCH_{room['id']}_wall_{wall}"
        if wall == connected:
            names.extend((f"{base}_before", f"{base}_after"))
        else:
            names.append(base)
    return names


def _box(name, location, dimensions, collection, material, role):
    item = create_box(name, location, dimensions, collection, material)
    item["design_role"] = role
    return item


def _bevel(item, width):
    modifier = item.modifiers.new(name="VM_SET_bevel", type="BEVEL")
    modifier.width = width
    modifier.segments = 3
    bpy.context.view_layer.objects.active = item
    item.select_set(True)
    bpy.ops.object.modifier_apply(modifier=modifier.name)


def _torus(
    name,
    location,
    major_radius,
    minor_radius,
    collection,
    material,
    role,
    *,
    rotation=(0, 0, 0),
    scale=(1, 1, 1),
):
    bpy.ops.mesh.primitive_torus_add(
        align="WORLD",
        major_segments=64,
        minor_segments=8,
        location=location,
        rotation=rotation,
        major_radius=major_radius,
        minor_radius=minor_radius,
    )
    item = bpy.context.object
    item.name = name
    item.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    move_to_collection(item, collection)
    item.data.materials.append(material)
    item["design_role"] = role
    return item


def _curve_mesh(name, points, bevel_depth, collection, material, role, *, smooth=True):
    curve = bpy.data.curves.new(f"mesh_{name}", type="CURVE")
    curve.dimensions = "3D"
    curve.resolution_u = 3
    curve.bevel_depth = bevel_depth
    curve.bevel_resolution = 3
    spline = curve.splines.new("NURBS" if smooth else "POLY")
    spline.points.add(len(points) - 1)
    for point, value in zip(spline.points, points, strict=True):
        point.co = (*value, 1)
    if smooth:
        spline.order_u = min(3, len(points))
        spline.use_endpoint_u = True
    item = bpy.data.objects.new(name, curve)
    collection.objects.link(item)
    curve.materials.append(material)
    item["design_role"] = role
    bpy.ops.object.select_all(action="DESELECT")
    item.select_set(True)
    bpy.context.view_layer.objects.active = item
    bpy.ops.object.convert(target="MESH")
    return item
