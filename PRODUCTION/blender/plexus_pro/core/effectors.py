"""
PlexusPro Effector System
=========================
Dynamic effectors that influence the plexus in real-time.

Effector Types:
- BLOCK: Prevent connections within radius
- ATTRACT: Pull points toward effector center
- REPEL: Push points away from effector center
- SCALE: Scale point/line size based on distance

Falloff Types:
- SMOOTH: Ease in/out (s-curve)
- LINEAR: Linear falloff
- SHARP: Hard cutoff at 50%
- CONSTANT: Full strength throughout radius
"""

from mathutils import Vector
from typing import List, Dict, Any, Optional
from math import pow


class Effector:
    """Single effector with position, type, and parameters"""

    def __init__(
        self,
        position: Vector,
        effect_type: str = 'BLOCK',
        falloff_type: str = 'SMOOTH',
        radius: float = 1.5,
        strength: float = 1.0,
        enabled: bool = True
    ):
        self.position = position
        self.effect_type = effect_type.upper()
        self.falloff_type = falloff_type.upper()
        self.radius = radius
        self.strength = strength
        self.enabled = enabled

    def get_influence(self, point: Vector) -> float:
        """
        Calculate influence strength at a point.

        Returns:
            0.0 = no influence, 1.0 = full influence
            Negative values indicate blocking
        """
        if not self.enabled:
            return 0.0

        dist = (point - self.position).length

        if dist >= self.radius:
            return 0.0

        t = dist / self.radius  # 0 at center, 1 at edge

        # Calculate falloff
        if self.falloff_type == 'SMOOTH':
            # S-curve (ease in/out)
            influence = 1.0 - (t * t * (3 - 2 * t))
        elif self.falloff_type == 'LINEAR':
            influence = 1.0 - t
        elif self.falloff_type == 'SHARP':
            influence = 1.0 if t < 0.5 else 0.0
        else:  # CONSTANT
            influence = 1.0

        return influence * self.strength

    def apply_to_point(self, point: Vector, influence: float) -> Vector:
        """
        Apply effector effect to a point.

        Returns:
            Modified point position
        """
        if influence <= 0 or not self.enabled:
            return point

        direction = self.position - point
        dist = direction.length

        if dist < 0.001:
            return point

        direction.normalize()

        if self.effect_type == 'ATTRACT':
            # Move toward effector
            return point + direction * influence * dist * 0.5

        elif self.effect_type == 'REPEL':
            # Move away from effector
            return point - direction * influence * dist * 0.5

        elif self.effect_type == 'SCALE':
            # Scale distance from center
            # (This affects the point's distance from origin, not effector)
            scale = 1.0 + (influence * 0.5)  # 1.0 to 1.5x
            return point * scale

        # BLOCK doesn't modify position
        return point

    def is_blocking(self, point: Vector, threshold: float = 0.3) -> bool:
        """Check if this effector blocks at a point"""
        if self.effect_type != 'BLOCK':
            return False
        return self.get_influence(point) > threshold

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> 'Effector':
        """Create effector from dictionary"""
        pos = data.get('position', [0, 0, 0])
        return cls(
            position=Vector(pos) if isinstance(pos, (list, tuple)) else pos,
            effect_type=data.get('type', 'BLOCK'),
            falloff_type=data.get('falloff', 'SMOOTH'),
            radius=data.get('radius', 1.5),
            strength=data.get('strength', 1.0),
            enabled=data.get('enabled', True)
        )

    def to_dict(self) -> Dict[str, Any]:
        """Export effector to dictionary"""
        return {
            'position': [self.position.x, self.position.y, self.position.z],
            'type': self.effect_type,
            'falloff': self.falloff_type,
            'radius': self.radius,
            'strength': self.strength,
            'enabled': self.enabled
        }


class EffectorSystem:
    """
    Manages multiple effectors and their combined effects.
    """

    def __init__(self, effectors: List[Dict] = None):
        self.effectors: List[Effector] = []

        if effectors:
            for eff_data in effectors:
                if isinstance(eff_data, Effector):
                    self.effectors.append(eff_data)
                elif isinstance(eff_data, dict):
                    self.effectors.append(Effector.from_dict(eff_data))

    def add_effector(self, effector: Effector):
        """Add an effector to the system"""
        self.effectors.append(effector)

    def remove_effector(self, index: int):
        """Remove effector by index"""
        if 0 <= index < len(self.effectors):
            self.effectors.pop(index)

    def clear(self):
        """Remove all effectors"""
        self.effectors.clear()

    def is_blocked(self, point: Vector) -> bool:
        """Check if any BLOCK effector blocks this point"""
        for eff in self.effectors:
            if eff.is_blocking(point):
                return True
        return False

    def get_combined_influence(self, point: Vector) -> Dict[str, float]:
        """
        Get combined influence of all effectors at a point.

        Returns:
            Dict with 'attract', 'repel', 'scale' influence values
        """
        result = {'attract': 0.0, 'repel': 0.0, 'scale': 0.0, 'block': 0.0}

        for eff in self.effectors:
            influence = eff.get_influence(point)
            if influence > 0:
                key = eff.effect_type.lower()
                if key in result:
                    result[key] = max(result[key], influence)

        return result

    def apply_to_point(self, point: Vector) -> Vector:
        """Apply all effector effects to a point"""
        result = point.copy()

        for eff in self.effectors:
            if eff.effect_type == 'BLOCK':
                continue  # Block doesn't modify position

            influence = eff.get_influence(result)
            if influence > 0:
                result = eff.apply_to_point(result, influence)

        return result

    def apply_to_points(self, points: List[Vector]) -> List[Vector]:
        """Apply all effector effects to a list of points"""
        return [self.apply_to_point(p) for p in points]

    def to_list(self) -> List[Dict[str, Any]]:
        """Export all effectors to list of dicts"""
        return [eff.to_dict() for eff in self.effectors]

    @classmethod
    def from_list(cls, data: List[Dict]) -> 'EffectorSystem':
        """Create system from list of dicts"""
        return cls(data)


def create_effector_from_blender_object(obj, props) -> Optional[Effector]:
    """
    Create an Effector from a Blender object and effector properties.

    Args:
        obj: Blender object (position source)
        props: Effector properties (type, falloff, radius, strength, enabled)

    Returns:
        Effector instance or None
    """
    if not obj:
        return None

    return Effector(
        position=obj.matrix_world.translation.copy(),
        effect_type=getattr(props, 'effect_type', 'BLOCK'),
        falloff_type=getattr(props, 'falloff_type', 'SMOOTH'),
        radius=getattr(props, 'radius', 1.5),
        strength=getattr(props, 'strength', 1.0),
        enabled=getattr(props, 'enabled', True)
    )
