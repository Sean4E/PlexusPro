"""
PlexusPro UI Panels
===================
N-Panel interface for Blender.
"""

import bpy
from bpy.types import Panel


class PLEXUS_PT_Main(Panel):
    """Main Plexus Pro panel"""
    bl_label = "Plexus Pro"
    bl_idname = "PLEXUS_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"

    def draw_header(self, context):
        self.layout.label(text="", icon='PARTICLES')

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props

        # Generate button
        col = layout.column(align=True)
        col.scale_y = 1.4
        col.operator("plexus.generate", text="Generate Plexus", icon='ADD')

        # Status indicator
        if "Plexus" in bpy.data.collections:
            box = layout.box()
            row = box.row()
            row.label(text="● LIVE", icon='REC')
            row.label(text="Realtime Updates")

            # Stats
            if props.show_stats:
                col = box.column(align=True)
                col.label(text=f"Points: {props.stat_points}")
                col.label(text=f"Connections: {props.stat_connections}")
                col.label(text=f"Triangles: {props.stat_triangles}")


class PLEXUS_PT_Source(Panel):
    """Source settings panel"""
    bl_label = "Source"
    bl_idname = "PLEXUS_PT_source"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='OUTLINER_OB_POINTCLOUD')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props

        layout.prop(props, "shape")
        layout.prop(props, "distribution")
        layout.prop(props, "point_count")
        layout.prop(props, "size")
        layout.prop(props, "seed")

        # Mesh source options
        if props.shape == 'MESH':
            layout.prop(props, "source_object")
        elif props.shape == 'COLLECTION':
            layout.prop(props, "source_collection")


class PLEXUS_PT_Connections(Panel):
    """Connection settings panel"""
    bl_label = "Connections"
    bl_idname = "PLEXUS_PT_connections"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='OUTLINER_DATA_CURVES')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props

        layout.prop(props, "connection_mode")
        layout.prop(props, "max_distance")
        layout.prop(props, "min_distance")

        if props.connection_mode == 'NEAREST':
            layout.prop(props, "nearest_count")

        layout.prop(props, "probability")
        layout.prop(props, "max_per_point")


class PLEXUS_PT_Points(Panel):
    """Point geometry settings"""
    bl_label = "Points"
    bl_idname = "PLEXUS_PT_points"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"

    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_points", text="")
        row.label(text="", icon='MESH_UVSPHERE')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        layout.enabled = props.enable_points

        layout.prop(props, "point_type")
        layout.prop(props, "point_size")
        layout.separator()
        layout.prop(props, "point_color")
        layout.prop(props, "point_emission")


class PLEXUS_PT_Lines(Panel):
    """Line geometry settings"""
    bl_label = "Lines"
    bl_idname = "PLEXUS_PT_lines"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"

    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_lines", text="")
        row.label(text="", icon='GP_SELECT_STROKES')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        layout.enabled = props.enable_lines

        layout.prop(props, "line_type")
        layout.prop(props, "line_thickness")
        layout.separator()
        layout.prop(props, "line_color")
        layout.prop(props, "line_emission")
        layout.prop(props, "line_opacity")


class PLEXUS_PT_Triangles(Panel):
    """Triangle face settings"""
    bl_label = "Triangles"
    bl_idname = "PLEXUS_PT_triangles"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_triangles", text="")
        row.label(text="", icon='MESH_DATA')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        layout.enabled = props.enable_triangles

        layout.prop(props, "triangle_max_edge")
        layout.prop(props, "triangle_max_area")
        layout.separator()
        layout.prop(props, "triangle_color")
        layout.prop(props, "triangle_emission")
        layout.prop(props, "triangle_opacity")


class PLEXUS_PT_Effectors(Panel):
    """Effector settings"""
    bl_label = "Effectors"
    bl_idname = "PLEXUS_PT_effectors"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='FORCE_FORCE')

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props

        row = layout.row()
        row.template_list(
            "UI_UL_list", "effectors",
            props, "effectors",
            props, "active_effector_index",
            rows=3
        )

        col = row.column(align=True)
        col.operator("plexus.add_effector", icon='ADD', text="")
        col.operator("plexus.remove_effector", icon='REMOVE', text="")

        if props.effectors and 0 <= props.active_effector_index < len(props.effectors):
            eff = props.effectors[props.active_effector_index]

            box = layout.box()
            box.prop(eff, "enabled")
            box.prop(eff, "object")
            box.prop(eff, "effect_type")
            box.prop(eff, "falloff_type")
            box.prop(eff, "radius")
            box.prop(eff, "strength")


class PLEXUS_PT_Morph(Panel):
    """Morphing settings"""
    bl_label = "Morphing"
    bl_idname = "PLEXUS_PT_morph"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        props = context.scene.plexus_props
        row = self.layout.row(align=True)
        row.prop(props, "enable_morph", text="")
        row.label(text="", icon='MOD_SIMPLEDEFORM')

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        layout.enabled = props.enable_morph

        layout.prop(props, "morph_from")
        layout.prop(props, "morph_to")
        layout.prop(props, "morph_progress", slider=True)
        layout.prop(props, "morph_easing")

        layout.separator()

        box = layout.box()
        box.label(text="Auto Animation", icon='TIME')
        row = box.row(align=True)
        row.prop(props, "morph_auto", toggle=True)
        row.prop(props, "morph_pingpong", toggle=True)
        box.prop(props, "morph_duration")

        layout.separator()

        box = layout.box()
        box.label(text="Custom Shapes", icon='SCULPTMODE_HLT')
        row = box.row(align=True)
        row.operator("plexus.capture_start", text="Capture Start", icon='IMPORT')
        row.operator("plexus.capture_end", text="Capture End", icon='EXPORT')


class PLEXUS_PT_Edit(Panel):
    """Interactive editing panel"""
    bl_label = "Edit Points"
    bl_idname = "PLEXUS_PT_edit"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"

    def draw_header(self, context):
        self.layout.label(text="", icon='EDITMODE_HLT')

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props

        # Info box
        box = layout.box()
        col = box.column(align=True)
        col.label(text="Interactive Editing", icon='INFO')
        col.label(text="• Click to select points")
        col.label(text="• Press G to grab/move")
        col.label(text="• Lines stay connected")
        col.label(text="• ESC to exit")

        layout.separator()

        row = layout.row(align=True)
        row.scale_y = 1.3
        if props.edit_mode:
            row.operator("plexus.edit_points", text="● Editing", icon='RADIOBUT_ON', depress=True)
        else:
            row.operator("plexus.edit_points", text="Enter Edit Mode", icon='EDITMODE_HLT')

        if props.selected_point >= 0:
            box = layout.box()
            box.label(text=f"Selected: Point {props.selected_point}", icon='VERTEXSEL')

        layout.separator()
        layout.operator("plexus.reset_points", text="Reset All Points", icon='LOOP_BACK')


class PLEXUS_PT_WebSync(Panel):
    """Web synchronization panel"""
    bl_label = "Web Sync"
    bl_idname = "PLEXUS_PT_websync"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='URL')

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props

        from ..sync import get_server
        server = get_server()

        box = layout.box()
        if server.is_running:
            row = box.row()
            row.alert = True
            row.label(text="● CONNECTED", icon='LINKED')
            box.label(text=f"Port: {server.port} | Clients: {server.client_count}")
        else:
            box.label(text="○ Disconnected", icon='UNLINKED')

        layout.prop(props, "ws_port")
        layout.prop(props, "ws_auto_sync")

        row = layout.row(align=True)
        if server.is_running:
            row.operator("plexus.stop_server", text="Stop", icon='PAUSE')
        else:
            row.operator("plexus.start_server", text="Start", icon='PLAY')


class PLEXUS_PT_Presets(Panel):
    """Presets panel"""
    bl_label = "Presets"
    bl_idname = "PLEXUS_PT_presets"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}

    def draw_header(self, context):
        self.layout.label(text="", icon='PRESET')

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props

        row = layout.row()
        row.template_list(
            "UI_UL_list", "presets",
            props, "presets",
            props, "active_preset_index",
            rows=3
        )

        col = row.column(align=True)
        col.operator("plexus.load_preset", icon='IMPORT', text="")
        col.operator("plexus.delete_preset", icon='REMOVE', text="")

        layout.separator()

        layout.prop(props, "preset_name")
        layout.operator("plexus.save_preset", text="Save Preset", icon='ADD')
