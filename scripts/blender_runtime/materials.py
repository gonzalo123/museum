"""Small deterministic material palette for the Blender slice."""

from pathlib import Path

import bpy


def create_palette():
    """Create wall, floor and frame materials with fixed adapter-owned values."""
    return {
        "wall": _solid_material("VM_MAT_wall", (0.88, 0.86, 0.81, 1.0), 0.82),
        "floor": _solid_material("VM_MAT_floor", (0.25, 0.27, 0.28, 1.0), 0.72),
        "frame": _solid_material("VM_MAT_frame", (0.055, 0.045, 0.035, 1.0), 0.48),
    }


def create_painting_material(artwork_id, texture_path):
    """Load one staged sRGB image into a Principled material."""
    material = bpy.data.materials.new(f"VM_MAT_artwork_{artwork_id}")
    material.use_nodes = True
    nodes = material.node_tree.nodes
    links = material.node_tree.links
    principled = nodes.get("Principled BSDF")
    image_node = nodes.new("ShaderNodeTexImage")
    image_node.name = f"VM_TEX_{artwork_id}"
    image = bpy.data.images.load(str(Path(texture_path).resolve()), check_existing=False)
    image.name = f"VM_IMAGE_{artwork_id}"
    image.colorspace_settings.name = "sRGB"
    image_node.image = image
    links.new(image_node.outputs["Color"], principled.inputs["Base Color"])
    principled.inputs["Roughness"].default_value = 0.58
    principled.inputs["Metallic"].default_value = 0.0
    return material, image


def _solid_material(name, color, roughness):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    principled.inputs["Roughness"].default_value = roughness
    principled.inputs["Metallic"].default_value = 0.0
    return material
