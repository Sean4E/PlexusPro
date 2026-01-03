"""
PlexusPro Shape Generators
==========================
Generate point distributions in various shapes.

All generators support three distribution modes:
- RANDOM: Seeded random positions
- UNIFORM: Even distribution (Fibonacci, grid-based)
- SURFACE: Points on shape surface only
"""

from mathutils import Vector, Matrix
from math import pi, sin, cos, acos, sqrt, floor
from typing import List, Optional
from .engine import SeededRandom


class ShapeGenerator:
    """
    Generates points in various shapes with deterministic randomness.
    """

    def __init__(self, seed: int = 0):
        self.rng = SeededRandom(seed)
        self.seed = seed

    def generate(
        self,
        shape: str,
        count: int,
        size: float,
        distribution: str = 'random',
        **kwargs
    ) -> List[Vector]:
        """
        Generate points for a shape.

        Args:
            shape: Shape type ('cube', 'sphere', 'grid', 'torus', 'cylinder', 'helix', 'mesh')
            count: Number of points
            size: Overall size
            distribution: 'random', 'uniform', or 'surface'
            **kwargs: Additional shape-specific parameters

        Returns:
            List of Vector positions
        """
        self.rng.reset(self.seed)

        generators = {
            'cube': self._cube,
            'sphere': self._sphere,
            'grid': self._grid,
            'torus': self._torus,
            'cylinder': self._cylinder,
            'helix': self._helix,
            'spiral': self._spiral,
            'wave': self._wave,
            'icosphere': self._icosphere,
            'octahedron': self._octahedron,
        }

        generator = generators.get(shape.lower(), self._sphere)
        points = generator(count, size, distribution, **kwargs)

        # Ensure exact count
        while len(points) < count:
            points.append(Vector((0, 0, 0)))
        return points[:count]

    def _cube(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in/on a cube"""
        points = []
        half = size / 2

        if distribution == 'uniform':
            # 3D grid
            n = int(count ** (1/3)) + 1
            spacing = size / max(n - 1, 1)
            for x in range(n):
                for y in range(n):
                    for z in range(n):
                        if len(points) >= count:
                            break
                        points.append(Vector((
                            x * spacing - half,
                            y * spacing - half,
                            z * spacing - half
                        )))

        elif distribution == 'surface':
            # Points on cube faces
            for _ in range(count):
                face = int(self.rng() * 6)
                u = (self.rng() - 0.5) * size
                v = (self.rng() - 0.5) * size
                if face == 0:
                    points.append(Vector((half, u, v)))
                elif face == 1:
                    points.append(Vector((-half, u, v)))
                elif face == 2:
                    points.append(Vector((u, half, v)))
                elif face == 3:
                    points.append(Vector((u, -half, v)))
                elif face == 4:
                    points.append(Vector((u, v, half)))
                else:
                    points.append(Vector((u, v, -half)))

        else:  # random
            for _ in range(count):
                points.append(Vector((
                    (self.rng() - 0.5) * size,
                    (self.rng() - 0.5) * size,
                    (self.rng() - 0.5) * size
                )))

        return points

    def _sphere(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in/on a sphere (Z-up for Blender)"""
        points = []
        radius = size / 2

        if distribution == 'uniform':
            # Fibonacci sphere - perfectly even distribution
            golden_ratio = (1 + sqrt(5)) / 2
            for i in range(count):
                theta = 2 * pi * i / golden_ratio
                phi = acos(1 - 2 * (i + 0.5) / count)
                # Z-up: x, y on horizontal plane, z is vertical
                points.append(Vector((
                    radius * sin(phi) * cos(theta),
                    radius * sin(phi) * sin(theta),
                    radius * cos(phi)
                )))

        elif distribution == 'surface':
            # Random points on sphere surface
            for _ in range(count):
                theta = self.rng() * 2 * pi
                phi = acos(2 * self.rng() - 1)
                points.append(Vector((
                    radius * sin(phi) * cos(theta),
                    radius * sin(phi) * sin(theta),
                    radius * cos(phi)
                )))

        else:  # random (volume)
            for _ in range(count):
                theta = self.rng() * 2 * pi
                phi = acos(2 * self.rng() - 1)
                r = radius * (self.rng() ** (1/3))  # Cube root for uniform volume
                points.append(Vector((
                    r * sin(phi) * cos(theta),
                    r * sin(phi) * sin(theta),
                    r * cos(phi)
                )))

        return points

    def _grid(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in a 3D grid"""
        points = []
        half = size / 2

        # Always use grid distribution
        n = int(count ** (1/3)) + 1
        spacing = size / max(n - 1, 1)

        for x in range(n):
            for y in range(n):
                for z in range(n):
                    if len(points) >= count:
                        break
                    # Add jitter for random mode
                    jitter = Vector((0, 0, 0))
                    if distribution == 'random':
                        jitter = Vector((
                            (self.rng() - 0.5) * spacing * 0.3,
                            (self.rng() - 0.5) * spacing * 0.3,
                            (self.rng() - 0.5) * spacing * 0.3
                        ))
                    points.append(Vector((
                        x * spacing - half,
                        y * spacing - half,
                        z * spacing - half
                    )) + jitter)

        return points

    def _torus(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points on a torus (Z-up for Blender)"""
        points = []
        R = size / 2  # Major radius
        r = size / 6  # Minor radius

        if distribution == 'uniform':
            # Even distribution on torus surface
            n_major = int(sqrt(count * R / r))
            n_minor = max(1, count // n_major)
            for i in range(n_major):
                u = (i / n_major) * 2 * pi
                for j in range(n_minor):
                    if len(points) >= count:
                        break
                    v = (j / n_minor) * 2 * pi
                    # Z-up: torus lies in XY plane, Z is vertical
                    points.append(Vector((
                        (R + r * cos(v)) * cos(u),
                        (R + r * cos(v)) * sin(u),
                        r * sin(v)
                    )))
        else:
            for _ in range(count):
                u = self.rng() * 2 * pi
                v = self.rng() * 2 * pi
                points.append(Vector((
                    (R + r * cos(v)) * cos(u),
                    (R + r * cos(v)) * sin(u),
                    r * sin(v)
                )))

        return points

    def _cylinder(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in/on a cylinder (Z-up for Blender)"""
        points = []
        radius = size / 4
        height = size

        if distribution == 'uniform':
            # Rings stacked along Z axis
            rings = max(1, int(sqrt(count)))
            per_ring = count // rings
            for ring in range(rings):
                z = (ring / max(rings - 1, 1) - 0.5) * height
                for i in range(per_ring):
                    if len(points) >= count:
                        break
                    angle = (i / per_ring) * 2 * pi
                    points.append(Vector((
                        radius * cos(angle),
                        radius * sin(angle),
                        z
                    )))
        else:
            for _ in range(count):
                angle = self.rng() * 2 * pi
                z = (self.rng() - 0.5) * height
                points.append(Vector((
                    radius * cos(angle),
                    radius * sin(angle),
                    z
                )))

        return points

    def _helix(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points along a helix (Z-up for Blender)"""
        points = []
        turns = kwargs.get('turns', 3)
        radius = size / 4
        height = size

        for i in range(count):
            t = i / max(count - 1, 1)
            angle = t * turns * 2 * pi
            z = t * height - height / 2  # Z is vertical

            if distribution == 'random':
                # Add some variation
                angle += (self.rng() - 0.5) * 0.5
                radius_var = radius * (0.9 + self.rng() * 0.2)
            else:
                radius_var = radius

            points.append(Vector((
                radius_var * cos(angle),
                radius_var * sin(angle),
                z
            )))

        return points

    def _spiral(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in an expanding spiral (Z-up for Blender)"""
        points = []
        height = size

        for i in range(count):
            t = i / max(count - 1, 1)
            angle = t * 6 * pi  # 3 full rotations
            radius = (size / 2) * (0.2 + t * 0.8)  # Expanding radius
            z = (t - 0.5) * height  # Z is vertical

            if distribution == 'random':
                angle += (self.rng() - 0.5) * 0.3
                radius *= (0.9 + self.rng() * 0.2)

            points.append(Vector((
                radius * cos(angle),
                radius * sin(angle),
                z
            )))

        return points

    def _wave(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points in a wave pattern (Z-up for Blender)"""
        points = []
        half = size / 2

        n = int(sqrt(count)) + 1
        for i in range(count):
            x = (i % n) / max(n - 1, 1) * size - half
            y = (i // n) / max(n - 1, 1) * size - half
            z = sin(x * 2) * cos(y * 2) * half * 0.3  # Z is height (wave)

            if distribution == 'random':
                x += (self.rng() - 0.5) * 0.2
                y += (self.rng() - 0.5) * 0.2

            points.append(Vector((x, y, z)))

        return points

    def _icosphere(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points at icosphere vertices"""
        # Use Fibonacci sphere for icosphere-like distribution
        return self._sphere(count, size, 'uniform', **kwargs)

    def _octahedron(self, count: int, size: float, distribution: str, **kwargs) -> List[Vector]:
        """Generate points at octahedron vertices and edges"""
        points = []
        half = size / 2

        # 6 vertices of octahedron
        verts = [
            Vector((half, 0, 0)), Vector((-half, 0, 0)),
            Vector((0, half, 0)), Vector((0, -half, 0)),
            Vector((0, 0, half)), Vector((0, 0, -half)),
        ]

        if count <= 6:
            return verts[:count]

        # Add vertices first
        points.extend(verts)

        # Fill remaining with points on edges/faces
        while len(points) < count:
            if distribution == 'uniform':
                # Interpolate between random vertices
                v1 = verts[len(points) % 6]
                v2 = verts[(len(points) + 1) % 6]
                t = (len(points) - 6) / max(count - 6, 1)
            else:
                v1 = verts[int(self.rng() * 6)]
                v2 = verts[int(self.rng() * 6)]
                t = self.rng()

            points.append(v1.lerp(v2, t))

        return points


def generate_from_mesh(mesh_object, count: int, mode: str = 'vertices', seed: int = 0) -> List[Vector]:
    """
    Generate points from a mesh object.

    Args:
        mesh_object: Blender mesh object
        count: Number of points (for surface mode)
        mode: 'vertices' or 'surface'
        seed: Random seed for surface mode

    Returns:
        List of world-space Vector positions
    """
    import bpy
    import random

    if not mesh_object or mesh_object.type != 'MESH':
        return []

    mat = mesh_object.matrix_world
    mesh = mesh_object.data
    points = []

    if mode == 'vertices':
        for v in mesh.vertices:
            points.append(mat @ v.co.copy())

    elif mode == 'surface':
        random.seed(seed)
        if mesh.polygons:
            for _ in range(count):
                face = random.choice(list(mesh.polygons))
                verts = [mat @ mesh.vertices[idx].co for idx in face.vertices[:3]]

                # Random point on triangle
                r1, r2 = random.random(), random.random()
                if r1 + r2 > 1:
                    r1, r2 = 1 - r1, 1 - r2

                pt = verts[0] + r1 * (verts[1] - verts[0]) + r2 * (verts[2] - verts[0])
                points.append(pt)

    return points


def generate_from_collection(collection) -> List[Vector]:
    """
    Generate points from object origins in a collection.

    Args:
        collection: Blender collection

    Returns:
        List of Vector positions (object origins)
    """
    if not collection:
        return []

    points = []
    for obj in collection.objects:
        points.append(obj.matrix_world.translation.copy())

    return points
