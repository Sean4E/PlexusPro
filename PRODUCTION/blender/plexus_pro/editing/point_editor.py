"""
PlexusPro Point Editor
======================
Interactive point editing with visual feedback.
"""

import bpy
from mathutils import Vector
from bpy_extras import view3d_utils
from typing import List, Optional, Tuple


class PointEditor:
    """
    Handles interactive point editing in Blender.

    Features:
    - Click to select points
    - Visual selection indicator
    - Drag to move points
    - Lines stay connected
    - Undo/reset support
    """

    def __init__(self):
        self.selected_index: int = -1
        self.original_positions: List[Vector] = []
        self.custom_offsets: List[Optional[Vector]] = []
        self.is_dragging: bool = False
        self._highlight_obj: Optional[bpy.types.Object] = None

    def raycast_point(
        self,
        context,
        mouse_pos: Tuple[int, int],
        points: List[Vector],
        threshold: float = 30.0
    ) -> int:
        """
        Find point under mouse cursor.

        Args:
            context: Blender context
            mouse_pos: (x, y) mouse position in region
            points: List of point positions
            threshold: Screen space pixel threshold

        Returns:
            Point index or -1 if none found
        """
        region = context.region
        rv3d = context.region_data

        closest_idx = -1
        closest_dist = threshold

        for i, point in enumerate(points):
            # Project 3D point to 2D screen
            screen_pos = view3d_utils.location_3d_to_region_2d(region, rv3d, point)
            if screen_pos:
                dist = (
                    Vector((mouse_pos[0], mouse_pos[1])) -
                    Vector((screen_pos[0], screen_pos[1]))
                ).length

                if dist < closest_dist:
                    closest_dist = dist
                    closest_idx = i

        return closest_idx

    def select_point(self, index: int, points: List[Vector]):
        """
        Select a point for editing.

        Args:
            index: Point index (-1 to deselect)
            points: Current point positions
        """
        self.selected_index = index

        if index >= 0 and index < len(points):
            self._update_highlight(points[index])
        else:
            self._hide_highlight()

    def move_point(
        self,
        context,
        mouse_pos: Tuple[int, int],
        points: List[Vector]
    ) -> Optional[Vector]:
        """
        Move selected point based on mouse position.

        Args:
            context: Blender context
            mouse_pos: Current mouse position
            points: Current point positions

        Returns:
            New position offset or None
        """
        if self.selected_index < 0 or self.selected_index >= len(points):
            return None

        region = context.region
        rv3d = context.region_data

        # Get ray from mouse
        ray_origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, mouse_pos)
        ray_direction = view3d_utils.region_2d_to_vector_3d(region, rv3d, mouse_pos)

        # Get original position
        if self.selected_index < len(self.original_positions):
            original = self.original_positions[self.selected_index]
        else:
            original = points[self.selected_index]

        # Project to plane perpendicular to view
        view_dir = rv3d.view_rotation @ Vector((0, 0, -1))

        denom = view_dir.dot(ray_direction)
        if abs(denom) < 0.0001:
            return None

        t = view_dir.dot(original - ray_origin) / denom
        new_pos = ray_origin + ray_direction * t

        # Calculate offset from original
        offset = new_pos - original

        # Store offset
        self.set_offset(self.selected_index, offset)

        # Update highlight
        self._update_highlight(new_pos)

        return offset

    def set_offset(self, index: int, offset: Vector):
        """Store custom offset for a point"""
        while len(self.custom_offsets) <= index:
            self.custom_offsets.append(None)
        self.custom_offsets[index] = offset.copy()

    def get_offset(self, index: int) -> Optional[Vector]:
        """Get custom offset for a point"""
        if 0 <= index < len(self.custom_offsets):
            return self.custom_offsets[index]
        return None

    def clear_offsets(self):
        """Clear all custom offsets"""
        self.custom_offsets.clear()

    def reset_point(self, index: int):
        """Reset a single point to original position"""
        if 0 <= index < len(self.custom_offsets):
            self.custom_offsets[index] = None

    def store_original_positions(self, points: List[Vector]):
        """Store original positions for reset"""
        self.original_positions = [p.copy() for p in points]

    def apply_offsets(self, points: List[Vector]) -> List[Vector]:
        """Apply custom offsets to point list"""
        result = []
        for i, p in enumerate(points):
            if i < len(self.custom_offsets) and self.custom_offsets[i] is not None:
                result.append(p + self.custom_offsets[i])
            else:
                result.append(p.copy())
        return result

    def _update_highlight(self, position: Vector):
        """Update selection highlight position"""
        if "Plexus" not in bpy.data.collections:
            return

        collection = bpy.data.collections["Plexus"]

        # Create or get highlight object
        if "Plexus_Selection" not in bpy.data.objects:
            # Create highlight mesh
            import bmesh
            bm = bmesh.new()
            bmesh.ops.create_icosphere(bm, subdivisions=2, radius=0.12)
            mesh = bpy.data.meshes.new("Plexus_Selection")
            bm.to_mesh(mesh)
            bm.free()

            obj = bpy.data.objects.new("Plexus_Selection", mesh)
            collection.objects.link(obj)

            # Create yellow emission material
            mat = bpy.data.materials.new("Plexus_Selection_Mat")
            mat.use_nodes = True
            nodes = mat.node_tree.nodes
            nodes.clear()

            output = nodes.new('ShaderNodeOutputMaterial')
            emission = nodes.new('ShaderNodeEmission')
            emission.inputs['Color'].default_value = (1.0, 1.0, 0.0, 1.0)
            emission.inputs['Strength'].default_value = 3.0
            mat.node_tree.links.new(emission.outputs[0], output.inputs[0])
            mat.blend_method = 'BLEND'

            obj.data.materials.append(mat)
            self._highlight_obj = obj
        else:
            self._highlight_obj = bpy.data.objects["Plexus_Selection"]

        # Update position and visibility
        self._highlight_obj.location = position
        self._highlight_obj.hide_viewport = False

    def _hide_highlight(self):
        """Hide selection highlight"""
        if self._highlight_obj:
            self._highlight_obj.hide_viewport = True
        elif "Plexus_Selection" in bpy.data.objects:
            bpy.data.objects["Plexus_Selection"].hide_viewport = True

    def cleanup(self):
        """Clean up highlight object"""
        self._hide_highlight()
        self.selected_index = -1
        self.is_dragging = False


# Global instance
_editor_instance: Optional[PointEditor] = None


def get_editor() -> PointEditor:
    """Get singleton PointEditor instance"""
    global _editor_instance
    if _editor_instance is None:
        _editor_instance = PointEditor()
    return _editor_instance
