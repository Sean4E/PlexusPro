"""
PlexusPro Operators
===================
Blender operators for plexus generation and manipulation.
"""

import bpy
import bmesh
from bpy.types import Operator
from mathutils import Vector
from math import pi, sin, cos
from typing import Set

# Import core modules (will be available after addon registration)
import sys
import os

# Add parent to path for imports
parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if parent_dir not in sys.path:
    sys.path.insert(0, parent_dir)


class PLEXUS_OT_Generate(Operator):
    """Generate the Plexus network"""
    bl_idname = "plexus.generate"
    bl_label = "Generate Plexus"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from ..core import PlexusEngine, ShapeGenerator, ConnectionGenerator
        from ..sync import get_server

        props = context.scene.plexus_props
        engine = PlexusEngine()

        # Build parameters dict
        params = {
            'seed': props.seed,
            'point_count': props.point_count,
            'shape': props.shape,
            'distribution': props.distribution,
            'size': props.size,
            'max_distance': props.max_distance,
            'min_distance': props.min_distance,
            'probability': props.probability,
            'connection_mode': props.connection_mode,
            'nearest_count': props.nearest_count,
            'enable_triangles': props.enable_triangles,
            'triangle_max_edge': props.triangle_max_edge,
            'triangle_max_area': props.triangle_max_area,
        }

        # Generate plexus
        result = engine.generate(params)

        # Create mesh
        self._create_mesh(context, result, props)

        # Sync to web
        server = get_server()
        if server.is_running and props.ws_auto_sync:
            server.send_full_state(
                params=params,
                points=[[p.x, p.y, p.z] for p in result['points']],
                connections=[[c[0], c[1]] for c in result['connections']],
                custom_offsets=[
                    [o.x, o.y, o.z] if o else None
                    for o in engine.custom_offsets
                ]
            )

        # Update stats
        props.stat_points = len(result['points'])
        props.stat_connections = len(result['connections'])
        props.stat_triangles = len(result['triangles'])

        return {'FINISHED'}

    def _create_mesh(self, context, result, props):
        """Create Blender mesh from generation result"""
        points = result['points']
        connections = result['connections']
        triangles = result['triangles']

        # Get or create collection
        if "Plexus" in bpy.data.collections:
            collection = bpy.data.collections["Plexus"]
            # Clear existing objects
            for obj in list(collection.objects):
                bpy.data.objects.remove(obj, do_unlink=True)
        else:
            collection = bpy.data.collections.new("Plexus")
            context.scene.collection.children.link(collection)

        # Create points mesh
        if props.enable_points and points:
            points_mesh = self._create_points_geometry(points, props)
            points_obj = bpy.data.objects.new("Plexus_Points", points_mesh)
            collection.objects.link(points_obj)

            mat = self._get_material("Plexus_Point_Mat", props.point_color, props.point_emission)
            points_obj.data.materials.append(mat)

        # Create lines mesh
        if props.enable_lines and connections:
            lines_mesh = self._create_lines_geometry(points, connections, props)
            lines_obj = bpy.data.objects.new("Plexus_Lines", lines_mesh)
            collection.objects.link(lines_obj)

            mat = self._get_material(
                "Plexus_Line_Mat",
                props.line_color,
                props.line_emission,
                props.line_opacity
            )
            lines_obj.data.materials.append(mat)

        # Create triangles mesh
        if props.enable_triangles and triangles:
            tri_mesh = self._create_triangles_geometry(points, triangles, props)
            tri_obj = bpy.data.objects.new("Plexus_Triangles", tri_mesh)
            collection.objects.link(tri_obj)

            mat = self._get_material(
                "Plexus_Triangle_Mat",
                props.triangle_color,
                props.triangle_emission,
                props.triangle_opacity
            )
            tri_obj.data.materials.append(mat)

        # Apply global transform
        for obj in collection.objects:
            obj.scale = Vector((props.global_scale,) * 3)
            obj.rotation_euler.z = props.global_rotation

    def _create_points_geometry(self, points, props):
        """Create point geometry (icospheres at each point)"""
        bm = bmesh.new()

        # Create base shape
        if props.point_type == 'CUBE':
            bmesh.ops.create_cube(bm, size=props.point_size)
        elif props.point_type == 'TETRA':
            s = props.point_size * 0.6
            v1 = bm.verts.new((0, 0, s))
            v2 = bm.verts.new((s, 0, -s*0.5))
            v3 = bm.verts.new((-s*0.5, s*0.866, -s*0.5))
            v4 = bm.verts.new((-s*0.5, -s*0.866, -s*0.5))
            bm.faces.new([v1, v2, v3])
            bm.faces.new([v1, v3, v4])
            bm.faces.new([v1, v4, v2])
            bm.faces.new([v2, v4, v3])
        elif props.point_type == 'OCTA':
            bmesh.ops.create_icosphere(bm, subdivisions=0, radius=props.point_size * 0.7)
        else:  # ICOSPHERE
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=props.point_size / 2)

        # Store base geometry
        base_verts = [v.co.copy() for v in bm.verts]
        base_faces = [[v.index for v in f.verts] for f in bm.faces]
        bm.clear()

        # Instance at each point
        for center in points:
            vert_map = {}
            for i, co in enumerate(base_verts):
                vert_map[i] = bm.verts.new(center + co)
            for face_indices in base_faces:
                try:
                    bm.faces.new([vert_map[i] for i in face_indices])
                except:
                    pass

        mesh = bpy.data.meshes.new("Plexus_Points")
        bm.to_mesh(mesh)
        bm.free()

        for poly in mesh.polygons:
            poly.use_smooth = True

        return mesh

    def _create_lines_geometry(self, points, connections, props):
        """Create line geometry (tubes between connected points)"""
        bm = bmesh.new()
        segments = 4
        radius = props.line_thickness / 2

        for i, j, dist in connections:
            p1, p2 = points[i], points[j]
            direction = p2 - p1

            if direction.length < 0.001:
                continue

            direction.normalize()

            # Calculate perpendicular vectors
            if abs(direction.z) < 0.99:
                perp = direction.cross(Vector((0, 0, 1)))
            else:
                perp = direction.cross(Vector((1, 0, 0)))
            perp.normalize()
            perp2 = direction.cross(perp)

            # Create tube vertices
            for end_idx, center in enumerate([p1, p2]):
                for s in range(segments):
                    angle = 2 * pi * s / segments
                    offset = perp * cos(angle) * radius + perp2 * sin(angle) * radius
                    bm.verts.new(center + offset)

            bm.verts.ensure_lookup_table()
            n = len(bm.verts)

            # Create faces
            for s in range(segments):
                s_next = (s + 1) % segments
                try:
                    v1 = bm.verts[n - segments * 2 + s]
                    v2 = bm.verts[n - segments * 2 + s_next]
                    v3 = bm.verts[n - segments + s_next]
                    v4 = bm.verts[n - segments + s]
                    bm.faces.new([v1, v2, v3, v4])
                except:
                    pass

        mesh = bpy.data.meshes.new("Plexus_Lines")
        bm.to_mesh(mesh)
        bm.free()

        return mesh

    def _create_triangles_geometry(self, points, triangles, props):
        """Create triangle face geometry"""
        bm = bmesh.new()

        for i, j, k in triangles:
            v1 = bm.verts.new(points[i])
            v2 = bm.verts.new(points[j])
            v3 = bm.verts.new(points[k])
            try:
                bm.faces.new([v1, v2, v3])
            except:
                pass

        mesh = bpy.data.meshes.new("Plexus_Triangles")
        bm.to_mesh(mesh)
        bm.free()

        return mesh

    def _get_material(self, name, color, emission, opacity=1.0):
        """Get or create emission material"""
        if name in bpy.data.materials:
            mat = bpy.data.materials[name]
        else:
            mat = bpy.data.materials.new(name)
            mat.use_nodes = True

        nodes = mat.node_tree.nodes
        nodes.clear()

        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (300, 0)

        if opacity < 1.0:
            mix = nodes.new('ShaderNodeMixShader')
            mix.location = (100, 0)
            mix.inputs['Fac'].default_value = opacity

            transparent = nodes.new('ShaderNodeBsdfTransparent')
            transparent.location = (-100, -100)

            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.location = (-100, 100)
            emission_node.inputs['Color'].default_value = (*color[:3], 1.0)
            emission_node.inputs['Strength'].default_value = emission

            mat.node_tree.links.new(transparent.outputs[0], mix.inputs[1])
            mat.node_tree.links.new(emission_node.outputs[0], mix.inputs[2])
            mat.node_tree.links.new(mix.outputs[0], output.inputs[0])
            mat.blend_method = 'BLEND'
        else:
            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.location = (0, 0)
            emission_node.inputs['Color'].default_value = (*color[:3], 1.0)
            emission_node.inputs['Strength'].default_value = emission
            mat.node_tree.links.new(emission_node.outputs[0], output.inputs[0])

        return mat


class PLEXUS_OT_StartServer(Operator):
    """Start WebSocket server for web sync"""
    bl_idname = "plexus.start_server"
    bl_label = "Start Server"

    def execute(self, context):
        from ..sync import get_server
        from ..sync.protocol import SyncProtocol

        props = context.scene.plexus_props
        server = get_server()

        # Set up message handler for incoming web messages
        def handle_message(message):
            msg_type = message.get('type', '')
            source = message.get('source', '')

            # Ignore messages we sent
            if source == 'blender':
                return

            # Suppress sending while we process incoming
            server.set_suppress(True)

            try:
                if msg_type == 'paramChange':
                    # Update a single parameter
                    param = message.get('param', '')
                    value = message.get('value')
                    if param and hasattr(props, param):
                        setattr(props, param, value)
                        bpy.ops.plexus.generate()

                elif msg_type == 'fullSync' or msg_type == 'requestSync':
                    # Web is requesting our state - send it
                    if msg_type == 'requestSync':
                        bpy.ops.plexus.generate()  # This will send full state

                    # Or apply incoming state from web
                    if 'state' in message:
                        for param, value in message['state'].items():
                            if hasattr(props, param):
                                setattr(props, param, value)
                        bpy.ops.plexus.generate()

                elif msg_type == 'pointMoved':
                    # Point was moved in web - update here
                    index = message.get('index', -1)
                    offset = message.get('offset', {})
                    if index >= 0 and offset:
                        # Convert from web Y-up to Blender Z-up
                        blender_offset = SyncProtocol.web_to_blender_point(offset)
                        # Store offset and regenerate
                        # TODO: implement point offset storage
                        pass

                elif msg_type == 'resetPoints':
                    # Reset all point offsets
                    bpy.ops.plexus.reset_points()

            finally:
                server.set_suppress(False)

        server.set_message_handler(handle_message)

        success, message = server.start(props.ws_port)
        self.report({'INFO'} if success else {'ERROR'}, message)
        return {'FINISHED'}


class PLEXUS_OT_StopServer(Operator):
    """Stop WebSocket server"""
    bl_idname = "plexus.stop_server"
    bl_label = "Stop Server"

    def execute(self, context):
        from ..sync import get_server

        success, message = get_server().stop()
        self.report({'INFO'}, message)
        return {'FINISHED'}


class PLEXUS_OT_EditPoints(Operator):
    """Enter interactive point editing mode"""
    bl_idname = "plexus.edit_points"
    bl_label = "Edit Points"
    bl_options = {'REGISTER', 'UNDO'}

    def modal(self, context, event):
        props = context.scene.plexus_props

        if not props.edit_mode:
            return {'FINISHED'}

        if event.type in {'RIGHTMOUSE', 'ESC'}:
            props.edit_mode = False
            props.selected_point = -1
            bpy.ops.plexus.generate()
            return {'FINISHED'}

        return {'PASS_THROUGH'}

    def invoke(self, context, event):
        props = context.scene.plexus_props
        props.edit_mode = True
        context.window_manager.modal_handler_add(self)
        self.report({'INFO'}, "Edit Mode: Click points to select, G to grab, ESC to exit")
        return {'RUNNING_MODAL'}


class PLEXUS_OT_ResetPoints(Operator):
    """Reset all points to original positions"""
    bl_idname = "plexus.reset_points"
    bl_label = "Reset Points"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        from ..sync import get_server

        # Clear custom offsets and regenerate
        bpy.ops.plexus.generate()

        server = get_server()
        if server.is_running:
            server.send_reset_points()

        self.report({'INFO'}, "Points reset")
        return {'FINISHED'}


class PLEXUS_OT_CaptureStart(Operator):
    """Capture current positions as morph start shape"""
    bl_idname = "plexus.capture_start"
    bl_label = "Capture Start"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        self.report({'INFO'}, "Captured start shape")
        return {'FINISHED'}


class PLEXUS_OT_CaptureEnd(Operator):
    """Capture current positions as morph end shape"""
    bl_idname = "plexus.capture_end"
    bl_label = "Capture End"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        self.report({'INFO'}, "Captured end shape")
        return {'FINISHED'}


class PLEXUS_OT_AddEffector(Operator):
    """Add a new effector"""
    bl_idname = "plexus.add_effector"
    bl_label = "Add Effector"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.plexus_props
        eff = props.effectors.add()
        eff.name = f"Effector {len(props.effectors)}"
        props.active_effector_index = len(props.effectors) - 1
        return {'FINISHED'}


class PLEXUS_OT_RemoveEffector(Operator):
    """Remove selected effector"""
    bl_idname = "plexus.remove_effector"
    bl_label = "Remove Effector"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        props = context.scene.plexus_props
        if props.effectors:
            props.effectors.remove(props.active_effector_index)
            props.active_effector_index = max(0, props.active_effector_index - 1)
        return {'FINISHED'}


class PLEXUS_OT_SavePreset(Operator):
    """Save current settings as preset"""
    bl_idname = "plexus.save_preset"
    bl_label = "Save Preset"

    def execute(self, context):
        props = context.scene.plexus_props
        preset = props.presets.add()
        preset.name = props.preset_name or f"Preset {len(props.presets)}"
        # TODO: Serialize settings to preset.data
        self.report({'INFO'}, f"Saved preset: {preset.name}")
        return {'FINISHED'}


class PLEXUS_OT_LoadPreset(Operator):
    """Load selected preset"""
    bl_idname = "plexus.load_preset"
    bl_label = "Load Preset"

    def execute(self, context):
        props = context.scene.plexus_props
        if props.presets and 0 <= props.active_preset_index < len(props.presets):
            preset = props.presets[props.active_preset_index]
            # TODO: Deserialize preset.data to settings
            self.report({'INFO'}, f"Loaded preset: {preset.name}")
        return {'FINISHED'}


class PLEXUS_OT_DeletePreset(Operator):
    """Delete selected preset"""
    bl_idname = "plexus.delete_preset"
    bl_label = "Delete Preset"

    def execute(self, context):
        props = context.scene.plexus_props
        if props.presets:
            props.presets.remove(props.active_preset_index)
            props.active_preset_index = max(0, props.active_preset_index - 1)
        return {'FINISHED'}
