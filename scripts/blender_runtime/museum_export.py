"""Complete museum previews, save, GLB export and report."""

import hashlib
import json
from pathlib import Path

import bpy
from mathutils import Vector

from blender_runtime.museum_validation import semantic_scene_sha256


def export_complete_artifacts(spec, build_spec_path, output):
    scene = bpy.context.scene
    _configure_render(scene, spec["render"])
    bpy.ops.file.pack_all()
    blend_path = output / "museum.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), check_existing=False)

    visitor_camera = bpy.data.objects["camera_visitor_spawn"]
    rooms = {room["id"]: room for room in spec["rooms"]}
    previews = []
    for preview in spec["previews"]:
        room = rooms[preview["room_id"]]
        ox, oy, _ = room["origin"]
        depth = room["dimensions"]["depth"]
        location = (ox, oy - depth * 0.34, 1.70)
        target = (ox, oy + depth * 0.12, 1.75)
        lens = 30.0 if preview["kind"] == "room" else 38.0
        previews.append((preview["filename"], location, target, lens))
    for index, (filename, location, target, lens) in enumerate(previews, start=1):
        camera = _preview_camera(index, location, target, lens)
        scene.camera = camera
        scene.render.filepath = str(output / filename)
        bpy.ops.render.render(write_still=True)
        bpy.data.objects.remove(camera, do_unlink=True)
    scene.camera = visitor_camera
    bpy.context.view_layer.update()
    semantic_hash = semantic_scene_sha256()
    _batch_scenography_for_export()

    glb_path = output / "museum.glb"
    result = bpy.ops.export_scene.gltf(
        filepath=str(glb_path),
        export_format="GLB",
        export_cameras=True,
        export_extras=True,
        export_lights=True,
        export_yup=True,
        export_apply=True,
    )
    if "FINISHED" not in result:
        raise RuntimeError(f"Complete GLB export did not finish: {result}")

    artifacts = []
    artifact_names = [
        "museum.blend",
        "museum.glb",
        "museum-content.json",
        "museum-plan.v1.json",
        *[preview["filename"] for preview in spec["previews"]],
    ]
    for filename in artifact_names:
        path = output / filename
        artifacts.append({"path": filename, "size": path.stat().st_size, "sha256": _sha256(path)})
    version = ".".join(str(part) for part in bpy.app.version)
    warnings = []
    if bpy.app.version[:2] not in {(4, 5), (5, 2)}:
        warnings.append(f"Blender {version} is outside explicitly tested adapter versions.")
    report = {
        "schema_version": "2.0",
        "exhibition_slug": spec["exhibition_slug"],
        "status": "success",
        "blender_version": version,
        "room_count": len(spec["rooms"]),
        "connection_count": len(spec["connections"]),
        "artwork_ids": [painting["artwork_id"] for painting in spec["paintings"]],
        "object_counts": {
            "room_collections": len(spec["rooms"]),
            "room_floors": len(spec["rooms"]),
            "wall_segments": 4 if len(spec["rooms"]) == 1 else 12,
            "corridor_segments": len(spec["connections"]) * 4,
            "paintings": len(spec["paintings"]),
            "frames": len(spec["paintings"]),
            "label_anchors": len(spec["paintings"]),
            "route_stops": len(spec["route"]),
            "painting_lights": len(spec["paintings"]),
            "room_fills": len(spec["rooms"]),
            "visitor_spawns": 1,
            "exported_cameras": 1,
        },
        "source_hashes": {
            "plan": spec["source"]["plan_sha256"],
            "catalog": spec["source"]["catalog_sha256"],
            "build_spec": _sha256(build_spec_path),
            "content": _sha256(output / "museum-content.json"),
            "staged_plan": _sha256(output / "museum-plan.v1.json"),
        },
        "semantic_scene_sha256": semantic_hash,
        "artifacts": artifacts,
        "warnings": warnings,
        "errors": [],
    }
    (output / "complete-build-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _configure_render(scene, render):
    scene.render.resolution_x = render["width"]
    scene.render.resolution_y = render["height"]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    engines = {
        item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    }
    scene.render.engine = (
        "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in engines else "BLENDER_EEVEE"
    )
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = render["samples"]
    scene.view_settings.view_transform = render["view_transform"]


def _preview_camera(index, location, target, lens):
    data = bpy.data.cameras.new(f"camera_preview_{index}_data")
    data.lens = lens
    data.clip_start = 0.05
    data.clip_end = 100
    item = bpy.data.objects.new(f"camera_preview_{index}", data)
    item.location = location
    item.rotation_euler = (Vector(target) - item.location).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.collection.objects.link(item)
    return item


def _batch_scenography_for_export():
    """Reduce web draw calls while keeping the saved Blend fully editable."""
    groups = {}
    for item in bpy.data.objects:
        if item.type != "MESH" or not item.name.startswith("VM_SET_"):
            continue
        material_names = tuple(material.name for material in item.data.materials)
        groups.setdefault(material_names, []).append(item)
    for index, items in enumerate(groups.values(), start=1):
        if len(items) < 2:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for item in items:
            item.select_set(True)
        active = items[0]
        bpy.context.view_layer.objects.active = active
        bpy.ops.object.join()
        active.name = f"VM_SET_EXPORT_BATCH_{index:02d}"
        active["design_role"] = "export_batch"


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
