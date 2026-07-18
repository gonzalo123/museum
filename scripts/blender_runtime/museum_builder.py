"""High-level complete museum construction."""

import bpy

from blender_runtime.museum_geometry import create_complete_architecture, reset_complete_scene
from blender_runtime.museum_lighting import (
    add_complete_spot,
    add_room_fill,
    add_visitor_spawn,
    configure_complete_world,
)
from blender_runtime.museum_materials import create_museum_palette
from blender_runtime.museum_paintings import add_complete_painting
from blender_runtime.museum_set_design import create_complete_scenography
from blender_runtime.museum_theme import create_exhibition_themes


def build_complete_scene(spec, build_spec_path):
    _validate_shape(spec)
    if bpy.app.version < (4, 5, 0):
        raise ValueError(f"Blender 4.5 or later is required; found {bpy.app.version_string}.")
    reset_complete_scene()
    themes = create_exhibition_themes(spec)
    materials = create_museum_palette(spec, themes)
    collections, connection_collection = create_complete_architecture(spec, materials)
    create_complete_scenography(
        spec,
        collections,
        connection_collection,
        materials,
        themes,
    )
    configure_complete_world()
    rooms = {room["id"]: room for room in spec["rooms"]}
    for room in spec["rooms"]:
        add_room_fill(room, collections[room["id"]])
    for painting in spec["paintings"]:
        room = rooms[painting["room_id"]]
        collection = collections[painting["room_id"]]
        add_complete_painting(
            painting,
            room,
            build_spec_path.parent,
            collection,
            materials["frame"],
        )
        add_complete_spot(painting, room, collection)
    add_visitor_spawn(spec, collections[spec["entrance_room_id"]])
    bpy.context.view_layer.update()


def _validate_shape(spec):
    if spec.get("schema_version") != "2.0" or spec.get("build_kind") != "complete_museum":
        raise ValueError("Unsupported complete museum build spec.")
    room_count = len(spec.get("rooms", []))
    painting_count = len(spec.get("paintings", []))
    if room_count not in {1, 2} or not 1 <= painting_count <= 24:
        raise ValueError("Complete museum requires one or two rooms and 1 through 24 paintings.")
    if len(spec.get("connections", [])) != room_count - 1:
        raise ValueError("Complete museum connection count does not match its rooms.")
