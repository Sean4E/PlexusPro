"""
PlexusPro Sync Protocol v2.0
============================
Defines the message format and types for web-Blender synchronization.
"""

from enum import Enum
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict
import json
import time


class MessageType(Enum):
    """Message types for sync protocol"""
    # Handshake
    IDENTIFY = 'identify'
    WELCOME = 'welcome'

    # Full state sync
    FULL_SYNC = 'fullSync'
    REQUEST_SYNC = 'requestSync'

    # Parameter changes
    PARAM_CHANGE = 'paramChange'
    PARAMS_UPDATE = 'paramsUpdate'

    # Point editing
    POINT_MOVED = 'pointMoved'
    POINT_SELECTED = 'pointSelected'
    RESET_POINTS = 'resetPoints'

    # Morphing
    MORPH_UPDATE = 'morphUpdate'
    CAPTURE_SHAPE = 'captureShape'

    # Effectors
    EFFECTOR_UPDATE = 'effectorUpdate'

    # Status
    PING = 'ping'
    PONG = 'pong'
    ERROR = 'error'


@dataclass
class SyncMessage:
    """Base sync message structure"""
    type: str
    version: str = "2.0"
    timestamp: int = 0
    source: str = "blender"  # 'blender' or 'web'

    def __post_init__(self):
        if self.timestamp == 0:
            self.timestamp = int(time.time() * 1000)


@dataclass
class FullSyncMessage(SyncMessage):
    """Complete state synchronization"""
    state: Dict[str, Any] = None
    points: List[List[float]] = None
    connections: List[List[int]] = None
    customOffsets: List[Optional[List[float]]] = None
    morph: Dict[str, Any] = None
    effectors: List[Dict[str, Any]] = None


@dataclass
class ParamChangeMessage(SyncMessage):
    """Single parameter change"""
    param: str = ""
    value: Any = None


@dataclass
class PointMovedMessage(SyncMessage):
    """Point position update"""
    index: int = -1
    offset: Dict[str, float] = None  # {x, y, z}
    position: Dict[str, float] = None  # {x, y, z} absolute position


class SyncProtocol:
    """
    Protocol handler for encoding/decoding sync messages.
    Handles axis conversion: Blender (Z-up) <-> Web (Y-up)
    """

    VERSION = "2.0"

    @staticmethod
    def blender_to_web_point(point):
        """Convert Blender Z-up to Web Y-up: (x, y, z) -> (x, z, y)"""
        if isinstance(point, (list, tuple)) and len(point) >= 3:
            return [point[0], point[2], point[1]]
        if hasattr(point, 'x'):
            return [point.x, point.z, point.y]
        return point

    @staticmethod
    def web_to_blender_point(point):
        """Convert Web Y-up to Blender Z-up: (x, y, z) -> (x, z, y)"""
        if isinstance(point, dict):
            return {'x': point.get('x', 0), 'y': point.get('z', 0), 'z': point.get('y', 0)}
        if isinstance(point, (list, tuple)) and len(point) >= 3:
            return [point[0], point[2], point[1]]
        return point

    # Parameter name mapping: Web <-> Blender
    PARAM_MAP_TO_BLENDER = {
        'pointCount': 'point_count',
        'shape': 'shape',
        'distribution': 'distribution',
        'size': 'size',
        'seed': 'seed',
        'maxDistance': 'max_distance',
        'minDistance': 'min_distance',
        'probability': 'probability',
        'connectionMode': 'connection_mode',
        'nearestCount': 'nearest_count',
        'enablePoints': 'enable_points',
        'pointSize': 'point_size',
        'pointColor': 'point_color',
        'pointEmission': 'point_emission',
        'enableLines': 'enable_lines',
        'lineThickness': 'line_thickness',
        'lineColor': 'line_color',
        'lineEmission': 'line_emission',
        'lineOpacity': 'line_opacity',
        'enableTriangles': 'enable_triangles',
        'globalScale': 'global_scale',
        'globalRotation': 'global_rotation',
    }

    PARAM_MAP_TO_WEB = {v: k for k, v in PARAM_MAP_TO_BLENDER.items()}

    @classmethod
    def create_full_sync(
        cls,
        params: Dict[str, Any],
        points: List,
        connections: List,
        custom_offsets: List = None,
        morph_state: Dict = None,
        effectors: List = None,
        source: str = "blender"
    ) -> str:
        """
        Create a full sync message.

        Args:
            params: Current parameters
            points: Point positions [[x,y,z], ...]
            connections: Connection pairs [[i,j], ...]
            custom_offsets: Custom point offsets
            morph_state: Morphing state
            effectors: Effector list
            source: Message source

        Returns:
            JSON string
        """
        # Convert params to web format
        web_params = {}
        for blender_key, value in params.items():
            web_key = cls.PARAM_MAP_TO_WEB.get(blender_key, blender_key)
            web_params[web_key] = cls._convert_value_to_web(blender_key, value)

        # Convert points from Blender Z-up to Web Y-up
        web_points = [cls.blender_to_web_point(p) for p in points] if points else []

        # Convert custom offsets
        web_offsets = []
        if custom_offsets:
            for offset in custom_offsets:
                if offset:
                    web_offsets.append(cls.blender_to_web_point(offset))
                else:
                    web_offsets.append(None)

        message = {
            'type': MessageType.FULL_SYNC.value,
            'version': cls.VERSION,
            'timestamp': int(time.time() * 1000),
            'source': source,
            'state': web_params,
            'points': web_points,
            'connections': connections,
            'customOffsets': web_offsets,
            'morph': morph_state or {},
            'effectors': effectors or []
        }

        return json.dumps(message)

    @classmethod
    def create_param_change(
        cls,
        param: str,
        value: Any,
        source: str = "blender"
    ) -> str:
        """Create a parameter change message"""
        web_param = cls.PARAM_MAP_TO_WEB.get(param, param)
        web_value = cls._convert_value_to_web(param, value)

        message = {
            'type': MessageType.PARAM_CHANGE.value,
            'version': cls.VERSION,
            'timestamp': int(time.time() * 1000),
            'source': source,
            'param': web_param,
            'value': web_value
        }

        return json.dumps(message)

    @classmethod
    def create_point_moved(
        cls,
        index: int,
        offset: tuple,
        source: str = "blender"
    ) -> str:
        """Create a point moved message with axis conversion"""
        # Convert Blender Z-up offset to Web Y-up
        web_offset = cls.blender_to_web_point(offset)
        message = {
            'type': MessageType.POINT_MOVED.value,
            'version': cls.VERSION,
            'timestamp': int(time.time() * 1000),
            'source': source,
            'index': index,
            'offset': {'x': web_offset[0], 'y': web_offset[1], 'z': web_offset[2]}
        }

        return json.dumps(message)

    @classmethod
    def create_reset_points(cls, source: str = "blender") -> str:
        """Create a reset points message"""
        message = {
            'type': MessageType.RESET_POINTS.value,
            'version': cls.VERSION,
            'timestamp': int(time.time() * 1000),
            'source': source
        }

        return json.dumps(message)

    @classmethod
    def parse_message(cls, data: str) -> Dict[str, Any]:
        """
        Parse incoming message and convert to Blender format.

        Args:
            data: JSON string

        Returns:
            Parsed message dict with Blender parameter names
        """
        try:
            message = json.loads(data)
        except json.JSONDecodeError:
            return {'type': 'error', 'error': 'Invalid JSON'}

        msg_type = message.get('type', '')

        # Convert parameters to Blender format
        if 'state' in message:
            blender_params = {}
            for web_key, value in message['state'].items():
                blender_key = cls.PARAM_MAP_TO_BLENDER.get(web_key, web_key)
                blender_params[blender_key] = cls._convert_value_to_blender(web_key, value)
            message['state'] = blender_params

        if 'param' in message:
            message['param'] = cls.PARAM_MAP_TO_BLENDER.get(
                message['param'], message['param']
            )
            message['value'] = cls._convert_value_to_blender(
                message.get('param'), message.get('value')
            )

        return message

    @classmethod
    def _convert_value_to_web(cls, param: str, value: Any) -> Any:
        """Convert Blender value to web format"""
        # Color conversion (tuple to hex)
        if 'color' in param.lower() and isinstance(value, (tuple, list)):
            if len(value) >= 3:
                r = int(min(255, max(0, value[0] * 255)))
                g = int(min(255, max(0, value[1] * 255)))
                b = int(min(255, max(0, value[2] * 255)))
                return f'#{r:02x}{g:02x}{b:02x}'

        # Enum conversion
        if isinstance(value, str):
            return value.lower()

        return value

    @classmethod
    def _convert_value_to_blender(cls, param: str, value: Any) -> Any:
        """Convert web value to Blender format"""
        if value is None:
            return None

        # Color conversion (hex to tuple)
        if param and 'color' in param.lower() and isinstance(value, str):
            if value.startswith('#') and len(value) >= 7:
                r = int(value[1:3], 16) / 255
                g = int(value[3:5], 16) / 255
                b = int(value[5:7], 16) / 255
                return (r, g, b)

        # Enum conversion (lowercase to uppercase)
        if isinstance(value, str) and param in [
            'shape', 'distribution', 'connection_mode',
            'point_type', 'line_type', 'effect_type', 'falloff_type'
        ]:
            return value.upper()

        return value


def create_identify_message(client_type: str) -> str:
    """Create client identification message"""
    return json.dumps({
        'type': MessageType.IDENTIFY.value,
        'client': client_type,
        'version': SyncProtocol.VERSION,
        'timestamp': int(time.time() * 1000)
    })


def create_welcome_message() -> str:
    """Create server welcome message"""
    return json.dumps({
        'type': MessageType.WELCOME.value,
        'version': SyncProtocol.VERSION,
        'timestamp': int(time.time() * 1000)
    })


def create_ping() -> str:
    """Create ping message"""
    return json.dumps({
        'type': MessageType.PING.value,
        'timestamp': int(time.time() * 1000)
    })


def create_pong() -> str:
    """Create pong response"""
    return json.dumps({
        'type': MessageType.PONG.value,
        'timestamp': int(time.time() * 1000)
    })
