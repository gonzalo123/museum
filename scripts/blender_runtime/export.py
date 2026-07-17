"""Save, render, GLB export and success-report emission inside Blender."""

import hashlib
import json
from pathlib import Path

import bpy


def export_artifacts(spec, build_spec_path, output_path):
    """Create all required artifacts after deterministic scene validation."""
    scene = bpy.context.scene
    scene.render.resolution_x = spec["render"]["width"]
    scene.render.resolution_y = spec["render"]["height"]
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.film_transparent = False
    available_engines = {
        item.identifier for item in bpy.types.RenderSettings.bl_rna.properties["engine"].enum_items
    }
    engine = "BLENDER_EEVEE_NEXT" if "BLENDER_EEVEE_NEXT" in available_engines else "BLENDER_EEVEE"
    scene.render.engine = engine
    if hasattr(scene, "eevee") and hasattr(scene.eevee, "taa_render_samples"):
        scene.eevee.taa_render_samples = spec["render"]["samples"]
    if "AgX" in {
        item.name for item in bpy.context.scene.view_settings.bl_rna.properties["look"].enum_items
    }:
        scene.view_settings.view_transform = "AgX"

    bpy.ops.file.pack_all()
    blend_path = output_path / "museum.blend"
    bpy.ops.wm.save_as_mainfile(filepath=str(blend_path), check_existing=False)

    preview_path = output_path / "preview.png"
    scene.render.filepath = str(preview_path)
    bpy.ops.render.render(write_still=True)

    glb_path = output_path / "museum.glb"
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
        raise RuntimeError(f"GLB export did not finish: {result}")

    version = ".".join(str(part) for part in bpy.app.version)
    tested = {(4, 5), (5, 2)}
    warnings = []
    if bpy.app.version[:2] not in tested:
        warnings.append(f"Blender {version} is newer than the explicitly tested adapter versions.")
    artifacts = []
    for filename in ("museum.blend", "museum.glb", "preview.png"):
        path = output_path / filename
        artifacts.append({"path": filename, "size": path.stat().st_size, "sha256": _sha256(path)})
    report = {
        "schema_version": "1.0",
        "status": "success",
        "blender_version": version,
        "source_plan_sha256": spec["source"]["plan_sha256"],
        "build_spec_sha256": _sha256(build_spec_path),
        "room_count": 1,
        "artwork_ids": [painting["artwork_id"] for painting in spec["paintings"]],
        "object_counts": {
            "rooms": 1,
            "walls": 4,
            "floors": 1,
            "paintings": 2,
            "frames": 2,
            "label_anchors": 2,
            "lights": 2,
            "cameras": 1,
        },
        "artifacts": artifacts,
        "warnings": warnings,
        "errors": [],
    }
    (output_path / "build-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
        newline="\n",
    )


def _sha256(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()
