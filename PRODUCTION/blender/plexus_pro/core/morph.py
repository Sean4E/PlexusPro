"""
PlexusPro Morphing System
=========================
Smooth shape-to-shape morphing with easing functions.

Supports morphing between:
- Preset shapes (cube, sphere, torus, etc.)
- Custom captured shapes
- Current positions
"""

from mathutils import Vector
from math import pi, sin, cos, pow
from typing import List, Dict, Any, Optional, Callable
from .shapes import ShapeGenerator


# ============================================================================
# EASING FUNCTIONS
# ============================================================================

def ease_linear(t: float) -> float:
    """Linear interpolation"""
    return t


def ease_in_quad(t: float) -> float:
    """Quadratic ease in"""
    return t * t


def ease_out_quad(t: float) -> float:
    """Quadratic ease out"""
    return 1 - (1 - t) * (1 - t)


def ease_in_out_quad(t: float) -> float:
    """Quadratic ease in/out"""
    if t < 0.5:
        return 2 * t * t
    return 1 - pow(-2 * t + 2, 2) / 2


def ease_in_cubic(t: float) -> float:
    """Cubic ease in"""
    return t * t * t


def ease_out_cubic(t: float) -> float:
    """Cubic ease out"""
    return 1 - pow(1 - t, 3)


def ease_in_out_cubic(t: float) -> float:
    """Cubic ease in/out"""
    if t < 0.5:
        return 4 * t * t * t
    return 1 - pow(-2 * t + 2, 3) / 2


def ease_in_expo(t: float) -> float:
    """Exponential ease in"""
    return 0 if t == 0 else pow(2, 10 * t - 10)


def ease_out_expo(t: float) -> float:
    """Exponential ease out"""
    return 1 if t == 1 else 1 - pow(2, -10 * t)


def ease_elastic(t: float) -> float:
    """Elastic ease out"""
    if t == 0 or t == 1:
        return t
    c4 = (2 * pi) / 3
    return pow(2, -10 * t) * sin((t * 10 - 0.75) * c4) + 1


def ease_bounce(t: float) -> float:
    """Bounce ease out"""
    n1 = 7.5625
    d1 = 2.75

    if t < 1 / d1:
        return n1 * t * t
    elif t < 2 / d1:
        t -= 1.5 / d1
        return n1 * t * t + 0.75
    elif t < 2.5 / d1:
        t -= 2.25 / d1
        return n1 * t * t + 0.9375
    else:
        t -= 2.625 / d1
        return n1 * t * t + 0.984375


def ease_back(t: float) -> float:
    """Back ease out (overshoot)"""
    c1 = 1.70158
    c3 = c1 + 1
    return 1 + c3 * pow(t - 1, 3) + c1 * pow(t - 1, 2)


# Easing function registry
EASING_FUNCTIONS: Dict[str, Callable[[float], float]] = {
    'LINEAR': ease_linear,
    'EASE_IN': ease_in_quad,
    'EASE_OUT': ease_out_quad,
    'EASE_IN_OUT': ease_in_out_cubic,
    'EASE_IN_QUAD': ease_in_quad,
    'EASE_OUT_QUAD': ease_out_quad,
    'EASE_IN_OUT_QUAD': ease_in_out_quad,
    'EASE_IN_CUBIC': ease_in_cubic,
    'EASE_OUT_CUBIC': ease_out_cubic,
    'EASE_IN_OUT_CUBIC': ease_in_out_cubic,
    'EASE_IN_EXPO': ease_in_expo,
    'EASE_OUT_EXPO': ease_out_expo,
    'ELASTIC': ease_elastic,
    'BOUNCE': ease_bounce,
    'BACK': ease_back,
}


def apply_easing(t: float, easing_type: str) -> float:
    """Apply easing function to a 0-1 value"""
    func = EASING_FUNCTIONS.get(easing_type.upper(), ease_linear)
    return func(max(0, min(1, t)))


# ============================================================================
# MORPH ENGINE
# ============================================================================

class MorphEngine:
    """
    Handles morphing between two sets of positions.
    """

    def __init__(self):
        self.start_positions: List[Vector] = []
        self.end_positions: List[Vector] = []
        self.custom_start: List[Vector] = []
        self.custom_end: List[Vector] = []
        self._initialized = False

    def initialize(
        self,
        current_positions: List[Vector],
        from_shape: str,
        to_shape: str,
        size: float = 5.0,
        seed: int = 42
    ):
        """
        Initialize morph with start and end shapes.

        Args:
            current_positions: Current point positions
            from_shape: Start shape ('current', 'custom', or shape name)
            to_shape: End shape ('custom' or shape name)
            size: Size for generated shapes
            seed: Seed for shape generation
        """
        count = len(current_positions)
        shape_gen = ShapeGenerator(seed)

        # Set start positions
        if from_shape == 'current':
            self.start_positions = [p.copy() for p in current_positions]
        elif from_shape == 'custom':
            if self.custom_start:
                self.start_positions = [p.copy() for p in self.custom_start]
            else:
                self.start_positions = [p.copy() for p in current_positions]
        else:
            self.start_positions = shape_gen.generate(from_shape, count, size, 'uniform')

        # Set end positions
        if to_shape == 'custom':
            if self.custom_end:
                self.end_positions = [p.copy() for p in self.custom_end]
            else:
                # Default to sphere if no custom end
                self.end_positions = shape_gen.generate('sphere', count, size, 'uniform')
        else:
            self.end_positions = shape_gen.generate(to_shape, count, size, 'uniform')

        self._initialized = True

    def capture_start(self, positions: List[Vector]):
        """Capture current positions as custom start shape"""
        self.custom_start = [p.copy() for p in positions]

    def capture_end(self, positions: List[Vector]):
        """Capture current positions as custom end shape"""
        self.custom_end = [p.copy() for p in positions]

    def clear_custom(self):
        """Clear custom captured shapes"""
        self.custom_start.clear()
        self.custom_end.clear()

    def interpolate(
        self,
        progress: float,
        easing: str = 'LINEAR'
    ) -> List[Vector]:
        """
        Get interpolated positions at progress.

        Args:
            progress: 0.0 to 1.0 (start to end)
            easing: Easing function name

        Returns:
            List of interpolated positions
        """
        if not self._initialized:
            return []

        t = apply_easing(progress, easing)
        result = []

        count = min(len(self.start_positions), len(self.end_positions))
        for i in range(count):
            result.append(self.start_positions[i].lerp(self.end_positions[i], t))

        return result

    def get_auto_progress(
        self,
        frame: int,
        duration: int,
        ping_pong: bool = True
    ) -> float:
        """
        Calculate progress for auto-animation.

        Args:
            frame: Current frame number
            duration: Duration in frames
            ping_pong: If True, reverse at endpoints

        Returns:
            Progress value 0.0 to 1.0
        """
        if duration <= 0:
            return 0.0

        if ping_pong:
            cycle = (frame % (duration * 2)) / (duration * 2)
            if cycle < 0.5:
                return cycle * 2
            else:
                return 2 - cycle * 2
        else:
            return (frame % duration) / duration

    def reset(self):
        """Reset morph state"""
        self._initialized = False
        self.start_positions.clear()
        self.end_positions.clear()

    @property
    def is_initialized(self) -> bool:
        return self._initialized

    @property
    def has_custom_start(self) -> bool:
        return len(self.custom_start) > 0

    @property
    def has_custom_end(self) -> bool:
        return len(self.custom_end) > 0

    def to_dict(self) -> Dict[str, Any]:
        """Export state to dictionary"""
        return {
            'customStart': [[p.x, p.y, p.z] for p in self.custom_start],
            'customEnd': [[p.x, p.y, p.z] for p in self.custom_end],
            'initialized': self._initialized
        }

    def from_dict(self, data: Dict[str, Any]):
        """Import state from dictionary"""
        if 'customStart' in data and data['customStart']:
            self.custom_start = [Vector(p) for p in data['customStart']]
        if 'customEnd' in data and data['customEnd']:
            self.custom_end = [Vector(p) for p in data['customEnd']]


# ============================================================================
# UTILITY FUNCTIONS
# ============================================================================

def get_easing_items():
    """Get list of easing options for Blender EnumProperty"""
    return [
        ('LINEAR', "Linear", "No easing"),
        ('EASE_IN', "Ease In", "Slow start"),
        ('EASE_OUT', "Ease Out", "Slow end"),
        ('EASE_IN_OUT', "Ease In/Out", "Slow start and end"),
        ('ELASTIC', "Elastic", "Springy overshoot"),
        ('BOUNCE', "Bounce", "Bouncing effect"),
        ('BACK', "Back", "Slight overshoot"),
    ]


def get_morph_shape_items():
    """Get list of morph target shapes for Blender EnumProperty"""
    return [
        ('current', "Current", "Current shape"),
        ('custom', "Custom", "User-captured shape"),
        ('cube', "Cube", "Cube"),
        ('sphere', "Sphere", "Sphere"),
        ('grid', "Grid", "3D Grid"),
        ('torus', "Torus", "Torus"),
        ('cylinder', "Cylinder", "Cylinder"),
        ('helix', "Helix", "Helix"),
        ('spiral', "Spiral", "Spiral"),
        ('wave', "Wave", "Wave pattern"),
    ]
