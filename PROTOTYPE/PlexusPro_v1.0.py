bl_info = {
    "name": "Plexus Pro",
    "author": "4E Virtual Design",
    "version": (3, 4, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Plexus Pro",
    "description": "Professional particle network generator with native keyframe animation",
    "doc_url": "https://4evirtualdesign.com/plexus-pro",
    "tracker_url": "https://4evirtualdesign.com/support",
    "category": "Animation",
}

import bpy
import bmesh
from mathutils import Vector, Matrix
from math import pi, sin, cos, acos, sqrt
import random
import time
import json
from bpy.props import (
    PointerProperty, FloatProperty, IntProperty, BoolProperty,
    EnumProperty, FloatVectorProperty, CollectionProperty, StringProperty
)
from bpy.types import PropertyGroup, Panel, Operator, UIList


# ============================================================================
# CONSTANTS
# ============================================================================

ADDON_NAME = "Plexus Pro"
VERSION = "3.4.0"

_last_geo_update = 0
_last_mat_update = 0
_geo_pending = False
_mat_pending = False
_GEO_INTERVAL = 0.05
_MAT_INTERVAL = 0.016
_is_playing = False


# ============================================================================
# UPDATE SYSTEM
# ============================================================================

def on_geometry_update(self, context):
    """Throttled geometry update"""
    global _last_geo_update, _geo_pending, _is_playing
    if _is_playing:
        return
    
    # Check locks
    props = context.scene.plexus_props
    
    now = time.time()
    if now - _last_geo_update >= _GEO_INTERVAL:
        _last_geo_update = now
        _geo_pending = False
        _execute_geometry_update(context)
    elif not _geo_pending:
        _geo_pending = True
        bpy.app.timers.register(lambda: _deferred_geo_update(), first_interval=_GEO_INTERVAL)


def _deferred_geo_update():
    global _geo_pending, _last_geo_update
    if _geo_pending:
        _geo_pending = False
        _last_geo_update = time.time()
        try:
            _execute_geometry_update(bpy.context)
        except:
            pass
    return None


def _execute_geometry_update(context):
    props = context.scene.plexus_props
    if not props.effect_object:
        return
    if props.effect_object.name not in bpy.data.objects:
        props.effect_object = None
        return
    rebuild_plexus(props.effect_object, props)
    _refresh_viewport(context)


def on_material_update(self, context):
    """Fast material update"""
    global _last_mat_update, _mat_pending, _is_playing
    if _is_playing:
        return
    
    now = time.time()
    if now - _last_mat_update >= _MAT_INTERVAL:
        _last_mat_update = now
        _mat_pending = False
        _execute_material_update(context)
    elif not _mat_pending:
        _mat_pending = True
        bpy.app.timers.register(lambda: _deferred_mat_update(), first_interval=_MAT_INTERVAL)


def _deferred_mat_update():
    global _mat_pending, _last_mat_update
    if _mat_pending:
        _mat_pending = False
        _last_mat_update = time.time()
        try:
            _execute_material_update(bpy.context)
        except:
            pass
    return None


def _execute_material_update(context):
    props = context.scene.plexus_props
    if not props.effect_object:
        return
    if props.effect_object.name not in bpy.data.objects:
        return
    update_materials_realtime(props.effect_object, props)
    _refresh_viewport(context)


def _refresh_viewport(context):
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            area.tag_redraw()


# ============================================================================
# FRAME CHANGE HANDLER
# ============================================================================

@bpy.app.handlers.persistent
def frame_change_handler(scene):
    """Called on frame change for keyframe playback"""
    global _is_playing
    props = scene.plexus_props
    if not props.effect_object or not props.auto_update_on_frame:
        return
    if props.effect_object.name not in bpy.data.objects:
        return
    _is_playing = True
    try:
        rebuild_plexus(props.effect_object, props)
        update_materials_realtime(props.effect_object, props)
    finally:
        _is_playing = False


@bpy.app.handlers.persistent
def load_handler(dummy):
    """Persist handler after file load"""
    pass


# ============================================================================
# PROPERTY GROUPS
# ============================================================================

class PlexusEffectorItem(PropertyGroup):
    """Single effector item"""
    name: StringProperty(name="Name", default="Effector")
    enabled: BoolProperty(name="Enabled", default=True, update=on_geometry_update,
        description="Enable/disable this effector")
    object: PointerProperty(name="Object", type=bpy.types.Object, update=on_geometry_update,
        description="Object to use as effector center")
    effect_type: EnumProperty(
        name="Type",
        items=[
            ('BLOCK', "Block", "Block connections within radius"),
            ('ATTRACT', "Attract", "Pull points toward center"),
            ('REPEL', "Repel", "Push points away from center"),
            ('SCALE', "Scale", "Scale geometry by distance"),
        ],
        default='BLOCK',
        update=on_geometry_update,
        description="Type of effect to apply"
    )
    falloff_type: EnumProperty(
        name="Falloff",
        items=[
            ('SMOOTH', "Smooth", "Smooth falloff (ease in/out)"),
            ('LINEAR', "Linear", "Linear falloff"),
            ('SHARP', "Sharp", "Sharp cutoff at 50%"),
            ('CONSTANT', "Constant", "Full strength throughout"),
        ],
        default='SMOOTH',
        update=on_geometry_update,
        description="How effect strength falls off with distance"
    )
    radius: FloatProperty(name="Radius", default=1.5, min=0.01, max=100.0,
        update=on_geometry_update, description="Radius of effect influence")
    strength: FloatProperty(name="Strength", default=1.0, min=0.0, max=5.0,
        update=on_geometry_update, description="Effect strength multiplier")


class PlexusPresetItem(PropertyGroup):
    """Saved preset item"""
    name: StringProperty(name="Name", default="Preset")
    data: StringProperty(name="Data", default="{}")


class PlexusProperties(PropertyGroup):
    """
    Main Plexus Pro properties.
    All animatable properties support native Blender keyframing (I key, right-click).
    Lock properties to prevent accidental changes.
    """
    
    # ==================== LOCKS ====================
    lock_source: BoolProperty(name="Lock Source", default=False,
        description="Lock source settings to prevent changes")
    lock_connections: BoolProperty(name="Lock Connections", default=False,
        description="Lock connection settings")
    lock_points: BoolProperty(name="Lock Points", default=False,
        description="Lock point geometry settings")
    lock_lines: BoolProperty(name="Lock Lines", default=False,
        description="Lock line geometry settings")
    lock_triangles: BoolProperty(name="Lock Triangles", default=False,
        description="Lock triangle settings")
    lock_transform: BoolProperty(name="Lock Transform", default=False,
        description="Lock global transform settings")
    lock_point_material: BoolProperty(name="Lock Point Material", default=False,
        description="Lock point material settings")
    lock_line_material: BoolProperty(name="Lock Line Material", default=False,
        description="Lock line material settings")
    lock_triangle_material: BoolProperty(name="Lock Triangle Material", default=False,
        description="Lock triangle material settings")
    
    # ==================== SOURCE ====================
    source_mode: EnumProperty(
        name="Source Mode",
        items=[
            ('VOLUME', "Volume", "Random points in cubic volume"),
            ('SPHERE', "Sphere", "Points distributed on sphere surface"),
            ('GRID', "Grid", "Regular 3D grid pattern"),
            ('MESH', "Mesh Vertices", "Use mesh object vertices as points"),
            ('SURFACE', "Mesh Surface", "Scatter random points on mesh surface"),
            ('COLLECTION', "Collection", "Use object origins from a collection"),
        ],
        default='VOLUME',
        update=on_geometry_update,
        description="Method for generating source points"
    )
    
    source_object: PointerProperty(
        name="Source Object",
        type=bpy.types.Object,
        update=on_geometry_update,
        description="Mesh object to use as point source"
    )
    
    source_collection: PointerProperty(
        name="Source Collection",
        type=bpy.types.Collection,
        update=on_geometry_update,
        description="Collection of objects to use as points"
    )
    
    point_count: IntProperty(
        name="Point Count",
        default=50, min=3, max=5000,
        update=on_geometry_update,
        description="Number of points to generate",
        options={'ANIMATABLE'}
    )
    
    volume_size: FloatProperty(
        name="Volume Size",
        default=5.0, min=0.1, max=100.0,
        update=on_geometry_update,
        description="Size of the generation volume/sphere",
        options={'ANIMATABLE'}
    )
    
    grid_divisions: IntProperty(
        name="Grid Divisions",
        default=4, min=2, max=20,
        update=on_geometry_update,
        description="Number of divisions per axis for grid mode"
    )
    
    seed: IntProperty(
        name="Random Seed",
        default=0, min=0, max=10000,
        update=on_geometry_update,
        description="Seed for random generation. Animate for morphing effect",
        options={'ANIMATABLE'}
    )
    
    jitter: FloatProperty(
        name="Jitter",
        default=0.0, min=0.0, max=5.0,
        update=on_geometry_update,
        description="Random position offset. Animate for vibration",
        options={'ANIMATABLE'}
    )
    
    # ==================== CONNECTIONS ====================
    connection_mode: EnumProperty(
        name="Connection Mode",
        items=[
            ('DISTANCE', "Distance", "Connect points within maximum distance"),
            ('NEAREST', "Nearest N", "Connect to N nearest neighbors"),
            ('DELAUNAY', "Delaunay", "Delaunay-style triangulation connections"),
        ],
        default='DISTANCE',
        update=on_geometry_update,
        description="Algorithm for determining connections"
    )
    
    max_distance: FloatProperty(
        name="Max Distance",
        default=2.0, min=0.001, max=50.0,
        update=on_geometry_update,
        description="Maximum connection distance. Animate 0→max to reveal network",
        options={'ANIMATABLE'}
    )
    
    min_distance: FloatProperty(
        name="Min Distance",
        default=0.0, min=0.0, max=20.0,
        update=on_geometry_update,
        description="Minimum connection distance (creates hollow center)",
        options={'ANIMATABLE'}
    )
    
    max_connections: IntProperty(
        name="Max Connections",
        default=6, min=1, max=30,
        update=on_geometry_update,
        description="Maximum connections per point"
    )
    
    connection_probability: FloatProperty(
        name="Probability",
        default=1.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_geometry_update,
        description="Probability of each connection. Animate for fade effect",
        options={'ANIMATABLE'}
    )
    
    # ==================== GEOMETRY: POINTS ====================
    enable_points: BoolProperty(
        name="Enable Points",
        default=True,
        update=on_geometry_update,
        description="Generate point geometry at each vertex"
    )
    
    point_type: EnumProperty(
        name="Point Shape",
        items=[
            ('ICO', "Icosphere", "20-face icosahedron (clean geometric)"),
            ('UV', "UV Sphere", "Parametric sphere (smoother)"),
            ('CUBE', "Cube", "6-face cube"),
            ('TETRA', "Tetrahedron", "4-face pyramid"),
            ('OCTA', "Octahedron", "8-face diamond"),
            ('CUSTOM', "Custom", "Use custom mesh object"),
        ],
        default='ICO',
        update=on_geometry_update,
        description="Shape of point geometry"
    )
    
    point_object: PointerProperty(
        name="Custom Point Object",
        type=bpy.types.Object,
        update=on_geometry_update,
        description="Custom mesh to instance at each point"
    )
    
    point_subdivisions: IntProperty(
        name="Subdivisions",
        default=0, min=0, max=3,
        update=on_geometry_update,
        description="Subdivision level for smoother points (0-3)"
    )
    
    point_scale: FloatProperty(
        name="Point Size",
        default=0.12, min=0.001, max=5.0,
        update=on_geometry_update,
        description="Size of each point. Animate for pulsing",
        options={'ANIMATABLE'}
    )
    
    point_scale_random: FloatProperty(
        name="Size Variation",
        default=0.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_geometry_update,
        description="Random variation in point size",
        options={'ANIMATABLE'}
    )
    
    point_scale_by_connections: BoolProperty(
        name="Scale by Connections",
        default=False,
        update=on_geometry_update,
        description="Scale points based on connection count (more connections = larger)"
    )
    
    # ==================== GEOMETRY: LINES ====================
    enable_lines: BoolProperty(
        name="Enable Lines",
        default=True,
        update=on_geometry_update,
        description="Generate line geometry for connections"
    )
    
    line_type: EnumProperty(
        name="Line Type",
        items=[
            ('TUBE', "Tube", "Cylindrical tubes"),
            ('RIBBON', "Ribbon", "Flat ribbon geometry"),
            ('BEAM', "Beam", "Square cross-section beams"),
        ],
        default='TUBE',
        update=on_geometry_update,
        description="Cross-section shape of lines"
    )
    
    line_subdivisions: IntProperty(
        name="Length Subdivisions",
        default=0, min=0, max=4,
        update=on_geometry_update,
        description="Subdivisions along line length (for bending/deformation)"
    )
    
    line_thickness: FloatProperty(
        name="Thickness",
        default=0.025, min=0.001, max=1.0,
        update=on_geometry_update,
        description="Line thickness. Animate for breathing effect",
        options={'ANIMATABLE'}
    )
    
    line_segments: IntProperty(
        name="Radial Segments",
        default=6, min=3, max=24,
        update=on_geometry_update,
        description="Number of segments around circumference"
    )
    
    line_taper: FloatProperty(
        name="Taper",
        default=0.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_geometry_update,
        description="Taper lines toward endpoints",
        options={'ANIMATABLE'}
    )
    
    # ==================== GEOMETRY: TRIANGLES ====================
    enable_triangles: BoolProperty(
        name="Enable Triangles",
        default=False,
        update=on_geometry_update,
        description="Generate triangular faces between connected points"
    )
    
    triangle_mode: EnumProperty(
        name="Triangle Mode",
        items=[
            ('CONNECTED', "Connected Only", "Only between mutually connected triplets"),
            ('PROXIMITY', "Proximity", "Based on point proximity"),
        ],
        default='CONNECTED',
        update=on_geometry_update,
        description="Method for determining triangles"
    )
    
    triangle_subdivisions: IntProperty(
        name="Subdivisions",
        default=0, min=0, max=4,
        update=on_geometry_update,
        description="Subdivision level for smoother triangles"
    )
    
    triangle_max_edge: FloatProperty(
        name="Max Edge Length",
        default=2.5, min=0.1, max=50.0,
        update=on_geometry_update,
        description="Maximum edge length for triangles",
        options={'ANIMATABLE'}
    )
    
    triangle_max_area: FloatProperty(
        name="Max Area",
        default=3.0, min=0.01, max=100.0,
        update=on_geometry_update,
        description="Maximum triangle area",
        options={'ANIMATABLE'}
    )
    
    # ==================== LAYERS ====================
    layer_count: IntProperty(
        name="Layer Count",
        default=1, min=1, max=10,
        update=on_geometry_update,
        description="Number of concentric plexus layers"
    )
    
    layer_scale_step: FloatProperty(
        name="Layer Scale Step",
        default=0.2, min=0.0, max=2.0,
        update=on_geometry_update,
        description="Scale increase per layer",
        options={'ANIMATABLE'}
    )
    
    layer_connect: BoolProperty(
        name="Connect Layers",
        default=False,
        update=on_geometry_update,
        description="Create connections between layers"
    )
    
    # ==================== GLOBAL TRANSFORM ====================
    global_scale: FloatProperty(
        name="Global Scale",
        default=1.0, min=0.001, max=20.0,
        update=on_geometry_update,
        description="Scale entire plexus. Animate for grow/shrink",
        options={'ANIMATABLE'}
    )
    
    global_rotation: FloatProperty(
        name="Global Rotation",
        default=0.0,
        subtype='ANGLE',
        update=on_geometry_update,
        description="Rotate plexus around Z axis. Animate for spinning",
        options={'ANIMATABLE'}
    )
    
    # ==================== SHADING ====================
    shading_mode: EnumProperty(
        name="Shading Mode",
        items=[
            ('SMOOTH', "Smooth", "Smooth shading"),
            ('FLAT', "Flat", "Flat shading"),
        ],
        default='SMOOTH',
        update=on_geometry_update,
        description="Surface shading mode"
    )
    
    # ==================== POINT MATERIAL ====================
    point_color: FloatVectorProperty(
        name="Point Color",
        subtype='COLOR',
        size=4,
        default=(1.0, 0.4, 0.1, 1.0),
        min=0.0, max=1.0,
        update=on_material_update,
        description="Base color for points",
        options={'ANIMATABLE'}
    )
    
    point_emission: FloatProperty(
        name="Point Emission",
        default=5.0, min=0.0, max=100.0,
        update=on_material_update,
        description="Emission/glow strength. Animate for pulsing",
        options={'ANIMATABLE'}
    )
    
    point_metallic: FloatProperty(
        name="Point Metallic",
        default=0.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Metallic appearance",
        options={'ANIMATABLE'}
    )
    
    point_roughness: FloatProperty(
        name="Point Roughness",
        default=0.3, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Surface roughness",
        options={'ANIMATABLE'}
    )
    
    # ==================== LINE MATERIAL ====================
    line_color: FloatVectorProperty(
        name="Line Color",
        subtype='COLOR',
        size=4,
        default=(0.1, 0.5, 1.0, 1.0),
        min=0.0, max=1.0,
        update=on_material_update,
        description="Base color for lines",
        options={'ANIMATABLE'}
    )
    
    line_emission: FloatProperty(
        name="Line Emission",
        default=2.0, min=0.0, max=100.0,
        update=on_material_update,
        description="Emission/glow strength",
        options={'ANIMATABLE'}
    )
    
    line_metallic: FloatProperty(
        name="Line Metallic",
        default=0.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Metallic appearance",
        options={'ANIMATABLE'}
    )
    
    line_roughness: FloatProperty(
        name="Line Roughness",
        default=0.4, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Surface roughness",
        options={'ANIMATABLE'}
    )
    
    # ==================== TRIANGLE MATERIAL ====================
    triangle_color: FloatVectorProperty(
        name="Triangle Color",
        subtype='COLOR',
        size=4,
        default=(0.2, 0.4, 1.0, 0.15),
        min=0.0, max=1.0,
        update=on_material_update,
        description="Base color for triangles",
        options={'ANIMATABLE'}
    )
    
    triangle_emission: FloatProperty(
        name="Triangle Emission",
        default=0.5, min=0.0, max=50.0,
        update=on_material_update,
        description="Emission/glow strength",
        options={'ANIMATABLE'}
    )
    
    triangle_opacity: FloatProperty(
        name="Triangle Opacity",
        default=0.15, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Transparency level",
        options={'ANIMATABLE'}
    )
    
    # ==================== ANIMATION ====================
    auto_update_on_frame: BoolProperty(
        name="Auto Update on Frame Change",
        default=False,
        description="Rebuild plexus on every frame change (required for keyframe playback)"
    )
    
    anim_preset_duration: IntProperty(
        name="Preset Duration",
        default=60, min=10, max=1000,
        description="Duration in frames for animation presets"
    )
    
    # ==================== EFFECTORS ====================
    effectors: CollectionProperty(type=PlexusEffectorItem)
    active_effector_index: IntProperty(name="Active Effector", default=0)
    
    # ==================== PRESETS ====================
    presets: CollectionProperty(type=PlexusPresetItem)
    active_preset_index: IntProperty(name="Active Preset", default=0)
    preset_name: StringProperty(name="Preset Name", default="My Preset")
    
    # ==================== STATE ====================
    effect_object: PointerProperty(
        name="Plexus Object",
        type=bpy.types.Object,
        description="The active plexus mesh object"
    )
    
    show_stats: BoolProperty(
        name="Show Statistics",
        default=False,
        description="Display network statistics"
    )
    
    # Statistics (read-only display)
    stat_points: IntProperty(name="Points", default=0)
    stat_connections: IntProperty(name="Connections", default=0)
    stat_triangles: IntProperty(name="Triangles", default=0)
    stat_faces: IntProperty(name="Total Faces", default=0)


# ============================================================================
# GEOMETRY GENERATION
# ============================================================================

def generate_points(props, seed_offset=0):
    """Generate source points based on selected mode"""
    points = []
    random.seed(props.seed + seed_offset)
    
    src_obj = props.source_object
    src_col = props.source_collection
    global_scale = props.global_scale
    rotation = props.global_rotation
    rot_mat = Matrix.Rotation(rotation, 3, 'Z')
    
    if props.source_mode == 'VOLUME':
        s = props.volume_size * global_scale
        for _ in range(props.point_count):
            pt = Vector((
                (random.random() - 0.5) * s,
                (random.random() - 0.5) * s,
                (random.random() - 0.5) * s
            ))
            points.append(rot_mat @ pt)
    
    elif props.source_mode == 'SPHERE':
        r = props.volume_size / 2 * global_scale
        for _ in range(props.point_count):
            theta = random.random() * 2 * pi
            phi = acos(2 * random.random() - 1)
            pt = Vector((
                r * sin(phi) * cos(theta),
                r * sin(phi) * sin(theta),
                r * cos(phi)
            ))
            points.append(rot_mat @ pt)
    
    elif props.source_mode == 'GRID':
        n = props.grid_divisions
        s = props.volume_size * global_scale
        step = s / (n - 1) if n > 1 else 0
        offset = s / 2
        for i in range(n):
            for j in range(n):
                for k in range(n):
                    pt = Vector((
                        i * step - offset,
                        j * step - offset,
                        k * step - offset
                    ))
                    points.append(rot_mat @ pt)
    
    elif props.source_mode == 'MESH' and src_obj and src_obj.type == 'MESH':
        mat = src_obj.matrix_world
        for v in src_obj.data.vertices:
            pt = mat @ v.co.copy()
            points.append(rot_mat @ (pt * global_scale))
    
    elif props.source_mode == 'SURFACE' and src_obj and src_obj.type == 'MESH':
        mat = src_obj.matrix_world
        mesh = src_obj.data
        if mesh.polygons:
            for _ in range(props.point_count):
                face = random.choice(mesh.polygons)
                verts = [mat @ mesh.vertices[idx].co for idx in face.vertices[:3]]
                r1, r2 = random.random(), random.random()
                if r1 + r2 > 1:
                    r1, r2 = 1 - r1, 1 - r2
                pt = verts[0] + r1 * (verts[1] - verts[0]) + r2 * (verts[2] - verts[0])
                points.append(rot_mat @ (pt * global_scale))
    
    elif props.source_mode == 'COLLECTION' and src_col:
        for obj in src_col.objects:
            pt = obj.matrix_world.translation.copy()
            points.append(rot_mat @ (pt * global_scale))
    
    # Apply jitter
    if props.jitter > 0:
        jit = props.jitter * global_scale
        for i, pt in enumerate(points):
            offset = Vector((
                (random.random() - 0.5) * jit,
                (random.random() - 0.5) * jit,
                (random.random() - 0.5) * jit
            ))
            points[i] = pt + offset
    
    return points


def calc_effector_influence(point, effectors):
    """Calculate combined effector influence at a point"""
    for eff in effectors:
        if not eff.enabled or not eff.object:
            continue
        
        eff_pos = eff.object.matrix_world.translation
        dist = (point - eff_pos).length
        
        if dist >= eff.radius:
            continue
        
        t = dist / eff.radius
        
        if eff.falloff_type == 'SMOOTH':
            influence = 1.0 - (t * t * (3 - 2 * t))
        elif eff.falloff_type == 'LINEAR':
            influence = 1.0 - t
        elif eff.falloff_type == 'SHARP':
            influence = 1.0 if t < 0.5 else 0.0
        else:  # CONSTANT
            influence = 1.0
        
        influence *= eff.strength
        
        if eff.effect_type == 'BLOCK' and influence > 0.3:
            return -999  # Signal to block
    
    return 0


def generate_connections(points, props, effectors):
    """Generate connections between points"""
    connections = []
    random.seed(props.seed + 1000)
    n = len(points)
    
    if props.connection_mode == 'DISTANCE':
        for i in range(n):
            for j in range(i + 1, n):
                dist = (points[i] - points[j]).length
                if props.min_distance <= dist <= props.max_distance:
                    if props.connection_probability < 1.0:
                        if random.random() > props.connection_probability:
                            continue
                    mid = (points[i] + points[j]) / 2
                    if calc_effector_influence(mid, effectors) != -999:
                        connections.append((i, j))
    
    elif props.connection_mode == 'NEAREST':
        for i in range(n):
            dists = []
            for j in range(n):
                if i != j:
                    d = (points[i] - points[j]).length
                    if d <= props.max_distance:
                        dists.append((d, j))
            dists.sort()
            for d, j in dists[:props.max_connections]:
                conn = tuple(sorted([i, j]))
                if conn not in connections:
                    mid = (points[i] + points[j]) / 2
                    if calc_effector_influence(mid, effectors) != -999:
                        connections.append(conn)
    
    elif props.connection_mode == 'DELAUNAY':
        all_conn = []
        for i in range(n):
            for j in range(i + 1, n):
                d = (points[i] - points[j]).length
                if d <= props.max_distance:
                    all_conn.append((d, i, j))
        all_conn.sort()
        
        conn_count = {i: 0 for i in range(n)}
        for d, i, j in all_conn:
            if conn_count[i] < props.max_connections and conn_count[j] < props.max_connections:
                mid = (points[i] + points[j]) / 2
                if calc_effector_influence(mid, effectors) != -999:
                    connections.append((i, j))
                    conn_count[i] += 1
                    conn_count[j] += 1
    
    return connections


def generate_triangles(points, connections, props, effectors):
    """Generate triangles from connected points"""
    if not props.enable_triangles:
        return []
    
    n = len(points)
    adj = {i: set() for i in range(n)}
    for i, j in connections:
        adj[i].add(j)
        adj[j].add(i)
    
    triangles = []
    found = set()
    
    for i in range(n):
        for j in adj[i]:
            if j <= i:
                continue
            common = adj[i] & adj[j]
            for k in common:
                if k <= j:
                    continue
                
                p1, p2, p3 = points[i], points[j], points[k]
                
                # Check edge lengths
                max_edge = max(
                    (p1 - p2).length,
                    (p2 - p3).length,
                    (p3 - p1).length
                )
                if max_edge > props.triangle_max_edge:
                    continue
                
                # Check area
                area = (p2 - p1).cross(p3 - p1).length / 2
                if area > props.triangle_max_area or area < 0.0001:
                    continue
                
                # Check effectors
                center = (p1 + p2 + p3) / 3
                if calc_effector_influence(center, effectors) == -999:
                    continue
                
                tri = tuple(sorted([i, j, k]))
                if tri not in found:
                    found.add(tri)
                    triangles.append((i, j, k))
    
    return triangles


def count_connections(connections, num_points):
    """Count connections per point"""
    counts = [0] * num_points
    for i, j in connections:
        counts[i] += 1
        counts[j] += 1
    return counts


def subdivide_icosphere(verts_data, faces_data, subdivisions):
    """Subdivide icosphere with proper spherical interpolation"""
    verts_list = list(verts_data)
    faces_list = list(faces_data)
    
    for _ in range(subdivisions):
        new_faces = []
        edge_midpoints = {}
        
        # Calculate base radius from first vertex
        if verts_list:
            base_radius = sqrt(verts_list[0][0]**2 + verts_list[0][1]**2 + verts_list[0][2]**2)
        else:
            base_radius = 1.0
        
        for face in faces_list:
            v = [verts_list[i] for i in face]
            mids = []
            
            for idx in range(3):
                edge = tuple(sorted([face[idx], face[(idx + 1) % 3]]))
                if edge not in edge_midpoints:
                    # Calculate midpoint
                    mid = (
                        (v[idx][0] + v[(idx + 1) % 3][0]) / 2,
                        (v[idx][1] + v[(idx + 1) % 3][1]) / 2,
                        (v[idx][2] + v[(idx + 1) % 3][2]) / 2
                    )
                    # Normalize to sphere surface
                    length = sqrt(mid[0]**2 + mid[1]**2 + mid[2]**2)
                    if length > 0.0001:
                        mid = (
                            mid[0] / length * base_radius,
                            mid[1] / length * base_radius,
                            mid[2] / length * base_radius
                        )
                    edge_midpoints[edge] = len(verts_list)
                    verts_list.append(mid)
                mids.append(edge_midpoints[edge])
            
            # Create 4 new faces
            new_faces.append((face[0], mids[0], mids[2]))
            new_faces.append((mids[0], face[1], mids[1]))
            new_faces.append((mids[2], mids[1], face[2]))
            new_faces.append((mids[0], mids[1], mids[2]))
        
        faces_list = new_faces
    
    return verts_list, faces_list


def create_point_geo(bm, center, scale, point_type, custom_obj, subdivisions):
    """Create point geometry at center position"""
    
    if point_type == 'CUSTOM' and custom_obj and custom_obj.type == 'MESH':
        src_mesh = custom_obj.data
        vert_map = {}
        for i, v in enumerate(src_mesh.vertices):
            vert_map[i] = bm.verts.new(center + v.co * scale)
        for poly in src_mesh.polygons:
            try:
                bm.faces.new([vert_map[i] for i in poly.vertices])
            except:
                pass
        return
    
    # Define base geometry
    if point_type == 'ICO':
        t = (1.0 + sqrt(5.0)) / 2.0 * scale
        s = scale
        verts_data = [
            (-s, t, 0), (s, t, 0), (-s, -t, 0), (s, -t, 0),
            (0, -s, t), (0, s, t), (0, -s, -t), (0, s, -t),
            (t, 0, -s), (t, 0, s), (-t, 0, -s), (-t, 0, s),
        ]
        faces_data = [
            (0, 11, 5), (0, 5, 1), (0, 1, 7), (0, 7, 10), (0, 10, 11),
            (1, 5, 9), (5, 11, 4), (11, 10, 2), (10, 7, 6), (7, 1, 8),
            (3, 9, 4), (3, 4, 2), (3, 2, 6), (3, 6, 8), (3, 8, 9),
            (4, 9, 5), (2, 4, 11), (6, 2, 10), (8, 6, 7), (9, 8, 1),
        ]
        if subdivisions > 0:
            verts_data, faces_data = subdivide_icosphere(verts_data, faces_data, subdivisions)
    
    elif point_type == 'CUBE':
        s = scale * 0.7
        verts_data = [
            (-s, -s, -s), (s, -s, -s), (s, s, -s), (-s, s, -s),
            (-s, -s, s), (s, -s, s), (s, s, s), (-s, s, s),
        ]
        faces_data = [
            (0, 1, 2, 3), (4, 7, 6, 5), (0, 4, 5, 1),
            (2, 6, 7, 3), (0, 3, 7, 4), (1, 5, 6, 2),
        ]
    
    elif point_type == 'TETRA':
        s = scale * 1.2
        verts_data = [(s, s, s), (s, -s, -s), (-s, s, -s), (-s, -s, s)]
        faces_data = [(0, 1, 2), (0, 2, 3), (0, 3, 1), (1, 3, 2)]
    
    elif point_type == 'OCTA':
        s = scale
        verts_data = [
            (0, 0, s), (0, 0, -s), (s, 0, 0),
            (-s, 0, 0), (0, s, 0), (0, -s, 0)
        ]
        faces_data = [
            (0, 4, 2), (0, 2, 5), (0, 5, 3), (0, 3, 4),
            (1, 2, 4), (1, 5, 2), (1, 3, 5), (1, 4, 3),
        ]
    
    elif point_type == 'UV':
        segments, rings = 8, 6
        verts_data = [(0, 0, scale)]
        for ring in range(1, rings):
            phi = pi * ring / rings
            for seg in range(segments):
                theta = 2 * pi * seg / segments
                verts_data.append((
                    scale * sin(phi) * cos(theta),
                    scale * sin(phi) * sin(theta),
                    scale * cos(phi)
                ))
        verts_data.append((0, 0, -scale))
        
        faces_data = []
        for i in range(segments):
            faces_data.append((0, 1 + i, 1 + (i + 1) % segments))
        for ring in range(rings - 2):
            for seg in range(segments):
                c = 1 + ring * segments + seg
                n = 1 + ring * segments + (seg + 1) % segments
                cu = 1 + (ring + 1) * segments + seg
                nu = 1 + (ring + 1) * segments + (seg + 1) % segments
                faces_data.append((c, n, nu, cu))
        bottom = len(verts_data) - 1
        for i in range(segments):
            c = 1 + (rings - 2) * segments + i
            n = 1 + (rings - 2) * segments + (i + 1) % segments
            faces_data.append((bottom, n, c))
    else:
        return
    
    # Create BMesh geometry
    verts = [bm.verts.new(center + Vector(v)) for v in verts_data]
    for f in faces_data:
        try:
            bm.faces.new([verts[i] for i in f])
        except:
            pass


def create_line_geo(bm, start, end, radius, segments, line_type, taper, subdivisions):
    """Create line geometry between two points"""
    direction = end - start
    length = direction.length
    if length < 0.0001:
        return
    direction.normalize()
    
    # Calculate rotation matrix to align Z with direction
    z = Vector((0, 0, 1))
    axis = z.cross(direction)
    if axis.length < 0.0001:
        rot = Matrix.Identity(4) if direction.z > 0 else Matrix.Rotation(pi, 4, 'X')
    else:
        axis.normalize()
        rot = Matrix.Rotation(z.angle(direction), 4, axis)
    
    num_length_segs = 1 + subdivisions
    
    if line_type == 'TUBE':
        rings = []
        for seg in range(num_length_segs + 1):
            t = seg / num_length_segs
            pos = start + (end - start) * t
            r = radius * (1.0 - taper * t)
            ring = []
            for i in range(segments):
                angle = (i / segments) * 2 * pi
                local = Vector((cos(angle), sin(angle), 0))
                ring.append(bm.verts.new(pos + rot @ (local * r)))
            rings.append(ring)
        
        for seg in range(num_length_segs):
            for i in range(segments):
                ni = (i + 1) % segments
                try:
                    bm.faces.new([rings[seg][i], rings[seg][ni], rings[seg + 1][ni], rings[seg + 1][i]])
                except:
                    pass
    
    elif line_type == 'RIBBON':
        up = Vector((0, 1, 0))
        if abs(direction.dot(up)) > 0.99:
            up = Vector((1, 0, 0))
        side = direction.cross(up).normalized()
        
        edges = []
        for seg in range(num_length_segs + 1):
            t = seg / num_length_segs
            pos = start + (end - start) * t
            r = radius * (1.0 - taper * t)
            edges.append((bm.verts.new(pos + side * r), bm.verts.new(pos - side * r)))
        
        for seg in range(num_length_segs):
            try:
                bm.faces.new([edges[seg][0], edges[seg][1], edges[seg + 1][1], edges[seg + 1][0]])
            except:
                pass
    
    elif line_type == 'BEAM':
        up = Vector((0, 1, 0))
        if abs(direction.dot(up)) > 0.99:
            up = Vector((1, 0, 0))
        side = direction.cross(up).normalized()
        up = side.cross(direction).normalized()
        
        corners_list = []
        for seg in range(num_length_segs + 1):
            t = seg / num_length_segs
            pos = start + (end - start) * t
            r = radius * (1.0 - taper * t)
            corners = [
                bm.verts.new(pos + (side + up) * r),
                bm.verts.new(pos + (-side + up) * r),
                bm.verts.new(pos + (-side - up) * r),
                bm.verts.new(pos + (side - up) * r),
            ]
            corners_list.append(corners)
        
        for seg in range(num_length_segs):
            for i in range(4):
                ni = (i + 1) % 4
                try:
                    bm.faces.new([corners_list[seg][i], corners_list[seg][ni],
                                  corners_list[seg + 1][ni], corners_list[seg + 1][i]])
                except:
                    pass


def create_triangle_geo(bm, p1, p2, p3, subdivisions):
    """Create triangle with optional subdivisions"""
    if subdivisions == 0:
        v1 = bm.verts.new(p1)
        v2 = bm.verts.new(p2)
        v3 = bm.verts.new(p3)
        try:
            bm.faces.new([v1, v2, v3])
        except:
            pass
    else:
        # Barycentric subdivision
        n = subdivisions + 1
        verts = {}
        for i in range(n + 1):
            for j in range(n + 1 - i):
                u = i / n
                v = j / n
                w = 1 - u - v
                pos = p1 * w + p2 * u + p3 * v
                verts[(i, j)] = bm.verts.new(pos)
        
        for i in range(n):
            for j in range(n - i):
                try:
                    bm.faces.new([verts[(i, j)], verts[(i + 1, j)], verts[(i, j + 1)]])
                except:
                    pass
                if i + j < n - 1:
                    try:
                        bm.faces.new([verts[(i + 1, j)], verts[(i + 1, j + 1)], verts[(i, j + 1)]])
                    except:
                        pass


def rebuild_plexus(obj, props):
    """Main rebuild function - generates entire plexus mesh"""
    effectors = list(props.effectors)
    base_points = generate_points(props)
    
    if not base_points:
        return
    
    center = sum(base_points, Vector()) / len(base_points)
    face_materials = []
    bm = bmesh.new()
    
    total_points = 0
    total_connections = 0
    total_triangles = 0
    
    for layer_idx in range(props.layer_count):
        layer_scale = 1.0 + layer_idx * props.layer_scale_step
        
        if layer_idx == 0:
            layer_points = [p.copy() for p in base_points]
        else:
            layer_points = [center + (p - center) * layer_scale for p in base_points]
        
        connections = generate_connections(layer_points, props, effectors)
        triangles = generate_triangles(layer_points, connections, props, effectors)
        conn_counts = count_connections(connections, len(layer_points))
        max_conn = max(conn_counts) if conn_counts else 1
        
        total_points += len(layer_points)
        total_connections += len(connections)
        total_triangles += len(triangles)
        
        # Generate Points (Material Index 0)
        point_start = len(bm.faces)
        if props.enable_points:
            for pt_idx, pt in enumerate(layer_points):
                scale = props.point_scale * layer_scale
                if props.point_scale_random > 0:
                    scale *= 1.0 + (random.random() - 0.5) * 2 * props.point_scale_random
                if props.point_scale_by_connections and max_conn > 0:
                    scale *= 0.5 + 0.5 * (conn_counts[pt_idx] / max_conn)
                create_point_geo(bm, pt, scale, props.point_type,
                                props.point_object, props.point_subdivisions)
        point_end = len(bm.faces)
        if point_end > point_start:
            face_materials.append((point_start, point_end, 0))
        
        # Generate Lines (Material Index 1)
        line_start = len(bm.faces)
        if props.enable_lines:
            for i, j in connections:
                thickness = props.line_thickness * layer_scale
                create_line_geo(bm, layer_points[i], layer_points[j], thickness,
                               props.line_segments, props.line_type, props.line_taper,
                               props.line_subdivisions)
        line_end = len(bm.faces)
        if line_end > line_start:
            face_materials.append((line_start, line_end, 1))
        
        # Generate Triangles (Material Index 2)
        tri_start = len(bm.faces)
        if props.enable_triangles:
            for i, j, k in triangles:
                create_triangle_geo(bm, layer_points[i], layer_points[j], layer_points[k],
                                   props.triangle_subdivisions)
        tri_end = len(bm.faces)
        if tri_end > tri_start:
            face_materials.append((tri_start, tri_end, 2))
    
    # Convert to mesh
    new_mesh = bpy.data.meshes.new("PlexusPro_Mesh")
    bm.to_mesh(new_mesh)
    bm.free()
    
    # Apply shading
    use_smooth = props.shading_mode == 'SMOOTH'
    for poly in new_mesh.polygons:
        poly.use_smooth = use_smooth
    
    # Replace mesh data
    old_mesh = obj.data
    obj.data = new_mesh
    if old_mesh and old_mesh.users == 0:
        bpy.data.meshes.remove(old_mesh)
    
    # Setup materials
    setup_materials(obj, props)
    
    # Assign material indices
    mesh = obj.data
    for start_idx, end_idx, mat_idx in face_materials:
        for poly_idx in range(start_idx, end_idx):
            if poly_idx < len(mesh.polygons):
                mesh.polygons[poly_idx].material_index = mat_idx
    mesh.update()
    
    # Update statistics
    props.stat_points = total_points
    props.stat_connections = total_connections
    props.stat_triangles = total_triangles
    props.stat_faces = len(mesh.polygons)


# ============================================================================
# MATERIALS
# ============================================================================

def setup_materials(obj, props):
    """Create and assign materials to object"""
    obj.data.materials.clear()
    
    # Point Material (Index 0)
    mat_points = create_material(
        f"{obj.name}_Points",
        props.point_color,
        props.point_emission,
        props.point_metallic,
        props.point_roughness
    )
    obj.data.materials.append(mat_points)
    
    # Line Material (Index 1)
    mat_lines = create_material(
        f"{obj.name}_Lines",
        props.line_color,
        props.line_emission,
        props.line_metallic,
        props.line_roughness
    )
    obj.data.materials.append(mat_lines)
    
    # Triangle Material (Index 2) - with transparency
    if props.enable_triangles:
        mat_tris = create_material(
            f"{obj.name}_Triangles",
            props.triangle_color,
            props.triangle_emission,
            0.0,
            0.5,
            alpha=props.triangle_opacity,
            use_blend=True
        )
        obj.data.materials.append(mat_tris)


def create_material(name, color, emission, metallic, roughness, alpha=1.0, use_blend=False):
    """Create a principled BSDF material with emission"""
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    
    if use_blend:
        mat.blend_method = 'BLEND'
        if hasattr(mat, 'shadow_method'):
            mat.shadow_method = 'NONE'
        mat.show_transparent_back = True
    
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new('ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    bsdf = nodes.new('ShaderNodeBsdfPrincipled')
    bsdf.location = (0, 0)
    bsdf.inputs['Base Color'].default_value = color
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Emission Color'].default_value = color
    bsdf.inputs['Emission Strength'].default_value = emission
    if alpha < 1.0:
        bsdf.inputs['Alpha'].default_value = alpha
    
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat


def update_materials_realtime(obj, props):
    """Update existing materials without recreating them"""
    mats = obj.data.materials
    if len(mats) < 2:
        setup_materials(obj, props)
        return
    
    # Update Point Material
    update_mat_values(mats[0], props.point_color, props.point_emission,
                      props.point_metallic, props.point_roughness, 1.0)
    
    # Update Line Material
    update_mat_values(mats[1], props.line_color, props.line_emission,
                      props.line_metallic, props.line_roughness, 1.0)
    
    # Update Triangle Material
    if len(mats) > 2:
        update_mat_values(mats[2], props.triangle_color, props.triangle_emission,
                          0.0, 0.5, props.triangle_opacity)


def update_mat_values(mat, color, emission, metallic, roughness, alpha):
    """Update values in existing material"""
    if not mat or not mat.use_nodes:
        return
    for node in mat.node_tree.nodes:
        if node.type == 'BSDF_PRINCIPLED':
            node.inputs['Base Color'].default_value = color
            node.inputs['Emission Color'].default_value = color
            node.inputs['Emission Strength'].default_value = emission
            node.inputs['Metallic'].default_value = metallic
            node.inputs['Roughness'].default_value = roughness
            if alpha < 1.0:
                node.inputs['Alpha'].default_value = alpha
            break


# ============================================================================
# OPERATORS
# ============================================================================

class PLEXUSPRO_OT_Create(Operator):
    """Create a new plexus particle network"""
    bl_idname = "plexuspro.create"
    bl_label = "Create Plexus"
    bl_description = "Create a new plexus particle network object"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        
        # Validate source settings
        if props.source_mode in ['MESH', 'SURFACE']:
            if not props.source_object or props.source_object.type != 'MESH':
                self.report({'ERROR'}, "Please select a mesh object as source")
                return {'CANCELLED'}
        
        if props.source_mode == 'COLLECTION':
            if not props.source_collection:
                self.report({'ERROR'}, "Please select a collection as source")
                return {'CANCELLED'}
        
        # Get or create collection
        col = bpy.data.collections.get("PlexusPro")
        if not col:
            col = bpy.data.collections.new("PlexusPro")
            context.scene.collection.children.link(col)
        
        # Create object
        mesh = bpy.data.meshes.new("PlexusPro")
        obj = bpy.data.objects.new("PlexusPro", mesh)
        col.objects.link(obj)
        
        # Set as active plexus
        props.effect_object = obj
        rebuild_plexus(obj, props)
        
        # Select new object
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        context.view_layer.objects.active = obj
        
        self.report({'INFO'}, f"Created plexus: {props.stat_points} points, {props.stat_connections} connections")
        return {'FINISHED'}


class PLEXUSPRO_OT_Update(Operator):
    """Force rebuild the plexus geometry"""
    bl_idname = "plexuspro.update"
    bl_label = "Refresh"
    bl_description = "Force rebuild the plexus geometry"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        if props.effect_object and props.effect_object.name in bpy.data.objects:
            rebuild_plexus(props.effect_object, props)
            self.report({'INFO'}, "Plexus refreshed")
        else:
            self.report({'WARNING'}, "No active plexus")
        return {'FINISHED'}


class PLEXUSPRO_OT_Remove(Operator):
    """Remove the current plexus object"""
    bl_idname = "plexuspro.remove"
    bl_label = "Remove"
    bl_description = "Delete the current plexus object"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        if props.effect_object and props.effect_object.name in bpy.data.objects:
            name = props.effect_object.name
            bpy.data.objects.remove(props.effect_object, do_unlink=True)
            self.report({'INFO'}, f"Removed: {name}")
        props.effect_object = None
        return {'FINISHED'}


class PLEXUSPRO_OT_SelectPlexus(Operator):
    """Use selected object as active plexus"""
    bl_idname = "plexuspro.select_plexus"
    bl_label = "Edit Selected"
    bl_description = "Set the currently selected object as the active plexus to edit"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        obj = context.active_object
        if obj and obj.type == 'MESH':
            context.scene.plexus_props.effect_object = obj
            self.report({'INFO'}, f"Now editing: {obj.name}")
        else:
            self.report({'WARNING'}, "Please select a mesh object")
        return {'FINISHED'}


class PLEXUSPRO_OT_Duplicate(Operator):
    """Create a copy of the plexus with current settings"""
    bl_idname = "plexuspro.duplicate"
    bl_label = "Duplicate"
    bl_description = "Create a copy of the plexus at offset position"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        if not props.effect_object:
            self.report({'ERROR'}, "No active plexus to duplicate")
            return {'CANCELLED'}
        
        col = bpy.data.collections.get("PlexusPro")
        if not col:
            col = bpy.data.collections.new("PlexusPro")
            context.scene.collection.children.link(col)
        
        mesh = bpy.data.meshes.new("PlexusPro")
        new_obj = bpy.data.objects.new("PlexusPro", mesh)
        col.objects.link(new_obj)
        new_obj.location = props.effect_object.location + Vector((2, 0, 0))
        
        rebuild_plexus(new_obj, props)
        self.report({'INFO'}, "Plexus duplicated")
        return {'FINISHED'}


class PLEXUSPRO_OT_AddEffector(Operator):
    """Add a new effector"""
    bl_idname = "plexuspro.add_effector"
    bl_label = "Add Effector"
    bl_description = "Add a new effector to the list"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        eff = props.effectors.add()
        eff.name = f"Effector_{len(props.effectors)}"
        props.active_effector_index = len(props.effectors) - 1
        return {'FINISHED'}


class PLEXUSPRO_OT_RemoveEffector(Operator):
    """Remove selected effector"""
    bl_idname = "plexuspro.remove_effector"
    bl_label = "Remove Effector"
    bl_description = "Remove the selected effector"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        if props.effectors:
            props.effectors.remove(props.active_effector_index)
            props.active_effector_index = max(0, props.active_effector_index - 1)
            on_geometry_update(None, context)
        return {'FINISHED'}


class PLEXUSPRO_OT_QuickPreset(Operator):
    """Apply a quick visual preset"""
    bl_idname = "plexuspro.quick_preset"
    bl_label = "Quick Preset"
    bl_description = "Apply a pre-configured visual style"
    bl_options = {'REGISTER', 'UNDO'}
    
    preset: EnumProperty(
        items=[
            ('NETWORK', "Network", "Blue tech network"),
            ('CRYSTAL', "Crystal", "White crystalline with facets"),
            ('NEON', "Neon", "High contrast neon"),
            ('ORGANIC', "Organic", "Warm organic style"),
            ('TECH', "Tech", "Green technical"),
            ('GALAXY', "Galaxy", "Cosmic particle cloud"),
        ]
    )
    
    def execute(self, context):
        props = context.scene.plexus_props
        
        presets = {
            'NETWORK': {
                'point_color': (0.2, 0.6, 1.0, 1.0),
                'line_color': (0.1, 0.4, 0.9, 1.0),
                'point_emission': 4.0,
                'line_emission': 1.5,
                'enable_triangles': False,
                'point_type': 'ICO',
                'line_type': 'TUBE',
            },
            'CRYSTAL': {
                'point_color': (1.0, 1.0, 1.0, 1.0),
                'line_color': (0.6, 0.8, 1.0, 1.0),
                'triangle_color': (0.4, 0.6, 1.0, 0.15),
                'point_emission': 8.0,
                'line_emission': 3.0,
                'enable_triangles': True,
                'triangle_opacity': 0.15,
                'point_type': 'OCTA',
            },
            'NEON': {
                'point_color': (1.0, 0.0, 0.5, 1.0),
                'line_color': (0.0, 1.0, 0.8, 1.0),
                'point_emission': 15.0,
                'line_emission': 8.0,
                'enable_triangles': False,
            },
            'ORGANIC': {
                'point_color': (0.9, 0.7, 0.5, 1.0),
                'line_color': (0.7, 0.5, 0.3, 1.0),
                'point_emission': 2.0,
                'line_emission': 0.5,
                'enable_triangles': False,
                'point_type': 'UV',
                'shading_mode': 'SMOOTH',
            },
            'TECH': {
                'point_color': (0.0, 1.0, 0.3, 1.0),
                'line_color': (0.0, 0.8, 0.2, 1.0),
                'point_emission': 6.0,
                'line_emission': 2.0,
                'enable_triangles': False,
                'point_type': 'CUBE',
                'line_type': 'BEAM',
                'shading_mode': 'FLAT',
            },
            'GALAXY': {
                'point_color': (1.0, 0.9, 0.7, 1.0),
                'line_color': (0.5, 0.4, 0.8, 1.0),
                'triangle_color': (0.3, 0.2, 0.5, 0.1),
                'point_emission': 10.0,
                'line_emission': 1.0,
                'enable_triangles': True,
                'triangle_opacity': 0.1,
                'point_scale_random': 0.5,
                'source_mode': 'SPHERE',
            },
        }
        
        preset_data = presets.get(self.preset, {})
        for key, value in preset_data.items():
            if hasattr(props, key):
                setattr(props, key, value)
        
        if props.effect_object:
            rebuild_plexus(props.effect_object, props)
        
        return {'FINISHED'}


class PLEXUSPRO_OT_SavePreset(Operator):
    """Save current settings as a custom preset"""
    bl_idname = "plexuspro.save_preset"
    bl_label = "Save Preset"
    bl_description = "Save all current settings as a reusable preset"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        
        # Collect all serializable properties
        prop_names = [
            'source_mode', 'point_count', 'volume_size', 'grid_divisions', 'seed', 'jitter',
            'connection_mode', 'max_distance', 'min_distance', 'max_connections', 'connection_probability',
            'enable_points', 'point_type', 'point_scale', 'point_scale_random', 'point_subdivisions',
            'point_scale_by_connections',
            'enable_lines', 'line_type', 'line_thickness', 'line_segments', 'line_taper', 'line_subdivisions',
            'enable_triangles', 'triangle_mode', 'triangle_max_edge', 'triangle_max_area',
            'triangle_opacity', 'triangle_subdivisions',
            'layer_count', 'layer_scale_step', 'layer_connect',
            'shading_mode', 'global_scale', 'global_rotation',
            'point_emission', 'point_metallic', 'point_roughness',
            'line_emission', 'line_metallic', 'line_roughness',
            'triangle_emission',
        ]
        
        data = {}
        for name in prop_names:
            data[name] = getattr(props, name)
        
        # Handle color properties separately
        data['point_color'] = list(props.point_color)
        data['line_color'] = list(props.line_color)
        data['triangle_color'] = list(props.triangle_color)
        
        preset = props.presets.add()
        preset.name = props.preset_name if props.preset_name else f"Preset_{len(props.presets)}"
        preset.data = json.dumps(data)
        
        self.report({'INFO'}, f"Saved preset: {preset.name}")
        return {'FINISHED'}


class PLEXUSPRO_OT_LoadPreset(Operator):
    """Load selected preset"""
    bl_idname = "plexuspro.load_preset"
    bl_label = "Load Preset"
    bl_description = "Apply the selected preset settings"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        
        if not props.presets or props.active_preset_index >= len(props.presets):
            self.report({'WARNING'}, "No preset selected")
            return {'CANCELLED'}
        
        preset = props.presets[props.active_preset_index]
        
        try:
            data = json.loads(preset.data)
            for key, value in data.items():
                if hasattr(props, key):
                    if isinstance(value, list):
                        setattr(props, key, tuple(value))
                    else:
                        setattr(props, key, value)
            
            if props.effect_object:
                rebuild_plexus(props.effect_object, props)
            
            self.report({'INFO'}, f"Loaded preset: {preset.name}")
        except Exception as e:
            self.report({'ERROR'}, f"Failed to load preset: {e}")
            return {'CANCELLED'}
        
        return {'FINISHED'}


class PLEXUSPRO_OT_DeletePreset(Operator):
    """Delete selected preset"""
    bl_idname = "plexuspro.delete_preset"
    bl_label = "Delete Preset"
    bl_description = "Remove the selected preset"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        props = context.scene.plexus_props
        if props.presets and props.active_preset_index < len(props.presets):
            name = props.presets[props.active_preset_index].name
            props.presets.remove(props.active_preset_index)
            props.active_preset_index = max(0, props.active_preset_index - 1)
            self.report({'INFO'}, f"Deleted preset: {name}")
        return {'FINISHED'}


# ==================== ANIMATION OPERATORS ====================

class PLEXUSPRO_OT_AddCycleModifier(Operator):
    """Add cycle modifier to ALL plexus animation curves"""
    bl_idname = "plexuspro.add_cycle_modifier"
    bl_label = "Add Cycle Modifier"
    bl_description = "Add cycle modifier to loop all plexus keyframe animations"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        scene = context.scene
        
        # Check for animation data on scene
        if not scene.animation_data or not scene.animation_data.action:
            self.report({'WARNING'}, "No animation data found. Add keyframes first.")
            return {'CANCELLED'}
        
        action = scene.animation_data.action
        count = 0
        
        # Iterate through ALL fcurves in the action
        for fcurve in action.fcurves:
            # Check if this curve belongs to plexus_props
            if 'plexus_props' in fcurve.data_path:
                # Check if cycle modifier already exists
                has_cycle = False
                for mod in fcurve.modifiers:
                    if mod.type == 'CYCLES':
                        has_cycle = True
                        break
                
                if not has_cycle:
                    mod = fcurve.modifiers.new(type='CYCLES')
                    # Configure for infinite looping
                    mod.mode_before = 'REPEAT'
                    mod.mode_after = 'REPEAT'
                    count += 1
        
        if count > 0:
            self.report({'INFO'}, f"Added cycle modifier to {count} animation curves")
        else:
            self.report({'INFO'}, "All curves already have cycle modifiers")
        
        return {'FINISHED'}


class PLEXUSPRO_OT_RemoveCycleModifier(Operator):
    """Remove cycle modifiers from plexus animation curves"""
    bl_idname = "plexuspro.remove_cycle_modifier"
    bl_label = "Remove Cycle Modifiers"
    bl_description = "Remove all cycle modifiers from plexus animations"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        scene = context.scene
        
        if not scene.animation_data or not scene.animation_data.action:
            return {'CANCELLED'}
        
        action = scene.animation_data.action
        count = 0
        
        for fcurve in action.fcurves:
            if 'plexus_props' in fcurve.data_path:
                # Remove all cycle modifiers
                mods_to_remove = [m for m in fcurve.modifiers if m.type == 'CYCLES']
                for mod in mods_to_remove:
                    fcurve.modifiers.remove(mod)
                    count += 1
        
        self.report({'INFO'}, f"Removed {count} cycle modifiers")
        return {'FINISHED'}


class PLEXUSPRO_OT_PushToNLA(Operator):
    """Push current animation to NLA as a reusable strip"""
    bl_idname = "plexuspro.push_to_nla"
    bl_label = "Push to NLA"
    bl_description = "Save the current animation as an NLA strip for reuse and blending"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        scene = context.scene
        
        if not scene.animation_data:
            scene.animation_data_create()
        
        if not scene.animation_data.action:
            self.report({'WARNING'}, "No animation to push. Create keyframes first.")
            return {'CANCELLED'}
        
        action = scene.animation_data.action
        
        # Create NLA track
        track = scene.animation_data.nla_tracks.new()
        track.name = "Plexus Animation"
        
        # Create strip from action
        start_frame = int(action.frame_range[0])
        strip = track.strips.new(action.name, start_frame, action)
        strip.name = action.name
        
        # Create new action for continued editing
        new_action = bpy.data.actions.new(name="PlexusAction")
        scene.animation_data.action = new_action
        
        self.report({'INFO'}, f"Pushed '{action.name}' to NLA track")
        return {'FINISHED'}


class PLEXUSPRO_OT_AnimPreset(Operator):
    """Apply a pre-made animation preset"""
    bl_idname = "plexuspro.anim_preset"
    bl_label = "Animation Preset"
    bl_description = "Apply a pre-configured animation to the plexus"
    bl_options = {'REGISTER', 'UNDO'}
    
    preset: EnumProperty(
        items=[
            ('PULSE', "Pulse", "Pulsing glow and size"),
            ('GROW', "Grow", "Grow from nothing"),
            ('REVEAL', "Reveal", "Reveal connections gradually"),
            ('MORPH', "Morph", "Morph between patterns"),
            ('SPIN', "Spin", "Continuous rotation"),
            ('BREATHE', "Breathe", "Gentle breathing animation"),
            ('COLOR_CYCLE', "Color Cycle", "Cycle through colors"),
            ('FLICKER', "Flicker", "Random emission flicker"),
        ]
    )
    
    def execute(self, context):
        scene = context.scene
        props = scene.plexus_props
        start = scene.frame_current
        duration = props.anim_preset_duration
        
        def keyframe(prop_name, value, frame):
            """Set value and insert keyframe"""
            setattr(props, prop_name, value)
            props.keyframe_insert(data_path=prop_name, frame=frame)
        
        def keyframe_color(prop_name, value, frame):
            """Keyframe a color property (all 4 channels)"""
            setattr(props, prop_name, value)
            for i in range(4):
                props.keyframe_insert(data_path=prop_name, frame=frame, index=i)
        
        # Store original values
        orig = {
            'point_emission': props.point_emission,
            'line_emission': props.line_emission,
            'point_scale': props.point_scale,
            'line_thickness': props.line_thickness,
            'global_scale': props.global_scale,
            'max_distance': props.max_distance,
            'connection_probability': props.connection_probability,
            'seed': props.seed,
            'jitter': props.jitter,
            'global_rotation': props.global_rotation,
            'point_color': tuple(props.point_color),
            'line_color': tuple(props.line_color),
        }
        
        if self.preset == 'PULSE':
            keyframe('point_emission', orig['point_emission'], start)
            keyframe('line_emission', orig['line_emission'], start)
            keyframe('point_scale', orig['point_scale'], start)
            
            keyframe('point_emission', orig['point_emission'] * 2.5, start + duration // 2)
            keyframe('line_emission', orig['line_emission'] * 2.0, start + duration // 2)
            keyframe('point_scale', orig['point_scale'] * 1.3, start + duration // 2)
            
            keyframe('point_emission', orig['point_emission'], start + duration)
            keyframe('line_emission', orig['line_emission'], start + duration)
            keyframe('point_scale', orig['point_scale'], start + duration)
        
        elif self.preset == 'GROW':
            keyframe('global_scale', 0.01, start)
            keyframe('max_distance', 0.1, start)
            keyframe('global_scale', orig['global_scale'], start + duration)
            keyframe('max_distance', orig['max_distance'], start + duration)
        
        elif self.preset == 'REVEAL':
            keyframe('max_distance', 0.01, start)
            keyframe('connection_probability', 0.0, start)
            keyframe('max_distance', orig['max_distance'], start + duration)
            keyframe('connection_probability', 1.0, start + duration)
        
        elif self.preset == 'MORPH':
            keyframe('seed', orig['seed'], start)
            keyframe('jitter', 0.0, start)
            keyframe('seed', orig['seed'] + 5, start + duration // 2)
            keyframe('jitter', 0.4, start + duration // 2)
            keyframe('seed', orig['seed'] + 10, start + duration)
            keyframe('jitter', 0.0, start + duration)
        
        elif self.preset == 'SPIN':
            keyframe('global_rotation', 0.0, start)
            keyframe('global_rotation', 6.28318, start + duration)
        
        elif self.preset == 'BREATHE':
            frames = [start, start + duration//4, start + duration//2, start + 3*duration//4, start + duration]
            scales = [1.0, 1.3, 1.0, 1.3, 1.0]
            for f, s in zip(frames, scales):
                keyframe('point_scale', orig['point_scale'] * s, f)
                keyframe('line_thickness', orig['line_thickness'] * s, f)
        
        elif self.preset == 'COLOR_CYCLE':
            colors_p = [(1.0, 0.2, 0.2, 1.0), (0.2, 1.0, 0.2, 1.0), (0.2, 0.2, 1.0, 1.0), (1.0, 0.2, 0.2, 1.0)]
            colors_l = [(0.8, 0.1, 0.1, 1.0), (0.1, 0.8, 0.1, 1.0), (0.1, 0.1, 0.8, 1.0), (0.8, 0.1, 0.1, 1.0)]
            for i, (cp, cl) in enumerate(zip(colors_p, colors_l)):
                f = start + i * (duration // 3)
                keyframe_color('point_color', cp, f)
                keyframe_color('line_color', cl, f)
        
        elif self.preset == 'FLICKER':
            random.seed(42)
            for i in range(0, duration, 4):
                f = start + i
                val = orig['point_emission'] * (0.3 + random.random() * 1.4)
                keyframe('point_emission', val, f)
            keyframe('point_emission', orig['point_emission'], start + duration)
        
        # Enable auto-update for playback
        props.auto_update_on_frame = True
        
        # Return to start frame
        scene.frame_set(start)
        
        self.report({'INFO'}, f"Applied '{self.preset}' animation (frames {start}-{start + duration})")
        return {'FINISHED'}


class PLEXUSPRO_OT_ClearAnimation(Operator):
    """Clear all plexus animation keyframes"""
    bl_idname = "plexuspro.clear_animation"
    bl_label = "Clear Animation"
    bl_description = "Remove all plexus keyframes from the timeline"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        scene = context.scene
        
        if not scene.animation_data or not scene.animation_data.action:
            self.report({'INFO'}, "No animation to clear")
            return {'FINISHED'}
        
        action = scene.animation_data.action
        curves_to_remove = [fc for fc in action.fcurves if 'plexus_props' in fc.data_path]
        
        for fc in curves_to_remove:
            action.fcurves.remove(fc)
        
        self.report({'INFO'}, f"Cleared {len(curves_to_remove)} animation curves")
        return {'FINISHED'}


# ============================================================================
# UI PANELS
# ============================================================================

class PLEXUSPRO_UL_Effectors(UIList):
    """UI list for effectors"""
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        row = layout.row(align=True)
        row.prop(item, "enabled", text="", icon='CHECKBOX_HLT' if item.enabled else 'CHECKBOX_DEHLT')
        row.prop(item, "name", text="", emboss=False)
        if item.object:
            row.label(text="", icon='OBJECT_DATA')


class PLEXUSPRO_UL_Presets(UIList):
    """UI list for presets"""
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname):
        layout.label(text=item.name, icon='PRESET')


class PLEXUSPRO_PT_Main(Panel):
    """Main Plexus Pro panel"""
    bl_label = "Plexus Pro"
    bl_idname = "PLEXUSPRO_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    
    def draw_header(self, context):
        self.layout.label(text="", icon='PARTICLES')
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        # Main controls
        col = layout.column(align=True)
        col.scale_y = 1.3
        
        if not props.effect_object:
            col.operator("plexuspro.create", text="Create Plexus", icon='ADD')
            col.operator("plexuspro.select_plexus", text="Edit Selected", icon='RESTRICT_SELECT_OFF')
        else:
            box = layout.box()
            row = box.row()
            row.alert = True
            row.label(text="● LIVE", icon='REC')
            row.alert = False
            row.label(text=props.effect_object.name)
            
            row = box.row(align=True)
            row.operator("plexuspro.update", text="Refresh", icon='FILE_REFRESH')
            row.operator("plexuspro.duplicate", text="", icon='DUPLICATE')
            row.operator("plexuspro.remove", text="", icon='X')
            
            box.operator("plexuspro.select_plexus", text="Edit Selected", icon='RESTRICT_SELECT_OFF')
        
        # Quick presets
        if props.effect_object:
            layout.separator()
            layout.label(text="Quick Presets:", icon='PRESET')
            grid = layout.grid_flow(columns=3, align=True)
            for p in ['NETWORK', 'CRYSTAL', 'NEON', 'ORGANIC', 'TECH', 'GALAXY']:
                grid.operator("plexuspro.quick_preset", text=p.title()).preset = p
        
        # Statistics
        if props.effect_object and props.show_stats:
            box = layout.box()
            row = box.row()
            row.label(text=f"Points: {props.stat_points}")
            row.label(text=f"Lines: {props.stat_connections}")
            row = box.row()
            row.label(text=f"Tris: {props.stat_triangles}")
            row.label(text=f"Faces: {props.stat_faces}")
        
        layout.prop(props, "show_stats", icon='INFO')


class PLEXUSPRO_PT_Animation(Panel):
    """Animation panel"""
    bl_label = "Animation"
    bl_idname = "PLEXUSPRO_PT_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    
    def draw_header(self, context):
        self.layout.label(text="", icon='ACTION')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        # Playback toggle
        box = layout.box()
        box.prop(props, "auto_update_on_frame", icon='TIME')
        
        layout.separator()
        
        # Animation presets
        layout.label(text="Animation Presets:", icon='PRESET')
        layout.prop(props, "anim_preset_duration")
        
        grid = layout.grid_flow(columns=2, align=True)
        for p in ['PULSE', 'GROW', 'REVEAL', 'MORPH', 'SPIN', 'BREATHE', 'COLOR_CYCLE', 'FLICKER']:
            grid.operator("plexuspro.anim_preset", text=p.replace('_', ' ').title()).preset = p
        
        layout.separator()
        
        # Modifiers
        layout.label(text="Loop Animation:", icon='MOD_TIME')
        row = layout.row(align=True)
        row.operator("plexuspro.add_cycle_modifier", text="Add Cycles", icon='LOOP_FORWARDS')
        row.operator("plexuspro.remove_cycle_modifier", text="", icon='X')
        
        layout.separator()
        
        # NLA
        layout.label(text="NLA Track:", icon='NLA')
        layout.operator("plexuspro.push_to_nla", text="Push to NLA", icon='NLA_PUSHDOWN')
        
        layout.separator()
        layout.operator("plexuspro.clear_animation", text="Clear All Keyframes", icon='TRASH')


class PLEXUSPRO_PT_Source(Panel):
    """Source point generation panel"""
    bl_label = "Source"
    bl_idname = "PLEXUSPRO_PT_source"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_source", text="", icon='LOCKED' if props.lock_source else 'UNLOCKED', emboss=False)
        row.label(text="", icon='OUTLINER_OB_POINTCLOUD')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = not props.lock_source
        
        layout.prop(props, "source_mode", text="Mode")
        
        if props.source_mode in ['MESH', 'SURFACE']:
            layout.prop(props, "source_object", text="Object")
        if props.source_mode == 'COLLECTION':
            layout.prop(props, "source_collection", text="Collection")
        if props.source_mode in ['VOLUME', 'SPHERE', 'SURFACE']:
            layout.prop(props, "point_count")
        if props.source_mode in ['VOLUME', 'SPHERE', 'GRID']:
            layout.prop(props, "volume_size")
        if props.source_mode == 'GRID':
            layout.prop(props, "grid_divisions")
        
        layout.separator()
        layout.prop(props, "seed")
        layout.prop(props, "jitter")


class PLEXUSPRO_PT_Connections(Panel):
    """Connection settings panel"""
    bl_label = "Connections"
    bl_idname = "PLEXUSPRO_PT_connections"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_connections", text="", icon='LOCKED' if props.lock_connections else 'UNLOCKED', emboss=False)
        row.label(text="", icon='OUTLINER_DATA_CURVES')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = not props.lock_connections
        
        layout.prop(props, "connection_mode", text="Mode")
        layout.prop(props, "max_distance")
        layout.prop(props, "min_distance")
        if props.connection_mode in ['NEAREST', 'DELAUNAY']:
            layout.prop(props, "max_connections")
        layout.prop(props, "connection_probability")


class PLEXUSPRO_PT_Points(Panel):
    """Point geometry panel"""
    bl_label = "Points"
    bl_idname = "PLEXUSPRO_PT_points"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_points", text="")
        row.prop(props, "lock_points", text="", icon='LOCKED' if props.lock_points else 'UNLOCKED', emboss=False)
        row.label(text="", icon='MESH_UVSPHERE')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = props.enable_points and not props.lock_points
        
        layout.prop(props, "point_type", text="Shape")
        if props.point_type == 'CUSTOM':
            layout.prop(props, "point_object", text="Object")
        layout.prop(props, "point_subdivisions")
        layout.prop(props, "point_scale")
        layout.prop(props, "point_scale_random")
        layout.prop(props, "point_scale_by_connections")


class PLEXUSPRO_PT_Lines(Panel):
    """Line geometry panel"""
    bl_label = "Lines"
    bl_idname = "PLEXUSPRO_PT_lines"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_lines", text="")
        row.prop(props, "lock_lines", text="", icon='LOCKED' if props.lock_lines else 'UNLOCKED', emboss=False)
        row.label(text="", icon='GP_SELECT_STROKES')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = props.enable_lines and not props.lock_lines
        
        layout.prop(props, "line_type", text="Type")
        layout.prop(props, "line_subdivisions")
        layout.prop(props, "line_thickness")
        layout.prop(props, "line_segments")
        layout.prop(props, "line_taper")


class PLEXUSPRO_PT_Triangles(Panel):
    """Triangle geometry panel"""
    bl_label = "Triangles"
    bl_idname = "PLEXUSPRO_PT_triangles"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_triangles", text="")
        row.prop(props, "lock_triangles", text="", icon='LOCKED' if props.lock_triangles else 'UNLOCKED', emboss=False)
        row.label(text="", icon='MOD_TRIANGULATE')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = props.enable_triangles and not props.lock_triangles
        
        layout.prop(props, "triangle_mode", text="Mode")
        layout.prop(props, "triangle_subdivisions")
        layout.prop(props, "triangle_max_edge")
        layout.prop(props, "triangle_max_area")


class PLEXUSPRO_PT_Transform(Panel):
    """Global transform panel"""
    bl_label = "Global Transform"
    bl_idname = "PLEXUSPRO_PT_transform"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_transform", text="", icon='LOCKED' if props.lock_transform else 'UNLOCKED', emboss=False)
        row.label(text="", icon='OBJECT_ORIGIN')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.enabled = not props.lock_transform
        
        layout.prop(props, "global_scale")
        layout.prop(props, "global_rotation")


class PLEXUSPRO_PT_Layers(Panel):
    """Layers panel"""
    bl_label = "Layers"
    bl_idname = "PLEXUSPRO_PT_layers"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        self.layout.label(text="", icon='RENDERLAYERS')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.prop(props, "layer_count")
        if props.layer_count > 1:
            layout.prop(props, "layer_scale_step")
            layout.prop(props, "layer_connect")


class PLEXUSPRO_PT_PointMaterial(Panel):
    """Point material panel"""
    bl_label = "Point Material"
    bl_idname = "PLEXUSPRO_PT_matpoints"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_point_material", text="", icon='LOCKED' if props.lock_point_material else 'UNLOCKED', emboss=False)
        row.label(text="", icon='MATERIAL')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        if not props.enable_points:
            layout.label(text="Points disabled", icon='INFO')
            return
        
        layout.enabled = not props.lock_point_material
        
        layout.prop(props, "point_color", text="Color")
        layout.prop(props, "point_emission")
        layout.prop(props, "point_metallic")
        layout.prop(props, "point_roughness")


class PLEXUSPRO_PT_LineMaterial(Panel):
    """Line material panel"""
    bl_label = "Line Material"
    bl_idname = "PLEXUSPRO_PT_matlines"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_line_material", text="", icon='LOCKED' if props.lock_line_material else 'UNLOCKED', emboss=False)
        row.label(text="", icon='MATERIAL')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        if not props.enable_lines:
            layout.label(text="Lines disabled", icon='INFO')
            return
        
        layout.enabled = not props.lock_line_material
        
        layout.prop(props, "line_color", text="Color")
        layout.prop(props, "line_emission")
        layout.prop(props, "line_metallic")
        layout.prop(props, "line_roughness")


class PLEXUSPRO_PT_TriangleMaterial(Panel):
    """Triangle material panel"""
    bl_label = "Triangle Material"
    bl_idname = "PLEXUSPRO_PT_mattris"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "lock_triangle_material", text="", icon='LOCKED' if props.lock_triangle_material else 'UNLOCKED', emboss=False)
        row.label(text="", icon='MATERIAL')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        if not props.enable_triangles:
            layout.label(text="Triangles disabled", icon='INFO')
            return
        
        layout.enabled = not props.lock_triangle_material
        
        layout.prop(props, "triangle_color", text="Color")
        layout.prop(props, "triangle_emission")
        layout.prop(props, "triangle_opacity")


class PLEXUSPRO_PT_Effectors(Panel):
    """Effectors panel"""
    bl_label = "Effectors"
    bl_idname = "PLEXUSPRO_PT_effectors"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        self.layout.label(text="", icon='FORCE_FORCE')
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        row = layout.row()
        row.template_list("PLEXUSPRO_UL_Effectors", "", props, "effectors",
                         props, "active_effector_index", rows=3)
        col = row.column(align=True)
        col.operator("plexuspro.add_effector", icon='ADD', text="")
        col.operator("plexuspro.remove_effector", icon='REMOVE', text="")
        
        if props.effectors and props.active_effector_index < len(props.effectors):
            eff = props.effectors[props.active_effector_index]
            box = layout.box()
            box.use_property_split = True
            box.prop(eff, "object")
            box.prop(eff, "effect_type")
            box.prop(eff, "falloff_type")
            box.prop(eff, "radius")
            box.prop(eff, "strength")


class PLEXUSPRO_PT_Presets(Panel):
    """Custom presets panel"""
    bl_label = "Custom Presets"
    bl_idname = "PLEXUSPRO_PT_presets"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        self.layout.label(text="", icon='PRESET')
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        row = layout.row()
        row.template_list("PLEXUSPRO_UL_Presets", "", props, "presets",
                         props, "active_preset_index", rows=3)
        col = row.column(align=True)
        col.operator("plexuspro.load_preset", icon='IMPORT', text="")
        col.operator("plexuspro.delete_preset", icon='REMOVE', text="")
        
        layout.separator()
        layout.use_property_split = True
        layout.prop(props, "preset_name")
        layout.operator("plexuspro.save_preset", icon='ADD', text="Save Current Settings")


class PLEXUSPRO_PT_Shading(Panel):
    """Shading panel"""
    bl_label = "Shading"
    bl_idname = "PLEXUSPRO_PT_shading"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUSPRO_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        self.layout.label(text="", icon='SHADING_RENDERED')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        props = context.scene.plexus_props
        layout.prop(props, "shading_mode", text="Mode")


# ============================================================================
# REGISTRATION
# ============================================================================

classes = (
    PlexusEffectorItem,
    PlexusPresetItem,
    PlexusProperties,
    PLEXUSPRO_OT_Create,
    PLEXUSPRO_OT_Update,
    PLEXUSPRO_OT_Remove,
    PLEXUSPRO_OT_SelectPlexus,
    PLEXUSPRO_OT_Duplicate,
    PLEXUSPRO_OT_AddEffector,
    PLEXUSPRO_OT_RemoveEffector,
    PLEXUSPRO_OT_QuickPreset,
    PLEXUSPRO_OT_SavePreset,
    PLEXUSPRO_OT_LoadPreset,
    PLEXUSPRO_OT_DeletePreset,
    PLEXUSPRO_OT_AddCycleModifier,
    PLEXUSPRO_OT_RemoveCycleModifier,
    PLEXUSPRO_OT_PushToNLA,
    PLEXUSPRO_OT_AnimPreset,
    PLEXUSPRO_OT_ClearAnimation,
    PLEXUSPRO_UL_Effectors,
    PLEXUSPRO_UL_Presets,
    PLEXUSPRO_PT_Main,
    PLEXUSPRO_PT_Animation,
    PLEXUSPRO_PT_Source,
    PLEXUSPRO_PT_Connections,
    PLEXUSPRO_PT_Points,
    PLEXUSPRO_PT_Lines,
    PLEXUSPRO_PT_Triangles,
    PLEXUSPRO_PT_Transform,
    PLEXUSPRO_PT_Layers,
    PLEXUSPRO_PT_PointMaterial,
    PLEXUSPRO_PT_LineMaterial,
    PLEXUSPRO_PT_TriangleMaterial,
    PLEXUSPRO_PT_Effectors,
    PLEXUSPRO_PT_Presets,
    PLEXUSPRO_PT_Shading,
)


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    bpy.types.Scene.plexus_props = PointerProperty(type=PlexusProperties)
    
    # Register handlers
    if frame_change_handler not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(frame_change_handler)
    if load_handler not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(load_handler)
    
    print(f"{ADDON_NAME} v{VERSION} registered successfully")


def unregister():
    # Remove handlers
    if frame_change_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(frame_change_handler)
    if load_handler in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(load_handler)
    
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    del bpy.types.Scene.plexus_props
    
    print(f"{ADDON_NAME} unregistered")


if __name__ == "__main__":
    register()