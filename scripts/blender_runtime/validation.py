"""Deterministic scene checks performed before any artifact export."""

import hashlib
import math

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

from blender_runtime.geometry import FRAME_BORDER, PAINTING_OFFSET, north_wall_x
from blender_runtime.lighting import LIGHTING

TOLERANCE = 1e-6


def validate_scene(spec, build_spec_path):
    """Return every safely discoverable scene error in stable order."""
    errors = []
    expected_names = {
        "VM_ARCH_floor",
        "VM_ARCH_wall_north",
        "VM_ARCH_wall_east",
        "VM_ARCH_wall_south",
        "VM_ARCH_wall_west",
        "camera_preview",
    }
    for painting in spec["paintings"]:
        artwork_id = painting["artwork_id"]
        expected_names.update(
            {
                f"artwork_{artwork_id}",
                f"frame_{artwork_id}",
                f"label_anchor_{artwork_id}",
                f"light_{artwork_id}",
            }
        )
    actual_names = {item.name for item in bpy.context.scene.objects}
    for name in sorted(expected_names - actual_names):
        errors.append(f"MISSING_OBJECT [{name}]: Expected scene object is absent.")
    for name in sorted(actual_names - expected_names):
        errors.append(f"UNEXPECTED_OBJECT [{name}]: Scene contains an unplanned object.")

    room_collection = bpy.data.collections.get("VM_ROOM_bodies-of-nature")
    if room_collection is None:
        errors.append("MISSING_COLLECTION: VM_ROOM_bodies-of-nature is absent.")
    dimensions = spec["room"]["dimensions"]
    _validate_architecture(dimensions, errors)
    intervals = []
    for painting in spec["paintings"]:
        _validate_painting(painting, spec, build_spec_path, errors)
        x = north_wall_x(painting["position"], dimensions["width"])
        half = painting["display_width"] / 2 + FRAME_BORDER
        intervals.append((x - half, x + half, painting["artwork_id"]))
    intervals.sort()
    if intervals[1][0] - intervals[0][1] + TOLERANCE < 0.35:
        errors.append("FRAME_OVERLAP: Outer frame gap is below 0.35 metres.")
    _validate_camera(spec, errors)
    return sorted(set(errors))


def _validate_architecture(dimensions, errors):
    expected = {
        "VM_ARCH_floor": (dimensions["width"], dimensions["depth"], 0.10),
        "VM_ARCH_wall_north": (dimensions["width"], 0.20, dimensions["height"]),
        "VM_ARCH_wall_south": (dimensions["width"], 0.20, dimensions["height"]),
        "VM_ARCH_wall_east": (0.20, dimensions["depth"], dimensions["height"]),
        "VM_ARCH_wall_west": (0.20, dimensions["depth"], dimensions["height"]),
    }
    for name, target in expected.items():
        item = bpy.data.objects.get(name)
        if item is None:
            continue
        if not _vector_close(item.dimensions, target):
            errors.append(f"ARCHITECTURE_DIMENSION [{name}]: Dimensions differ from build spec.")
        if not _finite_transform(item):
            errors.append(f"NON_FINITE_TRANSFORM [{name}]: Transform contains a non-finite value.")


def _validate_painting(painting, spec, build_spec_path, errors):
    artwork_id = painting["artwork_id"]
    item = bpy.data.objects.get(f"artwork_{artwork_id}")
    frame = bpy.data.objects.get(f"frame_{artwork_id}")
    light = bpy.data.objects.get(f"light_{artwork_id}")
    if item is None or frame is None:
        return
    dimensions = spec["room"]["dimensions"]
    expected_x = north_wall_x(painting["position"], dimensions["width"])
    expected_location = (
        expected_x,
        dimensions["depth"] / 2 - PAINTING_OFFSET,
        painting["center_height"],
    )
    if not _vector_close(item.location, expected_location):
        errors.append(f"PAINTING_LOCATION [{artwork_id}]: Location differs from build spec.")
    if (
        abs(item.dimensions.x - painting["display_width"]) > TOLERANCE
        or abs(item.dimensions.z - painting["display_height"]) > TOLERANCE
    ):
        errors.append(f"PAINTING_DIMENSION [{artwork_id}]: Display size differs from build spec.")
    required = {
        "artwork_id": artwork_id,
        "title": painting["title"],
        "author": painting["author"],
        "room_id": spec["room"]["id"],
        "interactive": True,
    }
    for key, value in required.items():
        if item.get(key) != value:
            errors.append(f"CUSTOM_PROPERTY [{artwork_id}]: {key} differs from build spec.")
    if not _finite_transform(item) or not _finite_transform(frame):
        errors.append(f"NON_FINITE_TRANSFORM [{artwork_id}]: Painting or frame is non-finite.")
    left = expected_x - painting["display_width"] / 2 - FRAME_BORDER
    right = expected_x + painting["display_width"] / 2 + FRAME_BORDER
    wall_left = -dimensions["width"] / 2
    wall_right = dimensions["width"] / 2
    if left - wall_left + TOLERANCE < 0.50 or wall_right - right + TOLERANCE < 0.50:
        errors.append(f"FRAME_CORNER_CLEARANCE [{artwork_id}]: Frame is too close to a corner.")
    bottom = painting["center_height"] - painting["display_height"] / 2 - FRAME_BORDER
    top = painting["center_height"] + painting["display_height"] / 2 + FRAME_BORDER
    if bottom + TOLERANCE < 0.25 or dimensions["height"] - top + TOLERANCE < 0.50:
        errors.append(f"FRAME_HEIGHT_CLEARANCE [{artwork_id}]: Frame violates vertical clearance.")
    texture = (build_spec_path.parent / painting["texture_path"]).resolve()
    if not texture.is_file() or _sha256(texture) != painting["texture_sha256"]:
        errors.append(f"TEXTURE_HASH [{artwork_id}]: Staged texture is absent or changed.")
    image = bpy.data.images.get(f"VM_IMAGE_{artwork_id}")
    if image is None or not image.filepath:
        errors.append(f"TEXTURE_NOT_LOADED [{artwork_id}]: Blender image is absent.")
    if light is None or light.type != "LIGHT" or light.data.type != "SPOT":
        errors.append(f"LIGHT_INVALID [{artwork_id}]: Required SPOT light is absent.")
    else:
        energy, spot_size = LIGHTING[painting["lighting"]]
        if (
            abs(light.data.energy - energy) > TOLERANCE
            or abs(light.data.spot_size - spot_size) > TOLERANCE
        ):
            errors.append(f"LIGHT_MAPPING [{artwork_id}]: SPOT mapping differs from intent.")


def _validate_camera(spec, errors):
    camera = bpy.data.objects.get("camera_preview")
    if camera is None or bpy.context.scene.camera != camera:
        errors.append("CAMERA_MISSING: camera_preview is not the active camera.")
        return
    dimensions = spec["room"]["dimensions"]
    if not (
        -dimensions["width"] / 2 < camera.location.x < dimensions["width"] / 2
        and -dimensions["depth"] / 2 < camera.location.y < dimensions["depth"] / 2
        and 0 < camera.location.z < dimensions["height"]
    ):
        errors.append("CAMERA_BOUNDS: Preview camera lies outside the room.")
    for painting in spec["paintings"]:
        x = north_wall_x(painting["position"], dimensions["width"])
        y = dimensions["depth"] / 2 - PAINTING_OFFSET
        half_width = painting["display_width"] / 2 + FRAME_BORDER
        half_height = painting["display_height"] / 2 + FRAME_BORDER
        for corner in (
            (x - half_width, y, painting["center_height"] - half_height),
            (x + half_width, y, painting["center_height"] - half_height),
            (x + half_width, y, painting["center_height"] + half_height),
            (x - half_width, y, painting["center_height"] + half_height),
        ):
            projected = world_to_camera_view(bpy.context.scene, camera, Vector(corner))
            if not (0 <= projected.x <= 1 and 0 <= projected.y <= 1 and projected.z > 0):
                errors.append(
                    f"CAMERA_FRAMING [{painting['artwork_id']}]: "
                    "Complete frame is outside preview bounds."
                )
                break


def _vector_close(actual, expected):
    return all(
        abs(float(left) - float(right)) <= TOLERANCE
        for left, right in zip(actual, expected, strict=True)
    )


def _finite_transform(item):
    values = [*item.location, *item.rotation_euler, *item.scale, *item.dimensions]
    return all(math.isfinite(float(value)) for value in values)


def _sha256(path):
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
