"""
PlexusPro Connection Generator
==============================
Algorithms for connecting points in a plexus network.
"""

from mathutils import Vector
from typing import List, Tuple, Dict, Set, Any
from .engine import SeededRandom


class ConnectionGenerator:
    """
    Generates connections between points using various algorithms.
    """

    def __init__(self, seed: int = 0):
        self.rng = SeededRandom(seed)
        self.seed = seed

    def generate(
        self,
        points: List[Vector],
        mode: str = 'distance',
        max_distance: float = 2.0,
        min_distance: float = 0.0,
        probability: float = 1.0,
        nearest_count: int = 3,
        max_per_point: int = 0,
        effectors: List[Dict] = None,
        **kwargs
    ) -> List[Tuple[int, int, float]]:
        """
        Generate connections between points.

        Args:
            points: List of point positions
            mode: Connection algorithm ('distance', 'nearest', 'delaunay')
            max_distance: Maximum connection distance
            min_distance: Minimum connection distance
            probability: Connection probability (0-1)
            nearest_count: N for nearest-N mode
            max_per_point: Max connections per point (0 = unlimited)
            effectors: List of effector dicts for blocking

        Returns:
            List of (point_a, point_b, distance) tuples
        """
        self.rng.reset(self.seed)

        if mode == 'nearest':
            connections = self._nearest_n(
                points, nearest_count, max_distance, max_per_point
            )
        elif mode == 'delaunay':
            connections = self._delaunay_style(
                points, max_distance, max_per_point
            )
        else:  # distance
            connections = self._distance_based(
                points, max_distance, min_distance, probability, max_per_point
            )

        # Filter by effectors
        if effectors:
            connections = self._filter_by_effectors(points, connections, effectors)

        return connections

    def _distance_based(
        self,
        points: List[Vector],
        max_dist: float,
        min_dist: float,
        probability: float,
        max_per_point: int
    ) -> List[Tuple[int, int, float]]:
        """Connect points within distance range"""
        connections = []
        n = len(points)
        conn_count = {i: 0 for i in range(n)}

        for i in range(n):
            for j in range(i + 1, n):
                # Check max connections limit
                if max_per_point > 0:
                    if conn_count[i] >= max_per_point or conn_count[j] >= max_per_point:
                        continue

                dist = (points[i] - points[j]).length

                if min_dist <= dist <= max_dist:
                    # Apply probability
                    if probability < 1.0 and self.rng() > probability:
                        continue

                    connections.append((i, j, dist))
                    conn_count[i] += 1
                    conn_count[j] += 1

        return connections

    def _nearest_n(
        self,
        points: List[Vector],
        n_nearest: int,
        max_dist: float,
        max_per_point: int
    ) -> List[Tuple[int, int, float]]:
        """Connect each point to its N nearest neighbors"""
        connections = []
        n = len(points)
        added = set()
        conn_count = {i: 0 for i in range(n)}

        for i in range(n):
            # Calculate distances to all other points
            distances = []
            for j in range(n):
                if i != j:
                    dist = (points[i] - points[j]).length
                    if dist <= max_dist:
                        distances.append((j, dist))

            # Sort by distance
            distances.sort(key=lambda x: x[1])

            # Connect to N nearest
            for j, dist in distances[:n_nearest]:
                # Check max connections
                if max_per_point > 0:
                    if conn_count[i] >= max_per_point or conn_count[j] >= max_per_point:
                        continue

                # Avoid duplicates
                key = tuple(sorted([i, j]))
                if key not in added:
                    added.add(key)
                    connections.append((key[0], key[1], dist))
                    conn_count[i] += 1
                    conn_count[j] += 1

        return connections

    def _delaunay_style(
        self,
        points: List[Vector],
        max_dist: float,
        max_per_point: int
    ) -> List[Tuple[int, int, float]]:
        """
        Delaunay-style connections: prioritize shorter edges,
        limit connections per point for a cleaner mesh.
        """
        n = len(points)

        # Collect all possible edges
        all_edges = []
        for i in range(n):
            for j in range(i + 1, n):
                dist = (points[i] - points[j]).length
                if dist <= max_dist:
                    all_edges.append((dist, i, j))

        # Sort by distance (shortest first)
        all_edges.sort()

        # Build connections, respecting max per point
        connections = []
        conn_count = {i: 0 for i in range(n)}
        limit = max_per_point if max_per_point > 0 else 6

        for dist, i, j in all_edges:
            if conn_count[i] < limit and conn_count[j] < limit:
                connections.append((i, j, dist))
                conn_count[i] += 1
                conn_count[j] += 1

        return connections

    def _filter_by_effectors(
        self,
        points: List[Vector],
        connections: List[Tuple[int, int, float]],
        effectors: List[Dict]
    ) -> List[Tuple[int, int, float]]:
        """Filter connections blocked by effectors"""
        from .effectors import EffectorSystem

        eff_system = EffectorSystem(effectors)
        filtered = []

        for i, j, dist in connections:
            # Check midpoint of connection
            midpoint = (points[i] + points[j]) / 2
            if not eff_system.is_blocked(midpoint):
                filtered.append((i, j, dist))

        return filtered


def build_adjacency(connections: List[Tuple[int, int, float]], num_points: int) -> Dict[int, Set[int]]:
    """Build adjacency map from connections"""
    adj = {i: set() for i in range(num_points)}
    for i, j, _ in connections:
        adj[i].add(j)
        adj[j].add(i)
    return adj


def count_connections_per_point(connections: List[Tuple[int, int, float]], num_points: int) -> List[int]:
    """Count connections per point"""
    counts = [0] * num_points
    for i, j, _ in connections:
        counts[i] += 1
        counts[j] += 1
    return counts
