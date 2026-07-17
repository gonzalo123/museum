"""Wall-independent painting, frame, label and route-stop construction."""

import math

import bpy
from mathutils import Vector

from blender_runtime.geometry import FRAME_BORDER, FRAME_DEPTH, PAINTING_OFFSET
from blender_runtime.materials import create_painting_material

ROTATION_Z = {"north": 0.0, "east": -math.pi / 2, "south": math.pi, "west": math.pi / 2}
INWARD = {
    "north": Vector((0, -1, 0)),
    "east": Vector((-1, 0, 0)),
    "south": Vector((0, 1, 0)),
    "west": Vector((1, 0, 0)),
}
TANGENT = {
    "north": Vector((1, 0, 0)),
    "east": Vector((0, -1, 0)),
    "south": Vector((-1, 0, 0)),
    "west": Vector((0, 1, 0)),
}


def add_complete_painting(painting, room, build_root, collection, frame_material):
    center = wall_center(painting, room, PAINTING_OFFSET)
    width = painting["display_width"]
    height = painting["display_height"]
    mesh = bpy.data.meshes.new(f"mesh_artwork_{painting['artwork_id']}")
    mesh.from_pydata(
        [
            (-width / 2, 0, -height / 2),
            (width / 2, 0, -height / 2),
            (width / 2, 0, height / 2),
            (-width / 2, 0, height / 2),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    for loop, uv in zip(
        mesh.polygons[0].loop_indices,
        ((0, 0), (1, 0), (1, 1), (0, 1)),
        strict=True,
    ):
        uv_layer.data[loop].uv = uv
    item = bpy.data.objects.new(f"artwork_{painting['artwork_id']}", mesh)
    collection.objects.link(item)
    item.location = center
    item.rotation_euler.z = ROTATION_Z[painting["wall"]]
    material, image = create_painting_material(
        painting["artwork_id"], build_root / painting["texture_path"]
    )
    mesh.materials.append(material)
    properties = {
        "artwork_id": painting["artwork_id"],
        "title": painting["title"],
        "author": painting["author"],
        "room_id": painting["room_id"],
        "route_order": painting["route_order"],
        "interactive": True,
        "focal_point": painting["focal_point"],
        "texture_sha256": painting["texture_sha256"],
    }
    for key, value in properties.items():
        item[key] = value

    frame = _create_ring(painting, center, collection, frame_material)
    anchor = bpy.data.objects.new(f"label_anchor_{painting['artwork_id']}", None)
    anchor.empty_display_type = "PLAIN_AXES"
    anchor.empty_display_size = 0.05
    anchor.location = (
        center
        + TANGENT[painting["wall"]] * (width / 2 + FRAME_BORDER + 0.08)
        + Vector((0, 0, -height / 2))
    )
    collection.objects.link(anchor)
    for key in ("artwork_id", "room_id", "route_order"):
        anchor[key] = properties[key]

    stop = bpy.data.objects.new(
        f"route_stop_{painting['route_order']:02d}_{painting['artwork_id']}", None
    )
    stop.empty_display_type = "CIRCLE"
    stop.empty_display_size = 0.12
    stop.location = _clamped_route_location(center, painting["wall"], room)
    collection.objects.link(stop)
    for key in ("artwork_id", "room_id", "route_order"):
        stop[key] = properties[key]
    return item, frame, anchor, stop, image


def wall_center(painting, room, offset):
    width = room["dimensions"]["width"]
    depth = room["dimensions"]["depth"]
    ox, oy, _ = room["origin"]
    position = painting["position"]
    wall = painting["wall"]
    if wall == "north":
        base = Vector(
            (ox - width / 2 + position * width, oy + depth / 2, painting["center_height"])
        )
    elif wall == "east":
        base = Vector(
            (ox + width / 2, oy + depth / 2 - position * depth, painting["center_height"])
        )
    elif wall == "south":
        base = Vector(
            (ox + width / 2 - position * width, oy - depth / 2, painting["center_height"])
        )
    else:
        base = Vector(
            (ox - width / 2, oy - depth / 2 + position * depth, painting["center_height"])
        )
    return base + INWARD[wall] * offset


def _create_ring(painting, center, collection, material):
    width = painting["display_width"]
    height = painting["display_height"]
    bars = [
        (-width / 2 - FRAME_BORDER / 2, 0, FRAME_BORDER, height + 2 * FRAME_BORDER),
        (width / 2 + FRAME_BORDER / 2, 0, FRAME_BORDER, height + 2 * FRAME_BORDER),
        (0, height / 2 + FRAME_BORDER / 2, width, FRAME_BORDER),
        (0, -height / 2 - FRAME_BORDER / 2, width, FRAME_BORDER),
    ]
    vertices = []
    faces = []
    for cx, cz, size_x, size_z in bars:
        _append_box(vertices, faces, cx, cz, size_x, FRAME_DEPTH, size_z)
    mesh = bpy.data.meshes.new(f"mesh_frame_{painting['artwork_id']}")
    mesh.from_pydata(vertices, [], faces)
    mesh.update()
    frame = bpy.data.objects.new(f"frame_{painting['artwork_id']}", mesh)
    collection.objects.link(frame)
    wall_surface_center = center - INWARD[painting["wall"]] * PAINTING_OFFSET
    frame.location = wall_surface_center + INWARD[painting["wall"]] * (FRAME_DEPTH / 2)
    frame.rotation_euler.z = ROTATION_Z[painting["wall"]]
    mesh.materials.append(material)
    frame["artwork_id"] = painting["artwork_id"]
    frame["room_id"] = painting["room_id"]
    return frame


def _append_box(vertices, faces, cx, cz, sx, sy, sz):
    start = len(vertices)
    vertices.extend(
        [
            (cx - sx / 2, -sy / 2, cz - sz / 2),
            (cx + sx / 2, -sy / 2, cz - sz / 2),
            (cx + sx / 2, sy / 2, cz - sz / 2),
            (cx - sx / 2, sy / 2, cz - sz / 2),
            (cx - sx / 2, -sy / 2, cz + sz / 2),
            (cx + sx / 2, -sy / 2, cz + sz / 2),
            (cx + sx / 2, sy / 2, cz + sz / 2),
            (cx - sx / 2, sy / 2, cz + sz / 2),
        ]
    )
    faces.extend(
        tuple(start + index for index in face)
        for face in (
            (0, 1, 2, 3),
            (4, 7, 6, 5),
            (0, 4, 5, 1),
            (1, 5, 6, 2),
            (2, 6, 7, 3),
            (4, 0, 3, 7),
        )
    )


def _clamped_route_location(center, wall, room):
    location = center + INWARD[wall] * 1.5
    ox, oy, _ = room["origin"]
    half_width = room["dimensions"]["width"] / 2 - 0.5
    half_depth = room["dimensions"]["depth"] / 2 - 0.5
    location.x = min(max(location.x, ox - half_width), ox + half_width)
    location.y = min(max(location.y, oy - half_depth), oy + half_depth)
    location.z = 0.05
    return location
