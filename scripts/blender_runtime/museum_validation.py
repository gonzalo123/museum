"""Complete scene validation and deterministic semantic manifest."""

import hashlib
import json
import math
from itertools import pairwise

import bpy
from mathutils import Vector

from blender_runtime.geometry import FRAME_BORDER
from blender_runtime.lighting import LIGHTING
from blender_runtime.museum_lighting import (
    ROOM_FILL_BASE_ENERGY,
    ROOM_FILL_BRIGHTNESS_ENERGY,
)
from blender_runtime.museum_paintings import ROTATION_Z, wall_center
from blender_runtime.museum_set_design import expected_scenography_names

TOLERANCE = 1e-5


def validate_complete_scene(spec, build_spec_path):
    errors = []
    names = {item.name for item in bpy.context.scene.objects}
    expected = _expected_names(spec)
    for name in sorted(expected - names):
        errors.append(f"MISSING_OBJECT [{name}]: Required complete-scene object is absent.")
    for name in sorted(names - expected):
        errors.append(f"UNEXPECTED_OBJECT [{name}]: Object is not in the complete build spec.")
    _validate_counts(spec, errors)
    _validate_architecture(spec, errors)
    _validate_room_fills(spec, errors)
    rooms = {room["id"]: room for room in spec["rooms"]}
    intervals = {}
    for painting in spec["paintings"]:
        _validate_painting(painting, rooms[painting["room_id"]], build_spec_path, errors)
        key = (painting["room_id"], painting["wall"])
        center = painting["position"] * _wall_length(rooms[painting["room_id"]], painting["wall"])
        half = painting["display_width"] / 2 + FRAME_BORDER
        intervals.setdefault(key, []).append((center - half, center + half, painting["artwork_id"]))
        if (painting["lighting"] == "focal") != painting["focal_point"]:
            errors.append(
                f"FOCAL_LIGHTING [{painting['artwork_id']}]: focal point and lighting differ."
            )
    for key, values in intervals.items():
        ordered = sorted(values)
        for previous, current in pairwise(ordered):
            if current[0] + TOLERANCE < previous[1]:
                errors.append(f"FRAME_OVERLAP [{key}]: {previous[2]} and {current[2]} overlap.")
    _validate_clear_passage(spec, errors)
    return sorted(set(errors))


def semantic_scene_payload():
    """Canonical semantic scene data, excluding runtime addresses and binary bytes."""
    objects = []
    for item in sorted(bpy.context.scene.objects, key=lambda value: value.name):
        properties = {
            key: item[key]
            for key in sorted(item.keys())
            if key != "_RNA_UI" and isinstance(item[key], (str, int, float, bool))
        }
        objects.append(
            {
                "name": item.name,
                "type": item.type,
                "location": _rounded(item.location),
                "rotation": _rounded(item.rotation_euler),
                "dimensions": _rounded(item.dimensions),
                "materials": sorted(
                    material.name for material in getattr(item.data, "materials", [])
                )
                if item.type == "MESH"
                else [],
                "properties": properties,
            }
        )
    collections = sorted(
        collection.name
        for collection in bpy.data.collections
        if collection.name.startswith(("VM_ROOM_", "VM_CONNECTION_"))
    )
    return {"collections": collections, "objects": objects}


def semantic_scene_sha256():
    content = json.dumps(
        semantic_scene_payload(),
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
    ).encode()
    return hashlib.sha256(content).hexdigest()


def _expected_names(spec):
    names = {"visitor_spawn", "camera_visitor_spawn"}
    for room in spec["rooms"]:
        names.update({f"VM_ARCH_{room['id']}_floor", f"fill_{room['id']}"})
    if spec["connections"]:
        names.update(
            {
                "VM_CORRIDOR_floor",
                "VM_CORRIDOR_wall_a",
                "VM_CORRIDOR_wall_b",
                "VM_CORRIDOR_ceiling",
            }
        )
    for room in spec["rooms"]:
        connected = None
        if spec["connections"]:
            connection = spec["connections"][0]
            endpoint = (
                connection["from_endpoint"]
                if connection["from_endpoint"]["room_id"] == room["id"]
                else connection["to_endpoint"]
            )
            connected = endpoint["wall"]
        for wall in ("north", "east", "south", "west"):
            base = f"VM_ARCH_{room['id']}_wall_{wall}"
            if wall == connected:
                names.update({f"{base}_before", f"{base}_after", f"{base}_lintel"})
            else:
                names.add(base)
    for painting in spec["paintings"]:
        artwork_id = painting["artwork_id"]
        names.update(
            {
                f"artwork_{artwork_id}",
                f"frame_{artwork_id}",
                f"label_anchor_{artwork_id}",
                f"route_stop_{painting['route_order']:02d}_{artwork_id}",
                f"light_{artwork_id}",
            }
        )
    names.update(expected_scenography_names(spec))
    return names


def _validate_counts(spec, errors):
    objects = list(bpy.context.scene.objects)
    room_count = len(spec["rooms"])
    artwork_count = len(spec["paintings"])
    connection_count = len(spec["connections"])
    checks = {
        "paintings": (sum(item.name.startswith("artwork_") for item in objects), artwork_count),
        "frames": (sum(item.name.startswith("frame_") for item in objects), artwork_count),
        "labels": (sum(item.name.startswith("label_anchor_") for item in objects), artwork_count),
        "route stops": (
            sum(item.name.startswith("route_stop_") for item in objects),
            artwork_count,
        ),
        "painting lights": (sum(item.name.startswith("light_") for item in objects), artwork_count),
        "fills": (sum(item.name.startswith("fill_") for item in objects), room_count),
        "wall segments": (
            sum(item.name.startswith("VM_ARCH_") and "_wall_" in item.name for item in objects),
            4 if room_count == 1 else 12,
        ),
        "corridor segments": (
            sum(item.name.startswith("VM_CORRIDOR_") for item in objects),
            connection_count * 4,
        ),
    }
    for label, (actual, expected) in checks.items():
        if actual != expected:
            errors.append(f"OBJECT_COUNT [{label}]: Expected {expected}, found {actual}.")


def _validate_architecture(spec, errors):
    collections = {collection.name for collection in bpy.data.collections}
    expected = {f"VM_ROOM_{room['id']}" for room in spec["rooms"]}
    expected.update(f"VM_CONNECTION_{connection['id']}" for connection in spec["connections"])
    if not expected.issubset(collections):
        errors.append("COLLECTION_IDENTITY: Complete room/connection collections are absent.")
    if spec["connections"]:
        corridor = spec["connections"][0]
        length = corridor["corridor_length"]
        width = corridor["doorway_width"]
        inner = length - 0.4
        if corridor["axis"] == "x":
            floor_dimensions = (length, width, 0.1)
            side_dimensions = (inner, 0.2, 2.4)
            ceiling_dimensions = (inner, width, 0.1)
        else:
            floor_dimensions = (width, length, 0.1)
            side_dimensions = (0.2, inner, 2.4)
            ceiling_dimensions = (width, inner, 0.1)
        corridor_expected = {
            "VM_CORRIDOR_floor": floor_dimensions,
            "VM_CORRIDOR_wall_a": side_dimensions,
            "VM_CORRIDOR_wall_b": side_dimensions,
            "VM_CORRIDOR_ceiling": ceiling_dimensions,
        }
        for name, dimensions in corridor_expected.items():
            item = bpy.data.objects.get(name)
            if item is not None and not _close(item.dimensions, dimensions):
                errors.append(
                    f"CORRIDOR_DIMENSION [{name}]: Dimensions differ from adapter policy."
                )
            if item is not None and item.get("connection_id") != corridor["id"]:
                errors.append(f"CORRIDOR_PROPERTY [{name}]: connection_id is absent.")
    for item in bpy.context.scene.objects:
        if item.name.startswith(("VM_ARCH_", "VM_CORRIDOR_")) and item.get("collider") is not True:
            errors.append(f"COLLIDER_PROPERTY [{item.name}]: Architecture must be a collider.")


def _validate_room_fills(spec, errors):
    for room in spec["rooms"]:
        item = bpy.data.objects.get(f"fill_{room['id']}")
        if item is None or item.type != "LIGHT" or item.data.type != "POINT":
            errors.append(f"ROOM_FILL_TYPE [{room['id']}]: Exportable POINT fill is absent.")
            continue
        expected_energy = (
            ROOM_FILL_BASE_ENERGY
            + ROOM_FILL_BRIGHTNESS_ENERGY * room["atmosphere"]["ambient_brightness"]
        )
        if abs(item.data.energy - expected_energy) > TOLERANCE:
            errors.append(f"ROOM_FILL_ENERGY [{room['id']}]: Atmosphere mapping differs.")


def _validate_painting(painting, room, build_spec_path, errors):
    artwork_id = painting["artwork_id"]
    item = bpy.data.objects.get(f"artwork_{artwork_id}")
    frame = bpy.data.objects.get(f"frame_{artwork_id}")
    if item is None or frame is None:
        return
    expected = wall_center(painting, room, 0.04)
    if not _close(item.location, expected):
        errors.append(f"PAINTING_LOCATION [{artwork_id}]: World location differs.")
    if abs(item.rotation_euler.z - ROTATION_Z[painting["wall"]]) > TOLERANCE:
        errors.append(f"PAINTING_ROTATION [{artwork_id}]: Inward wall orientation differs.")
    local_x = [vertex.co.x for vertex in item.data.vertices]
    local_z = [vertex.co.z for vertex in item.data.vertices]
    if (
        abs(max(local_x) - min(local_x) - painting["display_width"]) > TOLERANCE
        or abs(max(local_z) - min(local_z) - painting["display_height"]) > TOLERANCE
    ):
        errors.append(f"PAINTING_DIMENSION [{artwork_id}]: Plane dimensions differ.")
    required = {
        "artwork_id": artwork_id,
        "title": painting["title"],
        "author": painting["author"],
        "room_id": painting["room_id"],
        "route_order": painting["route_order"],
        "interactive": True,
        "focal_point": painting["focal_point"],
    }
    for key, value in required.items():
        if item.get(key) != value:
            errors.append(f"PAINTING_PROPERTY [{artwork_id}]: {key} differs.")
    texture = (build_spec_path.parent / painting["texture_path"]).resolve()
    if not texture.is_file() or _sha256(texture) != painting["texture_sha256"]:
        errors.append(f"TEXTURE_HASH [{artwork_id}]: Staged texture changed.")
    image = bpy.data.images.get(f"VM_IMAGE_{artwork_id}")
    if image is None or not image.filepath:
        errors.append(f"TEXTURE_LOADED [{artwork_id}]: Blender image is absent.")
    light = bpy.data.objects.get(f"light_{artwork_id}")
    if light is None or light.type != "LIGHT" or light.data.type != "SPOT":
        errors.append(f"LIGHT_TYPE [{artwork_id}]: Painting SPOT is absent.")
    else:
        energy, size = LIGHTING[painting["lighting"]]
        if (
            abs(light.data.energy - energy) > TOLERANCE
            or abs(light.data.spot_size - size) > TOLERANCE
        ):
            errors.append(f"LIGHT_MAPPING [{artwork_id}]: Semantic mapping differs.")


def _validate_clear_passage(spec, errors):
    if not spec["connections"]:
        return
    connection = spec["connections"][0]
    colliders = [
        item
        for item in bpy.context.scene.objects
        if item.type == "MESH" and item.get("collider") is True
    ]
    ox, oy, _ = connection["corridor_origin"]
    length = connection["corridor_length"] + 2.0
    for index in range(17):
        offset = -length / 2 + index * length / 16
        point = (ox + offset, oy, 1.2) if connection["axis"] == "x" else (ox, oy + offset, 1.2)
        blocking = [item.name for item in colliders if _inside_world_bounds(point, item)]
        if blocking:
            errors.append(f"PASSAGE_BLOCKED [{point[0]:.2f}]: {sorted(blocking)}")


def _inside_world_bounds(point, item):
    corners = [item.matrix_world @ Vector(corner) for corner in item.bound_box]
    return all(
        min(corner[axis] for corner in corners) + TOLERANCE
        < point[axis]
        < max(corner[axis] for corner in corners) - TOLERANCE
        for axis in range(3)
    )


def _wall_length(room, wall):
    return (
        room["dimensions"]["width"] if wall in {"north", "south"} else room["dimensions"]["depth"]
    )


def _close(actual, expected):
    return all(
        abs(float(left) - float(right)) <= TOLERANCE
        for left, right in zip(actual, expected, strict=True)
    )


def _rounded(values):
    return [round(float(value), 6) if math.isfinite(float(value)) else None for value in values]


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
