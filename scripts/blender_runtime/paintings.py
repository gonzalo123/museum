"""Texture planes, shallow frames and label anchors."""

import bpy

from blender_runtime.geometry import (
    FRAME_BORDER,
    FRAME_DEPTH,
    PAINTING_OFFSET,
    create_box,
    move_to_collection,
    north_wall_x,
)
from blender_runtime.materials import create_painting_material


def add_painting(painting, room_spec, build_root, collection, frame_material):
    """Create one north-wall image plane, joined four-bar frame and label anchor."""
    if painting["wall"] != "north":
        raise ValueError("The vertical slice runtime supports only north-wall paintings.")
    width = painting["display_width"]
    height = painting["display_height"]
    room_width = room_spec["dimensions"]["width"]
    room_depth = room_spec["dimensions"]["depth"]
    center_x = north_wall_x(painting["position"], room_width)
    center_y = room_depth / 2 - PAINTING_OFFSET
    center_z = painting["center_height"]

    mesh = bpy.data.meshes.new(f"mesh_artwork_{painting['artwork_id']}")
    mesh.from_pydata(
        [
            (-width / 2, 0.0, -height / 2),
            (width / 2, 0.0, -height / 2),
            (width / 2, 0.0, height / 2),
            (-width / 2, 0.0, height / 2),
        ],
        [],
        [(0, 1, 2, 3)],
    )
    mesh.update()
    uv_layer = mesh.uv_layers.new(name="UVMap")
    uv_values = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))
    for loop, uv in zip(mesh.polygons[0].loop_indices, uv_values, strict=True):
        uv_layer.data[loop].uv = uv
    item = bpy.data.objects.new(f"artwork_{painting['artwork_id']}", mesh)
    collection.objects.link(item)
    item.location = (center_x, center_y, center_z)
    texture_path = build_root / painting["texture_path"]
    material, image = create_painting_material(painting["artwork_id"], texture_path)
    mesh.materials.append(material)
    item["artwork_id"] = painting["artwork_id"]
    item["title"] = painting["title"]
    item["author"] = painting["author"]
    item["room_id"] = room_spec["id"]
    item["interactive"] = True
    item["texture_sha256"] = painting["texture_sha256"]
    item["source_width"] = painting["source_width"]
    item["source_height"] = painting["source_height"]

    frame = _add_frame(
        painting["artwork_id"],
        center_x,
        room_depth / 2 - FRAME_DEPTH / 2,
        center_z,
        width,
        height,
        collection,
        frame_material,
    )
    anchor = None
    if painting["show_label"]:
        anchor = bpy.data.objects.new(f"label_anchor_{painting['artwork_id']}", None)
        anchor.empty_display_type = "PLAIN_AXES"
        anchor.empty_display_size = 0.05
        anchor.location = (
            center_x + width / 2 + FRAME_BORDER + 0.08,
            center_y,
            center_z - height / 2,
        )
        collection.objects.link(anchor)
        anchor["artwork_id"] = painting["artwork_id"]
    return item, frame, anchor, image


def _add_frame(artwork_id, x, y, z, width, height, collection, material):
    outer_height = height + 2 * FRAME_BORDER
    bars = [
        create_box(
            f"frame_part_left_{artwork_id}",
            (x - width / 2 - FRAME_BORDER / 2, y, z),
            (FRAME_BORDER, FRAME_DEPTH, outer_height),
            collection,
            material,
        ),
        create_box(
            f"frame_part_right_{artwork_id}",
            (x + width / 2 + FRAME_BORDER / 2, y, z),
            (FRAME_BORDER, FRAME_DEPTH, outer_height),
            collection,
            material,
        ),
        create_box(
            f"frame_part_top_{artwork_id}",
            (x, y, z + height / 2 + FRAME_BORDER / 2),
            (width, FRAME_DEPTH, FRAME_BORDER),
            collection,
            material,
        ),
        create_box(
            f"frame_part_bottom_{artwork_id}",
            (x, y, z - height / 2 - FRAME_BORDER / 2),
            (width, FRAME_DEPTH, FRAME_BORDER),
            collection,
            material,
        ),
    ]
    bpy.ops.object.select_all(action="DESELECT")
    for bar in bars:
        bar.select_set(True)
    bpy.context.view_layer.objects.active = bars[0]
    bpy.ops.object.join()
    frame = bpy.context.object
    frame.name = f"frame_{artwork_id}"
    move_to_collection(frame, collection)
    frame["artwork_id"] = artwork_id
    return frame
