"""
PlexusPro Core Engine
=====================
Deterministic plexus generation that matches web version exactly.

The SeededRandom class uses a Linear Congruential Generator (LCG)
with the same constants as the JavaScript version to ensure
identical point positions across platforms.
"""

from mathutils import Vector
from math import pi, sin, cos, acos, sqrt
from typing import List, Tuple, Optional, Dict, Any


class SeededRandom:
    """
    Linear Congruential Generator matching web version exactly.

    Formula: s = (s * 9301 + 49297) % 233280

    This MUST match the JavaScript implementation:
    ```javascript
    class SeededRandom {
        constructor(seed) { this.s = seed; }
        next() {
            this.s = (this.s * 9301 + 49297) % 233280;
            return this.s / 233280;
        }
    }
    ```
    """

    def __init__(self, seed: int):
        self.s = seed

    def next(self) -> float:
        """Generate next random value in [0, 1)"""
        self.s = (self.s * 9301 + 49297) % 233280
        return self.s / 233280

    def __call__(self) -> float:
        return self.next()

    def reset(self, seed: int):
        """Reset to a new seed"""
        self.s = seed


class PlexusEngine:
    """
    Main plexus generation engine.

    Generates points, connections, and triangles based on parameters.
    All generation is deterministic - same params = same result.
    """

    def __init__(self):
        self.points: List[Vector] = []
        self.connections: List[Tuple[int, int, float]] = []
        self.triangles: List[Tuple[int, int, int]] = []
        self.custom_offsets: List[Optional[Vector]] = []
        self._original_points: List[Vector] = []

    def generate(self, params: Dict[str, Any]) -> Dict[str, Any]:
        """
        Generate a complete plexus from parameters.

        Args:
            params: Dictionary containing:
                - seed: int
                - point_count: int
                - shape: str ('cube', 'sphere', 'grid', 'torus', 'cylinder', 'helix')
                - distribution: str ('random', 'uniform', 'surface')
                - size: float
                - max_distance: float
                - min_distance: float
                - probability: float (0-1)
                - connection_mode: str ('distance', 'nearest')
                - nearest_count: int
                - effectors: list of effector dicts

        Returns:
            Dict with 'points', 'connections', 'triangles'
        """
        from .shapes import ShapeGenerator
        from .connections import ConnectionGenerator
        from .effectors import EffectorSystem

        # Extract parameters with defaults
        seed = params.get('seed', 0)
        point_count = params.get('point_count', 50)
        shape = params.get('shape', 'sphere')
        distribution = params.get('distribution', 'random')
        size = params.get('size', 5.0)

        # Generate base points
        shape_gen = ShapeGenerator(seed)
        self._original_points = shape_gen.generate(
            shape=shape,
            count=point_count,
            size=size,
            distribution=distribution
        )

        # Apply custom offsets (from user editing)
        self.points = self._apply_offsets(self._original_points)

        # Apply effectors
        effectors = params.get('effectors', [])
        if effectors:
            effector_system = EffectorSystem(effectors)
            self.points = effector_system.apply_to_points(self.points)

        # Generate connections
        conn_gen = ConnectionGenerator(seed + 1000)
        self.connections = conn_gen.generate(
            points=self.points,
            mode=params.get('connection_mode', 'distance'),
            max_distance=params.get('max_distance', 2.0),
            min_distance=params.get('min_distance', 0.0),
            probability=params.get('probability', 1.0),
            nearest_count=params.get('nearest_count', 3),
            effectors=effectors
        )

        # Generate triangles if enabled
        if params.get('enable_triangles', False):
            self.triangles = self._generate_triangles(
                max_edge=params.get('triangle_max_edge', 2.5),
                max_area=params.get('triangle_max_area', 3.0)
            )
        else:
            self.triangles = []

        return {
            'points': self.points,
            'connections': self.connections,
            'triangles': self.triangles
        }

    def _apply_offsets(self, points: List[Vector]) -> List[Vector]:
        """Apply custom offsets to points"""
        result = []
        for i, p in enumerate(points):
            if i < len(self.custom_offsets) and self.custom_offsets[i] is not None:
                result.append(p + self.custom_offsets[i])
            else:
                result.append(p.copy())
        return result

    def set_point_offset(self, index: int, offset: Vector):
        """Set custom offset for a point"""
        while len(self.custom_offsets) <= index:
            self.custom_offsets.append(None)
        self.custom_offsets[index] = offset.copy()

    def clear_offsets(self):
        """Clear all custom offsets"""
        self.custom_offsets.clear()

    def get_original_point(self, index: int) -> Optional[Vector]:
        """Get original (non-offset) position of a point"""
        if 0 <= index < len(self._original_points):
            return self._original_points[index].copy()
        return None

    def _generate_triangles(self, max_edge: float, max_area: float) -> List[Tuple[int, int, int]]:
        """Generate triangles from mutually connected triplets"""
        n = len(self.points)

        # Build adjacency
        adj = {i: set() for i in range(n)}
        for i, j, dist in self.connections:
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

                    p1, p2, p3 = self.points[i], self.points[j], self.points[k]

                    # Check edge lengths
                    edges = [
                        (p1 - p2).length,
                        (p2 - p3).length,
                        (p3 - p1).length
                    ]
                    if max(edges) > max_edge:
                        continue

                    # Check area
                    area = (p2 - p1).cross(p3 - p1).length / 2
                    if area > max_area or area < 0.0001:
                        continue

                    tri = tuple(sorted([i, j, k]))
                    if tri not in found:
                        found.add(tri)
                        triangles.append((i, j, k))

        return triangles

    def to_dict(self) -> Dict[str, Any]:
        """Export state to dictionary for sync"""
        return {
            'points': [[p.x, p.y, p.z] for p in self.points],
            'connections': [[c[0], c[1]] for c in self.connections],
            'triangles': list(self.triangles),
            'customOffsets': [
                [o.x, o.y, o.z] if o else None
                for o in self.custom_offsets
            ]
        }

    def from_dict(self, data: Dict[str, Any]):
        """Import state from dictionary"""
        if 'points' in data:
            self.points = [Vector(p) for p in data['points']]
        if 'connections' in data:
            self.connections = [(c[0], c[1], 0) for c in data['connections']]
        if 'triangles' in data:
            self.triangles = [tuple(t) for t in data['triangles']]
        if 'customOffsets' in data:
            self.custom_offsets = [
                Vector(o) if o else None
                for o in data['customOffsets']
            ]
