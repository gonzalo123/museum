"""Room-specific palette for the complete museum."""

import bpy


def create_museum_palette(spec, themes):
    palette = {
        "floor": _material("VM_MAT_floor", (0.08, 0.09, 0.095, 1), 0.24, metallic=0.14),
        "frame": _material("VM_MAT_frame", (0.035, 0.026, 0.018, 1), 0.34),
        "corridor": _material("VM_MAT_corridor", (0.12, 0.10, 0.09, 1), 0.44),
        "bronze": _material("VM_MAT_bronze", (0.32, 0.16, 0.055, 1), 0.28, metallic=0.88),
        "trim": _material("VM_MAT_trim", (0.028, 0.032, 0.034, 1), 0.30, metallic=0.35),
    }
    for room in spec["rooms"]:
        room_id = room["id"]
        theme = themes[room_id]
        palette[room_id] = _material(f"VM_MAT_wall_{room_id}", theme["wall_color"], 0.66)
        palette[f"panel:{room_id}"] = _material(
            f"VM_MAT_panel_{room_id}", theme["panel_color"], 0.44
        )
        palette[f"metal:{room_id}"] = _material(
            f"VM_MAT_metal_{room_id}", theme["metal_color"], 0.28, metallic=0.88
        )
        palette[f"glow:{room_id}"] = _emissive_material(
            f"VM_MAT_glow_{room_id}", theme["glow_color"], theme["glow_strength"]
        )
    return palette


def _material(name, color, roughness, *, metallic=0.0):
    material = bpy.data.materials.new(name)
    material.use_nodes = True
    principled = material.node_tree.nodes.get("Principled BSDF")
    principled.inputs["Base Color"].default_value = color
    principled.inputs["Roughness"].default_value = roughness
    principled.inputs["Metallic"].default_value = metallic
    return material


def _emissive_material(name, color, strength):
    material = _material(name, color, 0.3, metallic=0.2)
    principled = material.node_tree.nodes.get("Principled BSDF")
    emission = principled.inputs.get("Emission Color") or principled.inputs.get("Emission")
    if emission is not None:
        emission.default_value = color
    emission_strength = principled.inputs.get("Emission Strength")
    if emission_strength is not None:
        emission_strength.default_value = strength
    return material
