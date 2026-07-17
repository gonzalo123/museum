"""High-level deterministic scene construction invoked by the entrypoint."""

import bpy

from blender_runtime.geometry import create_room, reset_scene
from blender_runtime.lighting import add_preview_camera, add_spotlight, configure_world
from blender_runtime.materials import create_palette
from blender_runtime.paintings import add_painting


def build_scene(spec, build_spec_path):
    """Reset Blender and construct the complete one-room slice."""
    _validate_minimum_shape(spec)
    if bpy.app.version < (4, 5, 0):
        raise ValueError(f"Blender 4.5 or later is required; found {bpy.app.version_string}.")
    reset_scene()
    scene = bpy.context.scene
    scene.unit_settings.system = "METRIC"
    scene.unit_settings.scale_length = 1.0
    palette = create_palette()
    collection = create_room(spec, palette["wall"], palette["floor"])
    configure_world(spec["room"])
    for painting in spec["paintings"]:
        add_painting(
            painting,
            spec["room"],
            build_spec_path.parent,
            collection,
            palette["frame"],
        )
        add_spotlight(painting, spec["room"], collection)
    add_preview_camera(spec, collection)
    bpy.context.view_layer.update()


def _validate_minimum_shape(spec):
    if spec.get("schema_version") != "1.0":
        raise ValueError("Unsupported Blender build-spec schema version.")
    if spec.get("room", {}).get("id") != "bodies-of-nature":
        raise ValueError("Build spec does not contain the fixed slice room.")
    ids = [painting.get("artwork_id") for painting in spec.get("paintings", [])]
    expected = [
        "242071c1640a803bba34c7829e4cb2d7",
        "53be594f9baa45aeaed520524097bcd4",
    ]
    if ids != expected:
        raise ValueError("Build spec does not contain the fixed ordered artwork IDs.")
