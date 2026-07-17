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
    previews = [
        ("preview.png", (-1.0, -3.2, 1.70), (-1.4, 3.96, 1.90), 20.0),
        ("preview-room2.png", (11.3, -3.0, 1.70), (11.3, 3.96, 1.90), 27.0),
        ("preview-final.png", (15.0, -2.0, 1.65), (19.46, 0.0, 1.55), 42.0),
    ]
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
    artifact_names = (
        "museum.blend",
        "museum.glb",
        "museum-content.json",
        "museum-plan.v1.json",
        "preview.png",
        "preview-room2.png",
        "preview-final.png",
    )
    for filename in artifact_names:
        path = output / filename
        artifacts.append({"path": filename, "size": path.stat().st_size, "sha256": _sha256(path)})
    version = ".".join(str(part) for part in bpy.app.version)
    warnings = []
    if bpy.app.version[:2] not in {(4, 5), (5, 2)}:
        warnings.append(f"Blender {version} is outside explicitly tested adapter versions.")
    report = {
        "schema_version": "1.0",
        "status": "success",
        "blender_version": version,
        "room_count": 2,
        "connection_count": 1,
        "artwork_ids": [painting["artwork_id"] for painting in spec["paintings"]],
        "object_counts": {
            "room_collections": 2,
            "room_floors": 2,
            "wall_segments": 12,
            "corridor_segments": 4,
            "paintings": 8,
            "frames": 8,
            "label_anchors": 8,
            "route_stops": 8,
            "painting_lights": 8,
            "room_fills": 2,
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
