"""
PlexusPro - Professional Plexus Generator
==========================================
Version 1.0.0 Production

A comprehensive plexus generator ecosystem with:
- Real-time web synchronization
- Interactive point editing
- Shape morphing
- Effector system
- Preset management

(c) 2025 4E Virtual Design
"""

bl_info = {
    "name": "Plexus Pro",
    "author": "4E Virtual Design",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Plexus Pro",
    "description": "Professional plexus generator with web sync and interactive editing",
    "doc_url": "https://4evirtualdesign.com/plexus-pro",
    "tracker_url": "https://4evirtualdesign.com/support",
    "category": "Animation",
}

import bpy
from bpy.props import (
    PointerProperty, FloatProperty, IntProperty, BoolProperty,
    EnumProperty, FloatVectorProperty, CollectionProperty, StringProperty
)
from bpy.types import PropertyGroup
import time

# ============================================================================
# UPDATE HANDLERS
# ============================================================================

_last_geo_update = 0
_last_mat_update = 0
_geo_pending = False
_mat_pending = False
_GEO_INTERVAL = 0.05
_MAT_INTERVAL = 0.016


def on_geometry_update(self, context):
    """Throttled geometry update"""
    global _last_geo_update, _geo_pending

    now = time.time()
    if now - _last_geo_update >= _GEO_INTERVAL:
        _last_geo_update = now
        _geo_pending = False
        if "Plexus" in bpy.data.collections:
            bpy.ops.plexus.generate()
    elif not _geo_pending:
        _geo_pending = True
        bpy.app.timers.register(lambda: _deferred_geo(), first_interval=_GEO_INTERVAL)


def _deferred_geo():
    global _geo_pending, _last_geo_update
    if _geo_pending:
        _geo_pending = False
        _last_geo_update = time.time()
        try:
            if "Plexus" in bpy.data.collections:
                bpy.ops.plexus.generate()
        except:
            pass
    return None


def on_material_update(self, context):
    """Throttled material update"""
    global _last_mat_update, _mat_pending

    now = time.time()
    if now - _last_mat_update >= _MAT_INTERVAL:
        _last_mat_update = now
        _mat_pending = False
        _update_materials(context)
    elif not _mat_pending:
        _mat_pending = True
        bpy.app.timers.register(lambda: _deferred_mat(), first_interval=_MAT_INTERVAL)


def _deferred_mat():
    global _mat_pending, _last_mat_update
    if _mat_pending:
        _mat_pending = False
        _last_mat_update = time.time()
        try:
            _update_materials(bpy.context)
        except:
            pass
    return None


def _update_materials(context):
    """Update material properties"""
    props = context.scene.plexus_props

    # Point material
    if "Plexus_Point_Mat" in bpy.data.materials:
        mat = bpy.data.materials["Plexus_Point_Mat"]
        _set_emission_color(mat, props.point_color, props.point_emission)

    # Line material
    if "Plexus_Line_Mat" in bpy.data.materials:
        mat = bpy.data.materials["Plexus_Line_Mat"]
        _set_emission_color(mat, props.line_color, props.line_emission)


def _set_emission_color(mat, color, emission):
    """Update emission material color"""
    if not mat.use_nodes:
        return
    for node in mat.node_tree.nodes:
        if node.type == 'EMISSION':
            node.inputs['Color'].default_value = (*color[:3], 1.0)
            node.inputs['Strength'].default_value = emission


# ============================================================================
# PROPERTY GROUPS
# ============================================================================

class PlexusEffectorItem(PropertyGroup):
    """Single effector item"""
    name: StringProperty(name="Name", default="Effector")
    enabled: BoolProperty(name="Enabled", default=True, update=on_geometry_update)
    object: PointerProperty(name="Object", type=bpy.types.Object, update=on_geometry_update)
    effect_type: EnumProperty(
        name="Type",
        items=[
            ('BLOCK', "Block", "Block connections"),
            ('ATTRACT', "Attract", "Pull points toward center"),
            ('REPEL', "Repel", "Push points away"),
            ('SCALE', "Scale", "Scale by distance"),
        ],
        default='BLOCK',
        update=on_geometry_update
    )
    falloff_type: EnumProperty(
        name="Falloff",
        items=[
            ('SMOOTH', "Smooth", "Smooth falloff"),
            ('LINEAR', "Linear", "Linear falloff"),
            ('SHARP', "Sharp", "Sharp cutoff"),
            ('CONSTANT', "Constant", "Full strength"),
        ],
        default='SMOOTH',
        update=on_geometry_update
    )
    radius: FloatProperty(name="Radius", default=1.5, min=0.01, max=100.0, update=on_geometry_update)
    strength: FloatProperty(name="Strength", default=1.0, min=0.0, max=5.0, update=on_geometry_update)


class PlexusPresetItem(PropertyGroup):
    """Saved preset"""
    name: StringProperty(name="Name", default="Preset")
    data: StringProperty(name="Data", default="{}")


class PlexusProperties(PropertyGroup):
    """Main Plexus Pro properties"""

    # === SOURCE ===
    shape: EnumProperty(
        name="Shape",
        items=[
            ('CUBE', "Cube", "Cubic volume"),
            ('SPHERE', "Sphere", "Spherical volume"),
            ('GRID', "Grid", "3D Grid"),
            ('TORUS', "Torus", "Torus shape"),
            ('CYLINDER', "Cylinder", "Cylindrical volume"),
            ('HELIX', "Helix", "Helix spiral"),
            ('SPIRAL', "Spiral", "Expanding spiral"),
            ('WAVE', "Wave", "Wave pattern"),
            ('MESH', "Mesh", "From mesh object"),
            ('COLLECTION', "Collection", "From collection"),
        ],
        default='SPHERE',
        update=on_geometry_update
    )

    distribution: EnumProperty(
        name="Distribution",
        items=[
            ('RANDOM', "Random", "Seeded random distribution"),
            ('UNIFORM', "Uniform", "Even distribution"),
            ('SURFACE', "Surface", "Surface only"),
        ],
        default='RANDOM',
        update=on_geometry_update
    )

    point_count: IntProperty(
        name="Points", default=50, min=3, max=5000,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    size: FloatProperty(
        name="Size", default=5.0, min=0.1, max=100.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    seed: IntProperty(
        name="Seed", default=0, min=0, max=10000,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    source_object: PointerProperty(name="Source Object", type=bpy.types.Object, update=on_geometry_update)
    source_collection: PointerProperty(name="Source Collection", type=bpy.types.Collection, update=on_geometry_update)

    # === CONNECTIONS ===
    connection_mode: EnumProperty(
        name="Mode",
        items=[
            ('DISTANCE', "Distance", "Connect within distance"),
            ('NEAREST', "Nearest N", "Connect to nearest"),
            ('DELAUNAY', "Delaunay", "Delaunay-style"),
        ],
        default='DISTANCE',
        update=on_geometry_update
    )

    max_distance: FloatProperty(
        name="Max Distance", default=2.0, min=0.01, max=50.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    min_distance: FloatProperty(
        name="Min Distance", default=0.0, min=0.0, max=20.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    nearest_count: IntProperty(name="Nearest", default=3, min=1, max=20, update=on_geometry_update)

    max_per_point: IntProperty(
        name="Max Per Point", default=0, min=0, max=30,
        description="Max connections per point (0=unlimited)",
        update=on_geometry_update
    )

    probability: FloatProperty(
        name="Probability", default=1.0, min=0.0, max=1.0,
        subtype='FACTOR', update=on_geometry_update, options={'ANIMATABLE'}
    )

    # === POINTS ===
    enable_points: BoolProperty(name="Enable", default=True, update=on_geometry_update)

    point_type: EnumProperty(
        name="Shape",
        items=[
            ('ICOSPHERE', "Icosphere", ""),
            ('CUBE', "Cube", ""),
            ('TETRA', "Tetrahedron", ""),
            ('OCTA', "Octahedron", ""),
        ],
        default='ICOSPHERE',
        update=on_geometry_update
    )

    point_size: FloatProperty(
        name="Size", default=0.08, min=0.001, max=2.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    point_color: FloatVectorProperty(
        name="Color", subtype='COLOR', size=3,
        default=(0.0, 0.94, 1.0), min=0.0, max=1.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    point_emission: FloatProperty(
        name="Emission", default=0.8, min=0.0, max=50.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    # === LINES ===
    enable_lines: BoolProperty(name="Enable", default=True, update=on_geometry_update)

    line_type: EnumProperty(
        name="Type",
        items=[
            ('TUBE', "Tube", "Cylindrical"),
            ('RIBBON', "Ribbon", "Flat"),
            ('BEAM', "Beam", "Square"),
        ],
        default='TUBE',
        update=on_geometry_update
    )

    line_thickness: FloatProperty(
        name="Thickness", default=0.01, min=0.001, max=0.5,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    line_color: FloatVectorProperty(
        name="Color", subtype='COLOR', size=3,
        default=(0.0, 0.94, 1.0), min=0.0, max=1.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    line_emission: FloatProperty(
        name="Emission", default=0.3, min=0.0, max=20.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    line_opacity: FloatProperty(
        name="Opacity", default=0.5, min=0.0, max=1.0,
        subtype='FACTOR', update=on_material_update, options={'ANIMATABLE'}
    )

    # === TRIANGLES ===
    enable_triangles: BoolProperty(name="Enable", default=False, update=on_geometry_update)

    triangle_max_edge: FloatProperty(
        name="Max Edge", default=2.5, min=0.1, max=50.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    triangle_max_area: FloatProperty(
        name="Max Area", default=3.0, min=0.01, max=100.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    triangle_color: FloatVectorProperty(
        name="Color", subtype='COLOR', size=3,
        default=(0.2, 0.4, 1.0), min=0.0, max=1.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    triangle_emission: FloatProperty(
        name="Emission", default=0.5, min=0.0, max=50.0,
        update=on_material_update, options={'ANIMATABLE'}
    )

    triangle_opacity: FloatProperty(
        name="Opacity", default=0.15, min=0.0, max=1.0,
        subtype='FACTOR', update=on_material_update, options={'ANIMATABLE'}
    )

    # === TRANSFORM ===
    global_scale: FloatProperty(
        name="Scale", default=1.0, min=0.01, max=20.0,
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    global_rotation: FloatProperty(
        name="Rotation", default=0.0, subtype='ANGLE',
        update=on_geometry_update, options={'ANIMATABLE'}
    )

    # === MORPH ===
    enable_morph: BoolProperty(name="Enable", default=False)

    morph_from: EnumProperty(
        name="From",
        items=[
            ('current', "Current", ""),
            ('custom', "Custom", ""),
            ('cube', "Cube", ""),
            ('sphere', "Sphere", ""),
            ('grid', "Grid", ""),
            ('torus', "Torus", ""),
        ],
        default='current'
    )

    morph_to: EnumProperty(
        name="To",
        items=[
            ('custom', "Custom", ""),
            ('cube', "Cube", ""),
            ('sphere', "Sphere", ""),
            ('grid', "Grid", ""),
            ('torus', "Torus", ""),
            ('spiral', "Spiral", ""),
        ],
        default='sphere'
    )

    morph_progress: FloatProperty(
        name="Progress", default=0.0, min=0.0, max=1.0,
        subtype='FACTOR', options={'ANIMATABLE'}
    )

    morph_easing: EnumProperty(
        name="Easing",
        items=[
            ('LINEAR', "Linear", ""),
            ('EASE_IN', "Ease In", ""),
            ('EASE_OUT', "Ease Out", ""),
            ('EASE_IN_OUT', "Ease In/Out", ""),
            ('ELASTIC', "Elastic", ""),
            ('BOUNCE', "Bounce", ""),
        ],
        default='EASE_IN_OUT'
    )

    morph_auto: BoolProperty(name="Auto", default=False)
    morph_pingpong: BoolProperty(name="Ping Pong", default=True)
    morph_duration: IntProperty(name="Duration", default=60, min=10, max=1000)

    # === EDIT MODE ===
    edit_mode: BoolProperty(name="Edit Mode", default=False)
    selected_point: IntProperty(name="Selected", default=-1, min=-1)

    # === WEB SYNC ===
    ws_port: IntProperty(name="Port", default=8765, min=1024, max=65535)
    ws_auto_sync: BoolProperty(name="Auto Sync", default=True)

    # === EFFECTORS ===
    effectors: CollectionProperty(type=PlexusEffectorItem)
    active_effector_index: IntProperty(name="Active Effector", default=0)

    # === PRESETS ===
    presets: CollectionProperty(type=PlexusPresetItem)
    active_preset_index: IntProperty(name="Active Preset", default=0)
    preset_name: StringProperty(name="Preset Name", default="My Preset")

    # === STATS ===
    show_stats: BoolProperty(name="Show Stats", default=True)
    stat_points: IntProperty(name="Points", default=0)
    stat_connections: IntProperty(name="Connections", default=0)
    stat_triangles: IntProperty(name="Triangles", default=0)


# ============================================================================
# REGISTRATION
# ============================================================================

from .ui import panels, operators

classes = [
    PlexusEffectorItem,
    PlexusPresetItem,
    PlexusProperties,
    *operators,
    *panels,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)

    bpy.types.Scene.plexus_props = PointerProperty(type=PlexusProperties)

    print(f"Plexus Pro v{'.'.join(map(str, bl_info['version']))} registered")


def unregister():
    # Stop server if running
    from .sync import get_server
    get_server().stop()

    del bpy.types.Scene.plexus_props

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    print("Plexus Pro unregistered")


if __name__ == "__main__":
    register()
