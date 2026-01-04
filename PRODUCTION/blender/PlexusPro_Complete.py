"""
PlexusPro Complete
==================
Full plexus generator with WebSocket sync to web app.
Paste into Blender Text Editor and run (Alt+P).
"""

bl_info = {
    "name": "PlexusPro",
    "author": "4E Virtual Design",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > PlexusPro",
    "description": "Professional plexus generator with web sync",
    "category": "3D View",
}

import bpy
import bmesh
from bpy.props import (
    BoolProperty, IntProperty, FloatProperty,
    EnumProperty, FloatVectorProperty, PointerProperty
)
from bpy.types import Operator, Panel, PropertyGroup
from mathutils import Vector
import threading
import json
import socket
import struct
import hashlib
import base64
import time
from math import pi, sin, cos, acos, sqrt


# ============================================================================
# SEEDED RANDOM (Matches JavaScript exactly)
# ============================================================================

class SeededRandom:
    """LCG matching JavaScript: s = (s * 9301 + 49297) % 233280"""

    def __init__(self, seed=0):
        self.s = seed

    def next(self):
        self.s = (self.s * 9301 + 49297) % 233280
        return self.s / 233280

    def reset(self, seed):
        self.s = seed


# ============================================================================
# PLEXUS ENGINE
# ============================================================================

class PlexusEngine:
    """Core plexus generation - deterministic, matches web exactly."""

    def __init__(self):
        self.points = []
        self.connections = []
        self.custom_offsets = []
        self._original_points = []

    def generate(self, params):
        """Generate plexus from parameters."""
        seed = params.get('seed', 0)
        count = params.get('point_count', 50)
        shape = params.get('shape', 'SPHERE').lower()
        distribution = params.get('distribution', 'RANDOM').lower()
        size = params.get('size', 5.0)

        # Generate points
        rng = SeededRandom(seed)
        self._original_points = self._generate_shape(rng, shape, count, size, distribution)

        # Apply custom offsets
        self.points = []
        for i, p in enumerate(self._original_points):
            if i < len(self.custom_offsets) and self.custom_offsets[i]:
                self.points.append(p + self.custom_offsets[i])
            else:
                self.points.append(p.copy())

        # Generate connections
        rng = SeededRandom(seed + 1000)
        self.connections = self._generate_connections(
            rng,
            self.points,
            params.get('connection_mode', 'DISTANCE').lower(),
            params.get('max_distance', 2.0),
            params.get('min_distance', 0.0),
            params.get('probability', 1.0),
            params.get('nearest_count', 3)
        )

        return {
            'points': self.points,
            'connections': self.connections
        }

    def _generate_shape(self, rng, shape, count, size, distribution):
        """Generate points based on shape."""
        points = []
        half = size / 2
        radius = size / 2

        if shape == 'cube':
            if distribution == 'uniform':
                n = max(1, int(round(count ** (1/3))))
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
            else:  # random
                for _ in range(count):
                    points.append(Vector((
                        (rng.next() - 0.5) * size,
                        (rng.next() - 0.5) * size,
                        (rng.next() - 0.5) * size
                    )))

        elif shape == 'sphere':
            if distribution == 'uniform':
                # Fibonacci sphere
                golden = (1 + sqrt(5)) / 2
                for i in range(count):
                    theta = 2 * pi * i / golden
                    phi = acos(1 - 2 * (i + 0.5) / count)
                    points.append(Vector((
                        radius * sin(phi) * cos(theta),
                        radius * sin(phi) * sin(theta),
                        radius * cos(phi)
                    )))
            else:  # random volume
                for _ in range(count):
                    theta = rng.next() * pi * 2
                    phi = acos(2 * rng.next() - 1)
                    r = radius * (rng.next() ** (1/3))  # Cube root for uniform volume
                    points.append(Vector((
                        r * sin(phi) * cos(theta),
                        r * sin(phi) * sin(theta),
                        r * cos(phi)
                    )))

        elif shape == 'grid':
            n = max(1, int(round(count ** (1/3))))
            spacing = size / max(n - 1, 1)
            for x in range(n):
                for y in range(n):
                    for z in range(n):
                        if len(points) >= count:
                            break
                        jitter = Vector((0, 0, 0))
                        if distribution == 'random':
                            jitter = Vector((
                                (rng.next() - 0.5) * spacing * 0.3,
                                (rng.next() - 0.5) * spacing * 0.3,
                                (rng.next() - 0.5) * spacing * 0.3
                            ))
                        points.append(Vector((
                            x * spacing - half + jitter.x,
                            y * spacing - half + jitter.y,
                            z * spacing - half + jitter.z
                        )))

        elif shape == 'torus':
            R = size / 2
            r = size / 6
            for _ in range(count):
                u = rng.next() * pi * 2
                v = rng.next() * pi * 2
                points.append(Vector((
                    (R + r * cos(v)) * cos(u),
                    r * sin(v),
                    (R + r * cos(v)) * sin(u)
                )))

        elif shape == 'cylinder':
            r = size / 4
            h = size
            for _ in range(count):
                angle = rng.next() * pi * 2
                y = (rng.next() - 0.5) * h
                points.append(Vector((
                    r * cos(angle),
                    y,
                    r * sin(angle)
                )))

        elif shape == 'helix':
            turns = 3
            r = size / 4
            h = size
            for i in range(count):
                t = i / max(count - 1, 1)
                angle = t * turns * pi * 2
                y = t * h - h / 2
                points.append(Vector((
                    r * cos(angle),
                    y,
                    r * sin(angle)
                )))

        # Ensure exact count
        while len(points) < count:
            points.append(Vector((0, 0, 0)))
        return points[:count]

    def _generate_connections(self, rng, points, mode, max_dist, min_dist, probability, nearest_count):
        """Generate connections between points."""
        connections = []
        n = len(points)

        if mode == 'nearest':
            added = set()
            for i in range(n):
                distances = []
                for j in range(n):
                    if i != j:
                        dist = (points[i] - points[j]).length
                        if dist <= max_dist:
                            distances.append((j, dist))
                distances.sort(key=lambda x: x[1])

                for j, dist in distances[:nearest_count]:
                    key = (min(i, j), max(i, j))
                    if key not in added:
                        added.add(key)
                        connections.append((key[0], key[1], dist))
        else:  # distance based
            for i in range(n):
                for j in range(i + 1, n):
                    dist = (points[i] - points[j]).length
                    if min_dist <= dist <= max_dist:
                        if probability >= 1.0 or rng.next() <= probability:
                            connections.append((i, j, dist))

        return connections

    def clear_offsets(self):
        self.custom_offsets.clear()


# ============================================================================
# WEBSOCKET SERVER
# ============================================================================

class SimpleWebSocketServer:
    """WebSocket server matching ColorPalette implementation."""

    def __init__(self, host='localhost', port=8765):
        self.host = host
        self.port = port
        self.server_socket = None
        self.clients = []
        self.running = False
        self.on_message = None
        self.on_connect = None
        self.on_disconnect = None

    def start(self):
        self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.server_socket.bind((self.host, self.port))
        self.server_socket.listen(5)
        self.server_socket.settimeout(1.0)
        self.running = True
        print(f"[PlexusPro] Server started on ws://{self.host}:{self.port}")

        while self.running:
            try:
                client_socket, address = self.server_socket.accept()
                threading.Thread(
                    target=self._handle_client,
                    args=(client_socket, address),
                    daemon=True
                ).start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[PlexusPro] Accept error: {e}")

    def stop(self):
        self.running = False
        for client in self.clients[:]:
            try:
                client.close()
            except:
                pass
        self.clients.clear()
        if self.server_socket:
            self.server_socket.close()
        print("[PlexusPro] Server stopped")

    def _handle_client(self, client_socket, address):
        try:
            request = client_socket.recv(4096).decode('utf-8')
            if 'Upgrade: websocket' not in request:
                client_socket.close()
                return

            key = None
            for line in request.split('\r\n'):
                if line.startswith('Sec-WebSocket-Key:'):
                    key = line.split(': ')[1].strip()
                    break

            if not key:
                client_socket.close()
                return

            accept_key = base64.b64encode(
                hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
            ).decode()

            response = (
                'HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\n'
                'Connection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept_key}\r\n\r\n'
            )
            client_socket.send(response.encode())

            self.clients.append(client_socket)
            print(f"[PlexusPro] Client connected from {address}")

            if self.on_connect:
                self.on_connect(client_socket)

            while self.running:
                try:
                    message = self._recv_frame(client_socket)
                    if message is None:
                        break
                    if self.on_message:
                        self.on_message(client_socket, message)
                except:
                    break

        except Exception as e:
            print(f"[PlexusPro] Client error: {e}")
        finally:
            if client_socket in self.clients:
                self.clients.remove(client_socket)
            try:
                client_socket.close()
            except:
                pass
            if self.on_disconnect:
                self.on_disconnect(client_socket)
            print(f"[PlexusPro] Client disconnected")

    def _recv_frame(self, client_socket):
        try:
            header = client_socket.recv(2)
            if len(header) < 2:
                return None

            opcode = header[0] & 0x0F
            if opcode == 0x8:
                return None

            masked = header[1] & 0x80
            payload_len = header[1] & 0x7F

            if payload_len == 126:
                payload_len = struct.unpack('>H', client_socket.recv(2))[0]
            elif payload_len == 127:
                payload_len = struct.unpack('>Q', client_socket.recv(8))[0]

            mask = client_socket.recv(4) if masked else None
            payload = client_socket.recv(payload_len)

            if masked and mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))

            return payload.decode('utf-8')
        except:
            return None

    def send(self, client_socket, message):
        try:
            payload = message.encode('utf-8')
            frame = bytearray()
            frame.append(0x81)

            if len(payload) <= 125:
                frame.append(len(payload))
            elif len(payload) <= 65535:
                frame.append(126)
                frame.extend(struct.pack('>H', len(payload)))
            else:
                frame.append(127)
                frame.extend(struct.pack('>Q', len(payload)))

            frame.extend(payload)
            client_socket.send(bytes(frame))
        except Exception as e:
            print(f"[PlexusPro] Send error: {e}")

    def broadcast(self, message, exclude=None):
        for client in self.clients[:]:
            if client != exclude:
                self.send(client, message)


# ============================================================================
# SYNC PROTOCOL
# ============================================================================

def blender_to_web_point(point):
    """Convert Blender Z-up to Web Y-up: (x, y, z) -> (x, z, y)"""
    if hasattr(point, 'x'):
        return [point.x, point.z, point.y]
    return [point[0], point[2], point[1]]


def web_to_blender_point(point):
    """Convert Web Y-up to Blender Z-up: (x, y, z) -> (x, z, y)"""
    if isinstance(point, dict):
        return Vector((point.get('x', 0), point.get('z', 0), point.get('y', 0)))
    return Vector((point[0], point[2], point[1]))


# Param name mapping
PARAM_TO_WEB = {
    'point_count': 'pointCount',
    'shape': 'shape',
    'distribution': 'distribution',
    'size': 'size',
    'seed': 'seed',
    'max_distance': 'maxDistance',
    'min_distance': 'minDistance',
    'probability': 'probability',
    'connection_mode': 'connectionMode',
    'nearest_count': 'nearestCount',
}

PARAM_TO_BLENDER = {v: k for k, v in PARAM_TO_WEB.items()}


# ============================================================================
# GLOBAL STATE
# ============================================================================

_ws_server = None
_ws_thread = None
_engine = PlexusEngine()
_suppress_sync = False


def get_current_params(context):
    """Get current parameters from scene properties."""
    props = context.scene.plexuspro
    return {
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
    }


def create_full_sync_message(context):
    """Create fullSync message for web."""
    params = get_current_params(context)

    # Convert params to web format
    web_params = {}
    for key, value in params.items():
        web_key = PARAM_TO_WEB.get(key, key)
        if isinstance(value, str):
            web_params[web_key] = value.lower()
        else:
            web_params[web_key] = value

    # Convert points to web format (Y-up)
    web_points = [blender_to_web_point(p) for p in _engine.points]

    # Connections
    web_connections = [[c[0], c[1]] for c in _engine.connections]

    return json.dumps({
        'type': 'fullSync',
        'version': '2.0',
        'timestamp': int(time.time() * 1000),
        'source': 'blender',
        'state': web_params,
        'points': web_points,
        'connections': web_connections,
        'customOffsets': [],
        'morph': {},
        'effectors': []
    })


def broadcast_param_change(param, value):
    """Broadcast parameter change to web."""
    global _suppress_sync
    if _suppress_sync or not _ws_server or not _ws_server.clients:
        return

    web_param = PARAM_TO_WEB.get(param, param)
    if isinstance(value, str):
        value = value.lower()

    message = json.dumps({
        'type': 'paramChange',
        'version': '2.0',
        'timestamp': int(time.time() * 1000),
        'source': 'blender',
        'param': web_param,
        'value': value
    })
    _ws_server.broadcast(message)


def broadcast_full_sync():
    """Broadcast full sync to all clients."""
    global _suppress_sync
    if _suppress_sync or not _ws_server or not _ws_server.clients:
        return

    message = create_full_sync_message(bpy.context)
    _ws_server.broadcast(message)


# ============================================================================
# PROPERTIES WITH SYNC
# ============================================================================

def update_and_sync(self, context):
    """Called when a parameter changes - regenerate and sync."""
    global _engine, _suppress_sync

    if _suppress_sync:
        return

    # Regenerate plexus
    params = get_current_params(context)
    _engine.generate(params)

    # Sync to web
    broadcast_full_sync()

    # Update viewport
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            area.tag_redraw()


class PlexusProProps(PropertyGroup):
    # Generation
    seed: IntProperty(
        name="Seed", default=0, min=0, max=99999,
        update=update_and_sync
    )
    point_count: IntProperty(
        name="Points", default=50, min=2, max=1000,
        update=update_and_sync
    )
    shape: EnumProperty(
        name="Shape",
        items=[
            ('SPHERE', 'Sphere', ''),
            ('CUBE', 'Cube', ''),
            ('GRID', 'Grid', ''),
            ('TORUS', 'Torus', ''),
            ('CYLINDER', 'Cylinder', ''),
            ('HELIX', 'Helix', ''),
        ],
        default='SPHERE',
        update=update_and_sync
    )
    distribution: EnumProperty(
        name="Distribution",
        items=[
            ('RANDOM', 'Random', ''),
            ('UNIFORM', 'Uniform', ''),
        ],
        default='RANDOM',
        update=update_and_sync
    )
    size: FloatProperty(
        name="Size", default=5.0, min=0.1, max=100.0,
        update=update_and_sync
    )

    # Connections
    connection_mode: EnumProperty(
        name="Mode",
        items=[
            ('DISTANCE', 'Distance', ''),
            ('NEAREST', 'Nearest', ''),
        ],
        default='DISTANCE',
        update=update_and_sync
    )
    max_distance: FloatProperty(
        name="Max Distance", default=2.0, min=0.0, max=50.0,
        update=update_and_sync
    )
    min_distance: FloatProperty(
        name="Min Distance", default=0.0, min=0.0, max=50.0,
        update=update_and_sync
    )
    probability: FloatProperty(
        name="Probability", default=1.0, min=0.0, max=1.0,
        update=update_and_sync
    )
    nearest_count: IntProperty(
        name="Nearest Count", default=3, min=1, max=20,
        update=update_and_sync
    )

    # WebSocket
    ws_port: IntProperty(
        name="Port", default=8765, min=1024, max=65535
    )
    ws_running: BoolProperty(
        name="Server Running", default=False
    )
    ws_auto_sync: BoolProperty(
        name="Auto Sync", default=True,
        description="Automatically sync changes to web"
    )


# ============================================================================
# OPERATORS
# ============================================================================

class PLEXUSPRO_OT_Generate(Operator):
    """Generate plexus"""
    bl_idname = "plexuspro.generate"
    bl_label = "Generate"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        global _engine
        params = get_current_params(context)
        result = _engine.generate(params)

        self.report({'INFO'}, f"Generated {len(result['points'])} points, {len(result['connections'])} connections")

        # Sync to web
        broadcast_full_sync()

        return {'FINISHED'}


class PLEXUSPRO_OT_CreateMesh(Operator):
    """Create mesh from plexus"""
    bl_idname = "plexuspro.create_mesh"
    bl_label = "Create Mesh"
    bl_options = {'REGISTER', 'UNDO'}

    def execute(self, context):
        global _engine

        if not _engine.points:
            self.report({'WARNING'}, "Generate plexus first")
            return {'CANCELLED'}

        # Create mesh
        mesh = bpy.data.meshes.new("Plexus")
        obj = bpy.data.objects.new("Plexus", mesh)
        context.collection.objects.link(obj)

        bm = bmesh.new()

        # Add vertices
        verts = [bm.verts.new(p) for p in _engine.points]
        bm.verts.ensure_lookup_table()

        # Add edges
        for i, j, dist in _engine.connections:
            try:
                bm.edges.new((verts[i], verts[j]))
            except:
                pass

        bm.to_mesh(mesh)
        bm.free()

        self.report({'INFO'}, f"Created mesh with {len(_engine.points)} verts, {len(_engine.connections)} edges")
        return {'FINISHED'}


class PLEXUSPRO_OT_StartServer(Operator):
    """Start WebSocket server"""
    bl_idname = "plexuspro.start_server"
    bl_label = "Start Server"
    bl_options = {'REGISTER'}

    def execute(self, context):
        global _ws_server, _ws_thread, _suppress_sync

        props = context.scene.plexuspro

        if props.ws_running:
            self.report({'WARNING'}, "Server already running")
            return {'CANCELLED'}

        def on_message(client, message):
            global _suppress_sync
            try:
                data = json.loads(message)
                msg_type = data.get('type', '')

                print(f"[PlexusPro] Received: {msg_type}")

                if msg_type == 'requestSync':
                    # Send full sync
                    msg = create_full_sync_message(bpy.context)
                    _ws_server.send(client, msg)
                    print("[PlexusPro] Sent fullSync")

                elif msg_type == 'paramChange':
                    # Apply param from web
                    web_param = data.get('param', '')
                    value = data.get('value')
                    blender_param = PARAM_TO_BLENDER.get(web_param, web_param)

                    if hasattr(props, blender_param):
                        _suppress_sync = True
                        if isinstance(value, str):
                            value = value.upper()
                        setattr(props, blender_param, value)
                        _suppress_sync = False

                        # Regenerate
                        params = get_current_params(bpy.context)
                        _engine.generate(params)

                        print(f"[PlexusPro] Applied {blender_param} = {value}")

                elif msg_type == 'fullSync':
                    # Apply full state from web
                    state = data.get('state', {})
                    _suppress_sync = True
                    for web_key, value in state.items():
                        blender_key = PARAM_TO_BLENDER.get(web_key, web_key)
                        if hasattr(props, blender_key):
                            if isinstance(value, str):
                                value = value.upper()
                            setattr(props, blender_key, value)
                    _suppress_sync = False

                    # Regenerate
                    params = get_current_params(bpy.context)
                    _engine.generate(params)
                    print("[PlexusPro] Applied fullSync from web")

            except Exception as e:
                print(f"[PlexusPro] Message error: {e}")
                import traceback
                traceback.print_exc()

        def on_connect(client):
            # Send welcome
            _ws_server.send(client, json.dumps({
                'type': 'welcome',
                'version': '2.0'
            }))
            print("[PlexusPro] Sent welcome")

            # Generate current state
            params = get_current_params(bpy.context)
            _engine.generate(params)

        _ws_server = SimpleWebSocketServer('localhost', props.ws_port)
        _ws_server.on_message = on_message
        _ws_server.on_connect = on_connect

        _ws_thread = threading.Thread(target=_ws_server.start, daemon=True)
        _ws_thread.start()

        props.ws_running = True
        self.report({'INFO'}, f"Server started on port {props.ws_port}")
        return {'FINISHED'}


class PLEXUSPRO_OT_StopServer(Operator):
    """Stop WebSocket server"""
    bl_idname = "plexuspro.stop_server"
    bl_label = "Stop Server"
    bl_options = {'REGISTER'}

    def execute(self, context):
        global _ws_server

        props = context.scene.plexuspro

        if not props.ws_running:
            self.report({'WARNING'}, "Server not running")
            return {'CANCELLED'}

        if _ws_server:
            _ws_server.stop()
            _ws_server = None

        props.ws_running = False
        self.report({'INFO'}, "Server stopped")
        return {'FINISHED'}


# ============================================================================
# PANELS
# ============================================================================

class PLEXUSPRO_PT_MainPanel(Panel):
    bl_label = "PlexusPro"
    bl_idname = "PLEXUSPRO_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'PlexusPro'

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexuspro

        # Generation
        box = layout.box()
        box.label(text="Generation", icon='MESH_DATA')
        box.prop(props, "seed")
        box.prop(props, "point_count")
        box.prop(props, "shape")
        box.prop(props, "distribution")
        box.prop(props, "size")

        # Connections
        box = layout.box()
        box.label(text="Connections", icon='OUTLINER_DATA_CURVES')
        box.prop(props, "connection_mode")
        box.prop(props, "max_distance")
        box.prop(props, "min_distance")
        if props.connection_mode == 'DISTANCE':
            box.prop(props, "probability")
        else:
            box.prop(props, "nearest_count")

        # Actions
        layout.separator()
        layout.operator("plexuspro.generate", icon='PLAY')
        layout.operator("plexuspro.create_mesh", icon='MESH_CUBE')

        # Stats
        if _engine.points:
            layout.label(text=f"Points: {len(_engine.points)} | Connections: {len(_engine.connections)}")


class PLEXUSPRO_PT_SyncPanel(Panel):
    bl_label = "Web Sync"
    bl_idname = "PLEXUSPRO_PT_sync"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'PlexusPro'

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexuspro

        if props.ws_running:
            row = layout.row()
            row.label(text="Server Running", icon='CHECKMARK')

            num_clients = len(_ws_server.clients) if _ws_server else 0
            layout.label(text=f"Clients: {num_clients}", icon='USER')

            layout.prop(props, "ws_auto_sync")
            layout.operator("plexuspro.stop_server", text="Stop Server", icon='CANCEL')
        else:
            layout.label(text="Server Stopped", icon='X')
            layout.prop(props, "ws_port")
            layout.operator("plexuspro.start_server", text="Start Server", icon='PLAY')

        layout.separator()
        layout.label(text="Open in browser:")
        layout.label(text="sean4e.github.io/PlexusPro")


# ============================================================================
# REGISTER
# ============================================================================

classes = [
    PlexusProProps,
    PLEXUSPRO_OT_Generate,
    PLEXUSPRO_OT_CreateMesh,
    PLEXUSPRO_OT_StartServer,
    PLEXUSPRO_OT_StopServer,
    PLEXUSPRO_PT_MainPanel,
    PLEXUSPRO_PT_SyncPanel,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.plexuspro = PointerProperty(type=PlexusProProps)
    print("[PlexusPro] Registered - Ready to sync!")


def unregister():
    global _ws_server

    if _ws_server:
        _ws_server.stop()
        _ws_server = None

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    del bpy.types.Scene.plexuspro


if __name__ == "__main__":
    register()
