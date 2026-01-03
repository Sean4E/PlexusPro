bl_info = {
    "name": "Plexus Pro",
    "author": "4E Virtual Design",
    "version": (4, 5, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Plexus Pro",
    "description": "Professional particle network generator with realtime updates, morphing, and web sync",
    "doc_url": "https://4evirtualdesign.com/plexus-pro",
    "tracker_url": "https://4evirtualdesign.com/support",
    "category": "Animation",
}

import bpy
import bmesh
from mathutils import Vector, Matrix
from math import pi, sin, cos, acos, sqrt
import random
import time
import json
import threading
import queue
import socket
import struct
import hashlib
import base64
from bpy.props import (
    PointerProperty, FloatProperty, IntProperty, BoolProperty,
    EnumProperty, FloatVectorProperty, CollectionProperty, StringProperty
)
from bpy.types import PropertyGroup, Panel, Operator, UIList

# ============================================================================
# CONSTANTS
# ============================================================================

ADDON_NAME = "Plexus Pro"
VERSION = "4.5.0"

# Update throttling
_last_geo_update = 0
_last_mat_update = 0
_geo_pending = False
_mat_pending = False
_GEO_INTERVAL = 0.05
_MAT_INTERVAL = 0.016
_is_playing = False

# Morph state storage
_morph_start_positions = []
_morph_end_positions = []
_morph_original_positions = []
_morph_initialized = False
_custom_start_shape = []
_custom_end_shape = []
_point_vertex_offsets = []
_line_connections = []


# ============================================================================
# REALTIME UPDATE SYSTEM
# ============================================================================

def on_geometry_update(self, context):
    """Throttled geometry update - rebuilds plexus mesh"""
    global _last_geo_update, _geo_pending, _is_playing
    if _is_playing:
        return
    
    now = time.time()
    if now - _last_geo_update >= _GEO_INTERVAL:
        _last_geo_update = now
        _geo_pending = False
        _execute_geometry_update(context)
    elif not _geo_pending:
        _geo_pending = True
        bpy.app.timers.register(lambda: _deferred_geo_update(), first_interval=_GEO_INTERVAL)


def _deferred_geo_update():
    global _geo_pending, _last_geo_update
    if _geo_pending:
        _geo_pending = False
        _last_geo_update = time.time()
        try:
            _execute_geometry_update(bpy.context)
        except:
            pass
    return None


def _execute_geometry_update(context):
    """Execute the actual geometry rebuild"""
    if "Plexus" not in bpy.data.collections:
        return
    
    # Get props and regenerate
    props = context.scene.plexus_props
    
    # Find existing objects
    collection = bpy.data.collections["Plexus"]
    
    # Regenerate plexus
    bpy.ops.plexus.generate()
    
    # Sync to web if enabled
    server = get_server()
    if server.is_running and props.ws_auto_sync:
        server.send_to_web({
            'type': 'sync',
            'params': server._get_blender_state()
        })
    
    _refresh_viewport(context)


def on_material_update(self, context):
    """Fast material update - only updates materials, not geometry"""
    global _last_mat_update, _mat_pending, _is_playing
    if _is_playing:
        return
    
    now = time.time()
    if now - _last_mat_update >= _MAT_INTERVAL:
        _last_mat_update = now
        _mat_pending = False
        _execute_material_update(context)
    elif not _mat_pending:
        _mat_pending = True
        bpy.app.timers.register(lambda: _deferred_mat_update(), first_interval=_MAT_INTERVAL)


def _deferred_mat_update():
    global _mat_pending, _last_mat_update
    if _mat_pending:
        _mat_pending = False
        _last_mat_update = time.time()
        try:
            _execute_material_update(bpy.context)
        except:
            pass
    return None


def _execute_material_update(context):
    """Execute material updates without rebuilding geometry"""
    if "Plexus" not in bpy.data.collections:
        return
    
    props = context.scene.plexus_props
    collection = bpy.data.collections["Plexus"]
    
    # Update point material
    if "Plexus_Point_Mat" in bpy.data.materials:
        mat = bpy.data.materials["Plexus_Point_Mat"]
        update_emission_material(mat, props.point_color, props.point_emission)
    
    # Update line material
    if "Plexus_Line_Mat" in bpy.data.materials:
        mat = bpy.data.materials["Plexus_Line_Mat"]
        update_emission_material(mat, props.line_color, props.line_emission, props.line_opacity)
    
    # Sync to web if enabled
    server = get_server()
    if server.is_running and props.ws_auto_sync:
        server.send_to_web({
            'type': 'sync',
            'params': server._get_blender_state()
        })
    
    _refresh_viewport(context)


def update_emission_material(mat, color, emission, opacity=1.0):
    """Update an emission material's color and strength"""
    if not mat.use_nodes:
        return
    
    nodes = mat.node_tree.nodes
    for node in nodes:
        if node.type == 'EMISSION':
            node.inputs['Color'].default_value = (*color[:3], 1.0)
            node.inputs['Strength'].default_value = emission
        elif node.type == 'MIX_SHADER':
            # Update opacity via mix factor
            node.inputs['Fac'].default_value = opacity


def _refresh_viewport(context):
    """Force viewport redraw"""
    for area in context.screen.areas:
        if area.type == 'VIEW_3D':
            area.tag_redraw()


# ============================================================================
# FRAME CHANGE HANDLER
# ============================================================================

@bpy.app.handlers.persistent
def frame_change_handler(scene):
    """Called on frame change for morph animation playback"""
    global _is_playing
    props = scene.plexus_props
    
    if not props.enable_morph or not props.morph_auto:
        return
    
    _is_playing = True
    try:
        apply_morph_to_mesh(bpy.context)
    finally:
        _is_playing = False


@bpy.app.handlers.persistent
def load_handler(dummy):
    """Persist handler after file load"""
    pass


# ============================================================================
# EASING FUNCTIONS
# ============================================================================

def ease_linear(t):
    return t

def ease_in_quad(t):
    return t * t

def ease_out_quad(t):
    return 1 - (1 - t) * (1 - t)

def ease_in_out_quad(t):
    return 2 * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 2) / 2

def ease_in_cubic(t):
    return t * t * t

def ease_out_cubic(t):
    return 1 - pow(1 - t, 3)

def ease_in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2

def ease_elastic(t):
    if t == 0 or t == 1:
        return t
    return pow(2, -10 * t) * sin((t * 10 - 0.75) * (2 * pi) / 3) + 1

def ease_bounce(t):
    if t < 1 / 2.75:
        return 7.5625 * t * t
    elif t < 2 / 2.75:
        t -= 1.5 / 2.75
        return 7.5625 * t * t + 0.75
    elif t < 2.5 / 2.75:
        t -= 2.25 / 2.75
        return 7.5625 * t * t + 0.9375
    else:
        t -= 2.625 / 2.75
        return 7.5625 * t * t + 0.984375

EASING_FUNCTIONS = {
    'LINEAR': ease_linear,
    'EASE_IN': ease_in_quad,
    'EASE_OUT': ease_out_quad,
    'EASE_IN_OUT': ease_in_out_cubic,
    'ELASTIC': ease_elastic,
    'BOUNCE': ease_bounce,
}

def apply_easing(t, easing_type):
    return EASING_FUNCTIONS.get(easing_type, ease_linear)(t)


# ============================================================================
# MORPH SHAPE GENERATION
# ============================================================================

def generate_morph_shape(shape, count, size):
    """Generate target positions for a morph shape"""
    positions = []
    half = size / 2
    
    if shape == 'cube':
        for i in range(count):
            face = i % 6
            u = random.uniform(-1, 1) * half
            v = random.uniform(-1, 1) * half
            if face == 0: p = Vector((half, u, v))
            elif face == 1: p = Vector((-half, u, v))
            elif face == 2: p = Vector((u, half, v))
            elif face == 3: p = Vector((u, -half, v))
            elif face == 4: p = Vector((u, v, half))
            else: p = Vector((u, v, -half))
            positions.append(p)
    
    elif shape == 'sphere':
        for i in range(count):
            phi = random.uniform(0, 2 * pi)
            cos_theta = random.uniform(-1, 1)
            sin_theta = sqrt(1 - cos_theta * cos_theta)
            r = half
            positions.append(Vector((
                r * sin_theta * cos(phi),
                r * sin_theta * sin(phi),
                r * cos_theta
            )))
    
    elif shape == 'grid':
        n = int(count ** (1/3)) + 1
        spacing = size / max(n - 1, 1)
        idx = 0
        for x in range(n):
            for y in range(n):
                for z in range(n):
                    if idx >= count:
                        break
                    positions.append(Vector((
                        (x - n/2 + 0.5) * spacing,
                        (y - n/2 + 0.5) * spacing,
                        (z - n/2 + 0.5) * spacing
                    )))
                    idx += 1
    
    elif shape == 'torus':
        R = half * 0.7
        r = half * 0.3
        for i in range(count):
            u = random.uniform(0, 2 * pi)
            v = random.uniform(0, 2 * pi)
            positions.append(Vector((
                (R + r * cos(v)) * cos(u),
                (R + r * cos(v)) * sin(u),
                r * sin(v)
            )))
    
    elif shape == 'spiral':
        for i in range(count):
            t = i / max(count - 1, 1)
            angle = t * 6 * pi
            radius = half * (0.2 + t * 0.8)
            height = (t - 0.5) * size
            positions.append(Vector((
                radius * cos(angle),
                radius * sin(angle),
                height
            )))
    
    elif shape == 'cylinder':
        for i in range(count):
            angle = random.uniform(0, 2 * pi)
            height = random.uniform(-half, half)
            positions.append(Vector((
                half * 0.5 * cos(angle),
                half * 0.5 * sin(angle),
                height
            )))
    
    elif shape == 'cone':
        for i in range(count):
            t = random.uniform(0, 1)
            angle = random.uniform(0, 2 * pi)
            radius = half * 0.5 * (1 - t)
            height = t * size - half
            positions.append(Vector((
                radius * cos(angle),
                radius * sin(angle),
                height
            )))
    
    elif shape == 'helix':
        for i in range(count):
            t = i / max(count - 1, 1)
            angle = t * 8 * pi
            positions.append(Vector((
                half * 0.4 * cos(angle),
                half * 0.4 * sin(angle),
                (t - 0.5) * size
            )))
    
    elif shape == 'wave':
        n = int(sqrt(count)) + 1
        for i in range(count):
            x = (i % n) / max(n - 1, 1) * size - half
            z = (i // n) / max(n - 1, 1) * size - half
            y = sin(x * 2) * cos(z * 2) * half * 0.3
            positions.append(Vector((x, y, z)))
    
    elif shape == 'random':
        for i in range(count):
            positions.append(Vector((
                random.uniform(-half, half),
                random.uniform(-half, half),
                random.uniform(-half, half)
            )))
    
    else:
        # Default to sphere
        return generate_morph_shape('sphere', count, size)
    
    # Ensure we have exactly count positions
    while len(positions) < count:
        positions.append(positions[-1].copy() if positions else Vector((0, 0, 0)))
    
    return positions[:count]


# ============================================================================
# MORPH INITIALIZATION AND APPLICATION
# ============================================================================

def init_morph_positions(props, current_points):
    """Initialize morph start and end positions"""
    global _morph_start_positions, _morph_end_positions, _morph_original_positions, _morph_initialized
    global _custom_start_shape, _custom_end_shape
    
    count = len(current_points)
    size = props.volume_size
    
    # Store original positions
    if not _morph_original_positions:
        _morph_original_positions = [p.copy() for p in current_points]
    
    # Generate start positions
    if props.morph_from == 'current':
        _morph_start_positions = [p.copy() for p in current_points]
    elif props.morph_from == 'custom':
        if _custom_start_shape:
            _morph_start_positions = [p.copy() for p in _custom_start_shape]
        else:
            _morph_start_positions = [p.copy() for p in current_points]
            print("Warning: No custom start shape captured, using current positions")
    else:
        _morph_start_positions = generate_morph_shape(props.morph_from, count, size)
    
    # Generate end positions
    if props.morph_target == 'custom':
        if _custom_end_shape:
            _morph_end_positions = [p.copy() for p in _custom_end_shape]
        else:
            _morph_end_positions = generate_morph_shape('sphere', count, size)
            print("Warning: No custom end shape captured, using sphere")
    else:
        _morph_end_positions = generate_morph_shape(props.morph_target, count, size)
    
    _morph_initialized = True


def apply_morph_to_mesh(context):
    """Apply morphing to the Plexus mesh"""
    global _morph_start_positions, _morph_end_positions, _morph_initialized
    
    props = context.scene.plexus_props
    if not props.enable_morph:
        return
    
    if "Plexus" not in bpy.data.collections:
        return
    
    collection = bpy.data.collections["Plexus"]
    points_obj = None
    lines_obj = None
    
    for obj in collection.objects:
        if obj.name == "Plexus_Points":
            points_obj = obj
        elif obj.name == "Plexus_Lines":
            lines_obj = obj
    
    if not points_obj or not points_obj.data:
        return
    
    # Initialize if needed
    if not _morph_initialized or not _morph_start_positions:
        current_points = extract_point_centers(points_obj.data, props)
        if not current_points:
            return
        init_morph_positions(props, current_points)
    
    # Calculate progress
    if props.morph_auto:
        frame = context.scene.frame_current
        duration = props.morph_duration
        
        if props.morph_pingpong:
            cycle = (frame % (duration * 2)) / (duration * 2)
            progress = cycle * 2 if cycle < 0.5 else 2 - cycle * 2
        else:
            progress = (frame % duration) / duration
    else:
        progress = props.morph_progress
    
    # Apply easing
    eased = apply_easing(progress, props.morph_easing)
    
    # Apply to mesh
    apply_interpolated_positions(points_obj, lines_obj, eased, props)


def extract_point_centers(mesh, props):
    """Extract center positions of instanced points"""
    if props.point_type == 'CUBE':
        verts_per_point = 8
    elif props.point_type == 'TETRA':
        verts_per_point = 4
    elif props.point_type == 'OCTA':
        verts_per_point = 6
    else:
        verts_per_point = 12
    
    centers = []
    verts = mesh.vertices
    
    for i in range(0, len(verts), verts_per_point):
        if i + verts_per_point <= len(verts):
            center = Vector((0, 0, 0))
            for j in range(verts_per_point):
                center += verts[i + j].co
            center /= verts_per_point
            centers.append(center)
    
    return centers


def apply_interpolated_positions(points_obj, lines_obj, t, props):
    """Apply interpolated morph positions to mesh vertices"""
    global _morph_start_positions, _morph_end_positions, _point_vertex_offsets
    
    if not _morph_start_positions or not _morph_end_positions:
        return
    
    mesh = points_obj.data
    
    if props.point_type == 'CUBE':
        verts_per_point = 8
    elif props.point_type == 'TETRA':
        verts_per_point = 4
    elif props.point_type == 'OCTA':
        verts_per_point = 6
    else:
        verts_per_point = 12
    
    num_points = min(len(_morph_start_positions), len(_morph_end_positions))
    
    # Initialize vertex offsets on first run
    if not _point_vertex_offsets and num_points > 0:
        _point_vertex_offsets = []
        for i in range(num_points):
            base_idx = i * verts_per_point
            if base_idx + verts_per_point <= len(mesh.vertices):
                center = Vector((0, 0, 0))
                for j in range(verts_per_point):
                    center += mesh.vertices[base_idx + j].co
                center /= verts_per_point
                
                offsets = []
                for j in range(verts_per_point):
                    offset = mesh.vertices[base_idx + j].co - center
                    offsets.append(offset.copy())
                _point_vertex_offsets.append(offsets)
    
    # Apply interpolated positions
    for i in range(num_points):
        if i >= len(_point_vertex_offsets):
            break
        
        start = _morph_start_positions[i]
        end = _morph_end_positions[i]
        
        new_center = Vector((
            start.x + (end.x - start.x) * t,
            start.y + (end.y - start.y) * t,
            start.z + (end.z - start.z) * t
        ))
        
        base_idx = i * verts_per_point
        offsets = _point_vertex_offsets[i]
        
        if base_idx + verts_per_point <= len(mesh.vertices):
            for j in range(verts_per_point):
                if j < len(offsets):
                    mesh.vertices[base_idx + j].co = new_center + offsets[j]
    
    mesh.update()
    
    # Update lines
    if lines_obj and lines_obj.data:
        update_lines_for_morph(lines_obj, _morph_start_positions, _morph_end_positions, t, props)


def update_lines_for_morph(lines_obj, start_pos, end_pos, t, props):
    """Update line mesh to follow morphed point positions"""
    global _line_connections
    
    if not _line_connections:
        return
    
    connections = _line_connections
    segments = 4
    radius = props.line_thickness / 2
    
    mesh = lines_obj.data
    verts = mesh.vertices
    verts_per_line = segments * 2
    
    for line_idx, conn in enumerate(connections):
        i, j = int(conn[0]), int(conn[1])
        
        if i < len(start_pos) and i < len(end_pos) and j < len(start_pos) and j < len(end_pos):
            p1 = Vector((
                start_pos[i].x + (end_pos[i].x - start_pos[i].x) * t,
                start_pos[i].y + (end_pos[i].y - start_pos[i].y) * t,
                start_pos[i].z + (end_pos[i].z - start_pos[i].z) * t
            ))
            p2 = Vector((
                start_pos[j].x + (end_pos[j].x - start_pos[j].x) * t,
                start_pos[j].y + (end_pos[j].y - start_pos[j].y) * t,
                start_pos[j].z + (end_pos[j].z - start_pos[j].z) * t
            ))
        else:
            continue
        
        direction = p2 - p1
        length = direction.length
        if length < 0.001:
            continue
        direction.normalize()
        
        if abs(direction.z) < 0.99:
            perp = direction.cross(Vector((0, 0, 1)))
        else:
            perp = direction.cross(Vector((1, 0, 0)))
        perp.normalize()
        perp2 = direction.cross(perp)
        
        base_idx = line_idx * verts_per_line
        
        for end_idx in [0, 1]:
            center = p1 if end_idx == 0 else p2
            for s in range(segments):
                vert_idx = base_idx + end_idx * segments + s
                if vert_idx < len(verts):
                    angle = 2 * pi * s / segments
                    offset = perp * cos(angle) * radius + perp2 * sin(angle) * radius
                    verts[vert_idx].co = center + offset
    
    mesh.update()


def reset_morph_init():
    """Reset morph initialization"""
    global _morph_initialized, _point_vertex_offsets
    _morph_initialized = False
    _point_vertex_offsets = []


# ============================================================================
# WEBSOCKET SERVER
# ============================================================================

class WebSocketServer:
    """Lightweight WebSocket server for web sync"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self.server_socket = None
        self.clients = []
        self.running = False
        self.thread = None
        self.message_queue = queue.Queue()
        self.port = 8765
        self._initialized = True
        self._suppress_send = False
        self.is_running = False
    
    def start(self, port=8765):
        if self.running:
            return True, f"Server already running on port {self.port}"
        
        self.port = port
        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('0.0.0.0', port))
            self.server_socket.listen(5)
            self.server_socket.settimeout(1.0)
            
            self.running = True
            self.is_running = True
            self.thread = threading.Thread(target=self._server_loop, daemon=True)
            self.thread.start()
            
            return True, f"Server started on port {port}"
        except Exception as e:
            return False, str(e)
    
    def stop(self):
        self.running = False
        self.is_running = False
        
        for client, _ in self.clients:
            try:
                client.close()
            except:
                pass
        self.clients = []
        
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
            self.server_socket = None
        
        return True, "Server stopped"
    
    def _server_loop(self):
        while self.running:
            try:
                client_socket, address = self.server_socket.accept()
                self._handle_handshake(client_socket)
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"Server error: {e}")
                break
    
    def _handle_handshake(self, client_socket):
        try:
            data = client_socket.recv(4096).decode()
            if 'Upgrade: websocket' not in data:
                client_socket.close()
                return
            
            key = None
            for line in data.split('\r\n'):
                if line.startswith('Sec-WebSocket-Key:'):
                    key = line.split(':')[1].strip()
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
            
            self.clients.append((client_socket, 'web'))
            
            threading.Thread(target=self._client_loop, args=(client_socket,), daemon=True).start()
            
        except Exception as e:
            print(f"Handshake error: {e}")
            try:
                client_socket.close()
            except:
                pass
    
    def _client_loop(self, client_socket):
        while self.running:
            try:
                data = client_socket.recv(4096)
                if not data:
                    break
                
                message = self._decode_ws_frame(data)
                if message:
                    self.message_queue.put(message)
                    
            except Exception as e:
                break
        
        self.clients = [(c, t) for c, t in self.clients if c != client_socket]
        try:
            client_socket.close()
        except:
            pass
    
    def _decode_ws_frame(self, data):
        if len(data) < 2:
            return None
        
        fin = (data[0] >> 7) & 1
        opcode = data[0] & 0x0F
        
        if opcode == 0x8:
            return None
        
        masked = (data[1] >> 7) & 1
        payload_len = data[1] & 0x7F
        
        offset = 2
        if payload_len == 126:
            payload_len = struct.unpack('>H', data[2:4])[0]
            offset = 4
        elif payload_len == 127:
            payload_len = struct.unpack('>Q', data[2:10])[0]
            offset = 10
        
        if masked:
            mask = data[offset:offset+4]
            offset += 4
            payload = bytearray(data[offset:offset+payload_len])
            for i in range(len(payload)):
                payload[i] ^= mask[i % 4]
            return payload.decode('utf-8')
        else:
            return data[offset:offset+payload_len].decode('utf-8')
    
    def _encode_ws_frame(self, message):
        payload = message.encode('utf-8')
        length = len(payload)
        
        if length <= 125:
            header = bytes([0x81, length])
        elif length <= 65535:
            header = bytes([0x81, 126]) + struct.pack('>H', length)
        else:
            header = bytes([0x81, 127]) + struct.pack('>Q', length)
        
        return header + payload
    
    def send_to_web(self, data):
        if self._suppress_send:
            return
        
        message = json.dumps(data)
        frame = self._encode_ws_frame(message)
        
        for client, client_type in self.clients[:]:
            if client_type == 'web':
                try:
                    client.send(frame)
                except:
                    self.clients.remove((client, client_type))
    
    def _get_blender_state(self):
        props = bpy.context.scene.plexus_props
        return {
            'pointCount': props.point_count,
            'sourceMode': props.volume_shape,
            'distributionMode': props.distribution_mode,
            'volumeSize': props.volume_size,
            'maxDistance': props.max_distance,
            'minDistance': props.min_distance,
            'probability': props.probability,
            'pointSize': props.point_size,
            'pointColor': '#{:02x}{:02x}{:02x}'.format(
                int(props.point_color[0] * 255),
                int(props.point_color[1] * 255),
                int(props.point_color[2] * 255)
            ),
            'pointEmission': props.point_emission,
            'lineThickness': props.line_thickness,
            'lineColor': '#{:02x}{:02x}{:02x}'.format(
                int(props.line_color[0] * 255),
                int(props.line_color[1] * 255),
                int(props.line_color[2] * 255)
            ),
            'lineEmission': props.line_emission,
            'lineOpacity': props.line_opacity,
            'seed': props.seed,
        }


# Singleton accessor
def get_server():
    return WebSocketServer()


# ============================================================================
# PROPERTY GROUP
# ============================================================================

class PlexusProperties(PropertyGroup):
    """Main Plexus Pro properties with realtime updates"""
    
    # ==================== SOURCE ====================
    volume_shape: EnumProperty(
        name="Volume Shape",
        items=[
            ('CUBE', "Cube", "Cubic volume", 'MESH_CUBE', 0),
            ('SPHERE', "Sphere", "Spherical volume", 'MESH_UVSPHERE', 1),
            ('CYLINDER', "Cylinder", "Cylindrical volume", 'MESH_CYLINDER', 2),
            ('TORUS', "Torus", "Torus shape", 'MESH_TORUS', 3),
            ('GRID', "Grid", "3D Grid", 'MESH_GRID', 4),
        ],
        default='SPHERE',
        update=on_geometry_update,
        description="Shape of the generation volume"
    )
    
    distribution_mode: EnumProperty(
        name="Distribution",
        items=[
            ('RANDOM', "Random", "Random distribution", 'FORCE_TURBULENCE', 0),
            ('UNIFORM', "Uniform", "Even distribution", 'LIGHTPROBE_GRID', 1),
            ('SURFACE', "Surface", "Surface only", 'SURFACE_DATA', 2),
        ],
        default='SURFACE',
        update=on_geometry_update,
        description="How points are distributed"
    )
    
    point_count: IntProperty(
        name="Point Count",
        default=50, min=3, max=2000,
        update=on_geometry_update,
        description="Number of points to generate",
        options={'ANIMATABLE'}
    )
    
    volume_size: FloatProperty(
        name="Volume Size",
        default=5.0, min=0.1, max=50.0,
        update=on_geometry_update,
        description="Size of the generation volume",
        options={'ANIMATABLE'}
    )
    
    seed: IntProperty(
        name="Seed",
        default=0, min=0, max=10000,
        update=on_geometry_update,
        description="Random seed for generation",
        options={'ANIMATABLE'}
    )
    
    # ==================== CONNECTIONS ====================
    connection_mode: EnumProperty(
        name="Connection Mode",
        items=[
            ('DISTANCE', "Distance", "Connect within max distance"),
            ('NEAREST', "Nearest N", "Connect to N nearest"),
        ],
        default='DISTANCE',
        update=on_geometry_update,
        description="How connections are determined"
    )
    
    max_distance: FloatProperty(
        name="Max Distance",
        default=2.0, min=0.01, max=20.0,
        update=on_geometry_update,
        description="Maximum connection distance",
        options={'ANIMATABLE'}
    )
    
    min_distance: FloatProperty(
        name="Min Distance",
        default=0.0, min=0.0, max=10.0,
        update=on_geometry_update,
        description="Minimum connection distance",
        options={'ANIMATABLE'}
    )
    
    nearest_count: IntProperty(
        name="Nearest Count",
        default=3, min=1, max=20,
        update=on_geometry_update,
        description="Number of nearest neighbors to connect"
    )
    
    probability: FloatProperty(
        name="Probability",
        default=1.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_geometry_update,
        description="Connection probability",
        options={'ANIMATABLE'}
    )
    
    # ==================== POINTS ====================
    enable_points: BoolProperty(
        name="Enable Points",
        default=True,
        update=on_geometry_update,
        description="Generate point geometry"
    )
    
    point_type: EnumProperty(
        name="Point Type",
        items=[
            ('ICOSPHERE', "Icosphere", "Icosphere shape"),
            ('CUBE', "Cube", "Cube shape"),
            ('TETRA', "Tetrahedron", "Tetrahedron shape"),
            ('OCTA', "Octahedron", "Octahedron shape"),
        ],
        default='ICOSPHERE',
        update=on_geometry_update,
        description="Shape of each point"
    )
    
    point_size: FloatProperty(
        name="Point Size",
        default=0.08, min=0.001, max=2.0,
        update=on_geometry_update,
        description="Size of each point",
        options={'ANIMATABLE'}
    )
    
    point_color: FloatVectorProperty(
        name="Point Color",
        subtype='COLOR',
        size=3,
        default=(0.0, 0.94, 1.0),
        min=0.0, max=1.0,
        update=on_material_update,
        description="Point color",
        options={'ANIMATABLE'}
    )
    
    point_emission: FloatProperty(
        name="Point Emission",
        default=0.8, min=0.0, max=50.0,
        update=on_material_update,
        description="Point emission strength",
        options={'ANIMATABLE'}
    )
    
    # ==================== LINES ====================
    enable_lines: BoolProperty(
        name="Enable Lines",
        default=True,
        update=on_geometry_update,
        description="Generate line geometry"
    )
    
    line_thickness: FloatProperty(
        name="Line Thickness",
        default=0.01, min=0.001, max=0.5,
        update=on_geometry_update,
        description="Thickness of lines",
        options={'ANIMATABLE'}
    )
    
    line_color: FloatVectorProperty(
        name="Line Color",
        subtype='COLOR',
        size=3,
        default=(0.0, 0.94, 1.0),
        min=0.0, max=1.0,
        update=on_material_update,
        description="Line color",
        options={'ANIMATABLE'}
    )
    
    line_emission: FloatProperty(
        name="Line Emission",
        default=0.3, min=0.0, max=20.0,
        update=on_material_update,
        description="Line emission strength",
        options={'ANIMATABLE'}
    )
    
    line_opacity: FloatProperty(
        name="Line Opacity",
        default=0.5, min=0.0, max=1.0,
        subtype='FACTOR',
        update=on_material_update,
        description="Line opacity",
        options={'ANIMATABLE'}
    )
    
    # ==================== TRANSFORM ====================
    global_scale: FloatProperty(
        name="Global Scale",
        default=1.0, min=0.01, max=10.0,
        update=on_geometry_update,
        description="Scale entire plexus",
        options={'ANIMATABLE'}
    )
    
    global_rotation: FloatProperty(
        name="Global Rotation",
        default=0.0,
        subtype='ANGLE',
        update=on_geometry_update,
        description="Rotate plexus around Z axis",
        options={'ANIMATABLE'}
    )
    
    # ==================== MORPH ====================
    enable_morph: BoolProperty(
        name="Enable Morph",
        default=False,
        update=lambda self, ctx: apply_morph_to_mesh(ctx) if self.enable_morph else None,
        description="Enable shape morphing"
    )
    
    morph_from: EnumProperty(
        name="From Shape",
        items=[
            ('current', "Current", "Current plexus shape"),
            ('custom', "Custom ✏️", "User-captured custom shape"),
            ('cube', "Cube", "Cube shape"),
            ('sphere', "Sphere", "Sphere shape"),
            ('grid', "Grid", "Grid shape"),
            ('torus', "Torus", "Torus shape"),
            ('spiral', "Spiral", "Spiral shape"),
            ('cylinder', "Cylinder", "Cylinder shape"),
            ('helix', "Helix", "Helix shape"),
            ('random', "Random", "Random positions"),
        ],
        default='current',
        update=lambda self, ctx: reset_morph_init(),
        description="Starting shape for morph"
    )
    
    morph_target: EnumProperty(
        name="To Shape",
        items=[
            ('custom', "Custom ✏️", "User-captured custom shape"),
            ('cube', "Cube", "Morph to cube"),
            ('sphere', "Sphere", "Morph to sphere"),
            ('grid', "Grid", "Morph to grid"),
            ('torus', "Torus", "Morph to torus"),
            ('spiral', "Spiral", "Morph to spiral"),
            ('cylinder', "Cylinder", "Morph to cylinder"),
            ('helix', "Helix", "Morph to helix"),
            ('wave', "Wave", "Morph to wave"),
            ('random', "Random", "Random positions"),
        ],
        default='sphere',
        update=lambda self, ctx: reset_morph_init(),
        description="Target shape for morph"
    )
    
    morph_progress: FloatProperty(
        name="Progress",
        default=0.0, min=0.0, max=1.0,
        subtype='FACTOR',
        update=lambda self, ctx: apply_morph_to_mesh(ctx),
        description="Morph progress (0=start, 1=end)",
        options={'ANIMATABLE'}
    )
    
    morph_easing: EnumProperty(
        name="Easing",
        items=[
            ('LINEAR', "Linear", "No easing"),
            ('EASE_IN', "Ease In", "Start slow"),
            ('EASE_OUT', "Ease Out", "End slow"),
            ('EASE_IN_OUT', "Ease In/Out", "Smooth"),
            ('ELASTIC', "Elastic", "Bouncy overshoot"),
            ('BOUNCE', "Bounce", "Bouncy end"),
        ],
        default='EASE_IN_OUT',
        description="Easing function for morph"
    )
    
    morph_auto: BoolProperty(
        name="Auto Animate",
        default=False,
        description="Animate morph automatically on timeline"
    )
    
    morph_duration: IntProperty(
        name="Duration",
        default=60, min=10, max=1000,
        description="Duration in frames for auto morph"
    )
    
    morph_pingpong: BoolProperty(
        name="Ping Pong",
        default=True,
        description="Reverse direction at end"
    )
    
    # ==================== WEBSOCKET ====================
    ws_port: IntProperty(
        name="Port",
        default=8765, min=1024, max=65535,
        description="WebSocket server port"
    )
    
    ws_auto_sync: BoolProperty(
        name="Auto Sync",
        default=True,
        description="Automatically sync changes to web"
    )


# ============================================================================
# OPERATORS
# ============================================================================

class PLEXUS_OT_Generate(Operator):
    """Generate the Plexus effect"""
    bl_idname = "plexus.generate"
    bl_label = "Generate Plexus"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _morph_initialized, _point_vertex_offsets, _line_connections
        global _morph_start_positions, _morph_end_positions, _morph_original_positions
        
        # Reset morph state
        _morph_initialized = False
        _point_vertex_offsets = []
        _morph_start_positions = []
        _morph_end_positions = []
        _morph_original_positions = []
        
        props = context.scene.plexus_props
        
        # Generate points
        points = self.generate_points(props)
        
        # Generate connections
        connections = self.generate_connections(points, props)
        
        # Create mesh
        self.create_mesh(context, points, connections, props)
        
        # Sync to web
        server = get_server()
        if server.is_running and props.ws_auto_sync:
            server.send_to_web({
                'type': 'sync',
                'params': server._get_blender_state()
            })
        
        return {'FINISHED'}
    
    def generate_points(self, props):
        """Generate point positions"""
        random.seed(props.seed)
        points = []
        
        size = props.volume_size
        half = size / 2
        
        for i in range(props.point_count):
            if props.volume_shape == 'CUBE':
                if props.distribution_mode == 'UNIFORM':
                    n = int(props.point_count ** (1/3)) + 1
                    spacing = size / n
                    xi = i % n
                    yi = (i // n) % n
                    zi = i // (n * n)
                    p = Vector((
                        (xi - n/2 + 0.5) * spacing,
                        (yi - n/2 + 0.5) * spacing,
                        (zi - n/2 + 0.5) * spacing
                    ))
                elif props.distribution_mode == 'SURFACE':
                    side = random.randint(0, 5)
                    u, v = random.uniform(-half, half), random.uniform(-half, half)
                    if side == 0: p = Vector((half, u, v))
                    elif side == 1: p = Vector((-half, u, v))
                    elif side == 2: p = Vector((u, half, v))
                    elif side == 3: p = Vector((u, -half, v))
                    elif side == 4: p = Vector((u, v, half))
                    else: p = Vector((u, v, -half))
                else:
                    p = Vector((
                        random.uniform(-half, half),
                        random.uniform(-half, half),
                        random.uniform(-half, half)
                    ))
            
            elif props.volume_shape == 'SPHERE':
                if props.distribution_mode == 'SURFACE':
                    phi = random.uniform(0, 2 * pi)
                    cos_theta = random.uniform(-1, 1)
                    sin_theta = sqrt(1 - cos_theta * cos_theta)
                    r = half
                else:
                    phi = random.uniform(0, 2 * pi)
                    cos_theta = random.uniform(-1, 1)
                    sin_theta = sqrt(1 - cos_theta * cos_theta)
                    r = half * (random.random() ** (1/3))
                
                p = Vector((
                    r * sin_theta * cos(phi),
                    r * sin_theta * sin(phi),
                    r * cos_theta
                ))
            
            elif props.volume_shape == 'CYLINDER':
                angle = random.uniform(0, 2 * pi)
                height = random.uniform(-half, half)
                if props.distribution_mode == 'SURFACE':
                    r = half * 0.5
                else:
                    r = half * 0.5 * sqrt(random.random())
                p = Vector((r * cos(angle), r * sin(angle), height))
            
            elif props.volume_shape == 'TORUS':
                R = half * 0.6
                r = half * 0.25
                u = random.uniform(0, 2 * pi)
                v = random.uniform(0, 2 * pi)
                p = Vector((
                    (R + r * cos(v)) * cos(u),
                    (R + r * cos(v)) * sin(u),
                    r * sin(v)
                ))
            
            elif props.volume_shape == 'GRID':
                n = int(props.point_count ** (1/3)) + 1
                spacing = size / n
                xi = i % n
                yi = (i // n) % n
                zi = i // (n * n)
                p = Vector((
                    (xi - n/2 + 0.5) * spacing,
                    (yi - n/2 + 0.5) * spacing,
                    (zi - n/2 + 0.5) * spacing
                ))
            
            else:
                p = Vector((
                    random.uniform(-half, half),
                    random.uniform(-half, half),
                    random.uniform(-half, half)
                ))
            
            points.append(p)
        
        return points
    
    def generate_connections(self, points, props):
        """Generate connections between points"""
        connections = []
        random.seed(props.seed + 1000)
        n = len(points)
        
        if props.connection_mode == 'DISTANCE':
            for i in range(n):
                for j in range(i + 1, n):
                    dist = (points[i] - points[j]).length
                    if props.min_distance <= dist <= props.max_distance:
                        if random.random() <= props.probability:
                            connections.append((i, j, dist))
        
        elif props.connection_mode == 'NEAREST':
            for i in range(n):
                distances = []
                for j in range(n):
                    if i != j:
                        dist = (points[i] - points[j]).length
                        distances.append((j, dist))
                distances.sort(key=lambda x: x[1])
                
                for j, dist in distances[:props.nearest_count]:
                    key = tuple(sorted([i, j]))
                    if key not in [(c[0], c[1]) for c in connections]:
                        connections.append((key[0], key[1], dist))
        
        return connections
    
    def create_mesh(self, context, points, connections, props):
        """Create or update Plexus mesh"""
        global _line_connections
        
        # Get or create collection
        if "Plexus" in bpy.data.collections:
            collection = bpy.data.collections["Plexus"]
            for obj in collection.objects:
                bpy.data.objects.remove(obj, do_unlink=True)
        else:
            collection = bpy.data.collections.new("Plexus")
            context.scene.collection.children.link(collection)
        
        # Create points mesh
        if props.enable_points:
            points_mesh = self.create_points_mesh(points, props)
            points_obj = bpy.data.objects.new("Plexus_Points", points_mesh)
            collection.objects.link(points_obj)
            
            mat = self.get_or_create_material("Plexus_Point_Mat", props.point_color, props.point_emission)
            points_obj.data.materials.append(mat)
        
        # Create lines mesh
        if props.enable_lines and connections:
            _line_connections = [(c[0], c[1]) for c in connections]
            
            lines_mesh = self.create_lines_mesh(points, connections, props)
            lines_obj = bpy.data.objects.new("Plexus_Lines", lines_mesh)
            collection.objects.link(lines_obj)
            
            mat = self.get_or_create_material("Plexus_Line_Mat", props.line_color, props.line_emission, props.line_opacity)
            lines_obj.data.materials.append(mat)
        
        # Apply transforms
        for obj in collection.objects:
            obj.scale = Vector((props.global_scale,) * 3)
            obj.rotation_euler.z = props.global_rotation
    
    def create_points_mesh(self, points, props):
        """Create instanced points geometry"""
        bm = bmesh.new()
        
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
            s = props.point_size * 0.7
            bmesh.ops.create_icosphere(bm, subdivisions=0, radius=s)
        else:
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=props.point_size / 2)
        
        # Get base geometry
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
        
        # Smooth shading
        for poly in mesh.polygons:
            poly.use_smooth = True
        
        return mesh
    
    def create_lines_mesh(self, points, connections, props):
        """Create lines as cylinder geometry"""
        bm = bmesh.new()
        
        segments = 4
        
        for i, j, dist in connections:
            p1, p2 = points[i], points[j]
            
            direction = p2 - p1
            length = direction.length
            if length < 0.001:
                continue
            
            direction.normalize()
            
            radius = props.line_thickness / 2
            
            for end in [0, 1]:
                center = p1 if end == 0 else p2
                for s in range(segments):
                    angle = 2 * pi * s / segments
                    if abs(direction.z) < 0.99:
                        perp = direction.cross(Vector((0, 0, 1)))
                    else:
                        perp = direction.cross(Vector((1, 0, 0)))
                    perp.normalize()
                    perp2 = direction.cross(perp)
                    
                    offset = perp * cos(angle) * radius + perp2 * sin(angle) * radius
                    bm.verts.new(center + offset)
            
            bm.verts.ensure_lookup_table()
            n = len(bm.verts)
            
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
    
    def get_or_create_material(self, name, color, emission, opacity=1.0):
        """Get or create an emission material"""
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
            emission_node.inputs['Color'].default_value = (*color, 1.0)
            emission_node.inputs['Strength'].default_value = emission
            
            mat.node_tree.links.new(transparent.outputs[0], mix.inputs[1])
            mat.node_tree.links.new(emission_node.outputs[0], mix.inputs[2])
            mat.node_tree.links.new(mix.outputs[0], output.inputs[0])
            
            mat.blend_method = 'BLEND'
        else:
            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.location = (0, 0)
            emission_node.inputs['Color'].default_value = (*color, 1.0)
            emission_node.inputs['Strength'].default_value = emission
            
            mat.node_tree.links.new(emission_node.outputs[0], output.inputs[0])
        
        return mat


class PLEXUS_OT_StartServer(Operator):
    """Start WebSocket server"""
    bl_idname = "plexus.start_server"
    bl_label = "Start Server"
    
    def execute(self, context):
        props = context.scene.plexus_props
        server = get_server()
        success, message = server.start(props.ws_port)
        self.report({'INFO'} if success else {'ERROR'}, message)
        return {'FINISHED'}


class PLEXUS_OT_StopServer(Operator):
    """Stop WebSocket server"""
    bl_idname = "plexus.stop_server"
    bl_label = "Stop Server"
    
    def execute(self, context):
        server = get_server()
        success, message = server.stop()
        self.report({'INFO'}, message)
        return {'FINISHED'}


class PLEXUS_OT_CaptureStartShape(Operator):
    """Capture current point positions as custom START shape"""
    bl_idname = "plexus.capture_start_shape"
    bl_label = "Capture Start Shape"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _custom_start_shape, _morph_initialized, _point_vertex_offsets
        
        props = context.scene.plexus_props
        
        if "Plexus" not in bpy.data.collections:
            self.report({'WARNING'}, "No Plexus found - generate one first")
            return {'CANCELLED'}
        
        collection = bpy.data.collections["Plexus"]
        points_obj = None
        
        for obj in collection.objects:
            if obj.name == "Plexus_Points":
                points_obj = obj
                break
        
        if not points_obj or not points_obj.data:
            self.report({'WARNING'}, "No Plexus points mesh found")
            return {'CANCELLED'}
        
        current_points = extract_point_centers(points_obj.data, props)
        if not current_points:
            self.report({'WARNING'}, "Could not extract point positions")
            return {'CANCELLED'}
        
        _custom_start_shape = [p.copy() for p in current_points]
        _morph_initialized = False
        _point_vertex_offsets = []
        
        self.report({'INFO'}, f"Captured {len(_custom_start_shape)} points as custom START shape")
        return {'FINISHED'}


class PLEXUS_OT_CaptureEndShape(Operator):
    """Capture current point positions as custom END shape"""
    bl_idname = "plexus.capture_end_shape"
    bl_label = "Capture End Shape"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _custom_end_shape, _morph_initialized, _point_vertex_offsets
        
        props = context.scene.plexus_props
        
        if "Plexus" not in bpy.data.collections:
            self.report({'WARNING'}, "No Plexus found - generate one first")
            return {'CANCELLED'}
        
        collection = bpy.data.collections["Plexus"]
        points_obj = None
        
        for obj in collection.objects:
            if obj.name == "Plexus_Points":
                points_obj = obj
                break
        
        if not points_obj or not points_obj.data:
            self.report({'WARNING'}, "No Plexus points mesh found")
            return {'CANCELLED'}
        
        current_points = extract_point_centers(points_obj.data, props)
        if not current_points:
            self.report({'WARNING'}, "Could not extract point positions")
            return {'CANCELLED'}
        
        _custom_end_shape = [p.copy() for p in current_points]
        _morph_initialized = False
        _point_vertex_offsets = []
        
        self.report({'INFO'}, f"Captured {len(_custom_end_shape)} points as custom END shape")
        return {'FINISHED'}


# ============================================================================
# UI PANELS
# ============================================================================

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
        
        # Status
        if "Plexus" in bpy.data.collections:
            box = layout.box()
            row = box.row()
            row.label(text="● LIVE", icon='REC')
            row.label(text="Realtime Updates Active")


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
        
        layout.prop(props, "volume_shape", text="Shape")
        layout.prop(props, "distribution_mode", text="Distribution")
        layout.prop(props, "point_count")
        layout.prop(props, "volume_size")
        layout.prop(props, "seed")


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
        
        layout.prop(props, "connection_mode", text="Mode")
        layout.prop(props, "max_distance")
        layout.prop(props, "min_distance")
        if props.connection_mode == 'NEAREST':
            layout.prop(props, "nearest_count")
        layout.prop(props, "probability")


class PLEXUS_PT_Points(Panel):
    """Point geometry panel"""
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
        
        layout.prop(props, "point_type", text="Shape")
        layout.prop(props, "point_size")
        
        layout.separator()
        layout.label(text="Material:", icon='MATERIAL')
        layout.prop(props, "point_color", text="Color")
        layout.prop(props, "point_emission", text="Emission")


class PLEXUS_PT_Lines(Panel):
    """Line geometry panel"""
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
        
        layout.prop(props, "line_thickness")
        
        layout.separator()
        layout.label(text="Material:", icon='MATERIAL')
        layout.prop(props, "line_color", text="Color")
        layout.prop(props, "line_emission", text="Emission")
        layout.prop(props, "line_opacity", text="Opacity")


class PLEXUS_PT_Transform(Panel):
    """Transform panel"""
    bl_label = "Transform"
    bl_idname = "PLEXUS_PT_transform"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Plexus Pro"
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        self.layout.label(text="", icon='OBJECT_DATA')
    
    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        layout.use_property_decorate = True
        props = context.scene.plexus_props
        
        layout.prop(props, "global_scale")
        layout.prop(props, "global_rotation")


class PLEXUS_PT_Morph(Panel):
    """Shape morphing panel"""
    bl_label = "Shape Morphing"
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
        
        layout.prop(props, "morph_from", text="From")
        layout.prop(props, "morph_target", text="To")
        layout.prop(props, "morph_progress", slider=True)
        layout.prop(props, "morph_easing")
        
        layout.separator()
        
        # Auto animation
        box = layout.box()
        box.label(text="Auto Animation", icon='TIME')
        row = box.row(align=True)
        row.prop(props, "morph_auto", text="Enable", toggle=True)
        row.prop(props, "morph_pingpong", text="Ping Pong", toggle=True)
        box.prop(props, "morph_duration")
        
        layout.separator()
        
        # Custom shape capture
        box = layout.box()
        box.label(text="Custom Shapes", icon='EDITMODE_HLT')
        row = box.row(align=True)
        row.operator("plexus.capture_start_shape", text="Capture Start", icon='IMPORT')
        row.operator("plexus.capture_end_shape", text="Capture End", icon='EXPORT')
        
        # Status
        has_start = len(_custom_start_shape) > 0
        has_end = len(_custom_end_shape) > 0
        if has_start or has_end:
            status_row = box.row()
            status = ""
            if has_start:
                status += f"✓ Start ({len(_custom_start_shape)} pts)"
            if has_start and has_end:
                status += " | "
            if has_end:
                status += f"✓ End ({len(_custom_end_shape)} pts)"
            status_row.label(text=status)


class PLEXUS_PT_WebSync(Panel):
    """WebSocket sync panel"""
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
        server = get_server()
        
        # Status
        box = layout.box()
        if server.is_running:
            row = box.row()
            row.alert = True
            row.label(text="● CONNECTED", icon='LINKED')
            row.alert = False
            box.label(text=f"Port: {server.port}")
            box.label(text=f"Clients: {len(server.clients)}")
        else:
            box.label(text="○ Disconnected", icon='UNLINKED')
        
        # Controls
        layout.prop(props, "ws_port")
        layout.prop(props, "ws_auto_sync")
        
        row = layout.row(align=True)
        if server.is_running:
            row.operator("plexus.stop_server", text="Stop Server", icon='PAUSE')
        else:
            row.operator("plexus.start_server", text="Start Server", icon='PLAY')


# ============================================================================
# REGISTRATION
# ============================================================================

classes = [
    PlexusProperties,
    PLEXUS_OT_Generate,
    PLEXUS_OT_StartServer,
    PLEXUS_OT_StopServer,
    PLEXUS_OT_CaptureStartShape,
    PLEXUS_OT_CaptureEndShape,
    PLEXUS_PT_Main,
    PLEXUS_PT_Source,
    PLEXUS_PT_Connections,
    PLEXUS_PT_Points,
    PLEXUS_PT_Lines,
    PLEXUS_PT_Transform,
    PLEXUS_PT_Morph,
    PLEXUS_PT_WebSync,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    bpy.types.Scene.plexus_props = PointerProperty(type=PlexusProperties)
    
    # Register handlers
    if frame_change_handler not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(frame_change_handler)
    if load_handler not in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.append(load_handler)


def unregister():
    # Stop server
    get_server().stop()
    
    # Remove handlers
    if frame_change_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(frame_change_handler)
    if load_handler in bpy.app.handlers.load_post:
        bpy.app.handlers.load_post.remove(load_handler)
    
    del bpy.types.Scene.plexus_props
    
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)


if __name__ == "__main__":
    register()
