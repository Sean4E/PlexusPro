bl_info = {
    "name": "Plexus Pro",
    "author": "4E Virtual Design",
    "version": (4, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > N-Panel > Plexus Pro",
    "description": "Professional particle network generator with integrated WebSocket server for web sync",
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
VERSION = "4.0.0"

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
_custom_start_shape = []  # User-captured custom start shape
_custom_end_shape = []    # User-captured custom end shape
_point_vertex_offsets = []  # Original vertex offsets from point centers
_line_connections = []  # Store line connections for morph updates


# ============================================================================
# EASING FUNCTIONS
# ============================================================================

def ease_linear(t):
    return t

def ease_in_out_cubic(t):
    return 4 * t * t * t if t < 0.5 else 1 - pow(-2 * t + 2, 3) / 2

def ease_in(t):
    return t * t * t

def ease_out(t):
    return 1 - pow(1 - t, 3)

def ease_bounce(t):
    if t < 1:
        t = 1 - t
        if t < 1 / 2.75:
            return 1 - 7.5625 * t * t
        elif t < 2 / 2.75:
            t -= 1.5 / 2.75
            return 1 - (7.5625 * t * t + 0.75)
        elif t < 2.5 / 2.75:
            t -= 2.25 / 2.75
            return 1 - (7.5625 * t * t + 0.9375)
        else:
            t -= 2.625 / 2.75
            return 1 - (7.5625 * t * t + 0.984375)
    return t

def ease_elastic(t):
    if t == 0 or t == 1:
        return t
    p = 0.3
    s = p / 4
    return pow(2, -10 * t) * sin((t - s) * (2 * pi) / p) + 1

def apply_easing(t, easing_type):
    """Apply easing function based on type string"""
    if easing_type == 'linear':
        return ease_linear(t)
    elif easing_type == 'easeInOut':
        return ease_in_out_cubic(t)
    elif easing_type == 'easeIn':
        return ease_in(t)
    elif easing_type == 'easeOut':
        return ease_out(t)
    elif easing_type == 'bounce':
        return ease_bounce(t)
    elif easing_type == 'elastic':
        return ease_elastic(t)
    return t


# ============================================================================
# MORPH SHAPE GENERATORS
# ============================================================================

def generate_morph_shape(shape, count, size):
    """Generate positions for a morph target shape - matches web demo exactly"""
    positions = []
    half = size / 2
    
    if shape == 'cube':
        # Clean wireframe cube - points on vertices and edges
        s = half
        edgePoints = max(1, (count - 8) // 12)
        
        # 8 vertices first
        verts = [
            Vector((-s, -s, -s)), Vector((s, -s, -s)), Vector((s, s, -s)), Vector((-s, s, -s)),
            Vector((-s, -s, s)), Vector((s, -s, s)), Vector((s, s, s)), Vector((-s, s, s))
        ]
        positions.extend(verts)
        
        # 12 edges
        edges = [
            (0, 1), (1, 2), (2, 3), (3, 0),
            (4, 5), (5, 6), (6, 7), (7, 4),
            (0, 4), (1, 5), (2, 6), (3, 7)
        ]
        
        for a, b in edges:
            for i in range(1, edgePoints + 1):
                if len(positions) >= count:
                    break
                t = i / (edgePoints + 1)
                positions.append(verts[a].lerp(verts[b], t))
    
    elif shape == 'sphere':
        # Fibonacci sphere - perfectly even distribution
        phi = pi * (3 - sqrt(5))
        for i in range(count):
            y = 1 - (i / (count - 1)) * 2
            r = sqrt(1 - y * y)
            theta = phi * i
            positions.append(Vector((
                cos(theta) * r * half,
                y * half,
                sin(theta) * r * half
            )))
    
    elif shape == 'cylinder':
        # Even cylinder - rings
        rings = max(2, int(sqrt(count / 2)))
        per_ring = max(3, count // rings)
        for ring in range(rings):
            if len(positions) >= count:
                break
            y = (ring / (rings - 1) - 0.5) * size if rings > 1 else 0
            for j in range(per_ring):
                if len(positions) >= count:
                    break
                theta = (j / per_ring) * pi * 2
                positions.append(Vector((
                    half * 0.7 * cos(theta),
                    y,
                    half * 0.7 * sin(theta)
                )))
    
    elif shape == 'torus':
        # Even torus distribution
        R = half * 0.7
        r = half * 0.35
        rings = max(3, int(sqrt(count)))
        per_ring = max(3, count // rings)
        for i in range(rings):
            if len(positions) >= count:
                break
            u = (i / rings) * pi * 2
            for j in range(per_ring):
                if len(positions) >= count:
                    break
                v = (j / per_ring) * pi * 2
                positions.append(Vector((
                    (R + r * cos(v)) * cos(u),
                    r * sin(v),
                    (R + r * cos(v)) * sin(u)
                )))
    
    elif shape == 'grid':
        # Perfect 3D grid
        g = max(2, round(count ** (1/3)))
        step = size / (g - 1) if g > 1 else size
        for z in range(g):
            for y in range(g):
                for x in range(g):
                    if len(positions) >= count:
                        break
                    positions.append(Vector((
                        -half + x * step,
                        -half + y * step,
                        -half + z * step
                    )))
    
    elif shape == 'spiral':
        # Clean helix spiral
        turns = 3
        for i in range(count):
            t = i / (count - 1) if count > 1 else 0
            angle = t * pi * 2 * turns
            radius = half * 0.6
            positions.append(Vector((
                cos(angle) * radius,
                (t - 0.5) * size,
                sin(angle) * radius
            )))
    
    # Pad if needed
    while len(positions) < count:
        positions.append(positions[-1].copy() if positions else Vector((0, 0, 0)))
    
    return positions[:count]


def init_morph_positions(props, current_points):
    """Initialize morph start and end positions"""
    global _morph_start_positions, _morph_end_positions, _morph_original_positions, _morph_initialized
    global _custom_start_shape, _custom_end_shape
    
    count = len(current_points)
    size = props.volume_size
    
    # Store original positions (only first time)
    if not _morph_original_positions:
        _morph_original_positions = [p.copy() for p in current_points]
    
    # Generate start positions
    if props.morph_from == 'current':
        _morph_start_positions = [p.copy() for p in current_points]
    elif props.morph_from == 'custom':
        # Use captured custom start shape, or fallback to current
        if _custom_start_shape:
            _morph_start_positions = [p.copy() for p in _custom_start_shape]
        else:
            _morph_start_positions = [p.copy() for p in current_points]
            print("Warning: No custom start shape captured, using current positions")
    else:
        _morph_start_positions = generate_morph_shape(props.morph_from, count, size)
    
    # Generate end positions
    if props.morph_target == 'custom':
        # Use captured custom end shape, or fallback to sphere
        if _custom_end_shape:
            _morph_end_positions = [p.copy() for p in _custom_end_shape]
        else:
            _morph_end_positions = generate_morph_shape('sphere', count, size)
            print("Warning: No custom end shape captured, using sphere")
    else:
        _morph_end_positions = generate_morph_shape(props.morph_target, count, size)
    
    _morph_initialized = True


def apply_morph_to_mesh(context):
    """Apply morphing to the Plexus mesh based on current frame"""
    global _morph_start_positions, _morph_end_positions, _morph_initialized
    
    props = context.scene.plexus_props
    if not props.enable_morph:
        return
    
    # Find points object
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
    
    # Get vertex count from points mesh
    mesh = points_obj.data
    # Each point is made of multiple vertices, need to figure out base shape vert count
    # For simplicity, we'll track based on stored positions
    
    # Initialize if needed
    if not _morph_initialized or not _morph_start_positions:
        # Extract current center points from mesh
        current_points = extract_point_centers(mesh, props)
        if not current_points:
            return
        init_morph_positions(props, current_points)
    
    # Calculate progress
    if props.morph_auto:
        frame = context.scene.frame_current
        duration = props.morph_duration
        
        if props.morph_pingpong:
            # Ping-pong: 0→1→0
            cycle = (frame % (duration * 2)) / (duration * 2)
            progress = cycle * 2 if cycle < 0.5 else 1 - (cycle - 0.5) * 2
        else:
            # Normal: 0→1 loop
            progress = (frame % duration) / duration
    else:
        progress = props.morph_progress
    
    # Apply easing
    eased = apply_easing(progress, props.morph_easing)
    
    # Interpolate positions and apply to mesh
    apply_interpolated_positions(points_obj, lines_obj, eased, props)


def extract_point_centers(mesh, props):
    """Extract center positions of instanced points"""
    # The points mesh has instanced geometry - we need to find center of each instance
    # Based on point_type, each point has a certain number of verts
    
    if props.point_type == 'CUBE':
        verts_per_point = 8
    elif props.point_type == 'TETRA':
        verts_per_point = 4
    elif props.point_type == 'OCTA':
        verts_per_point = 6
    else:  # ICOSPHERE
        verts_per_point = 12  # Approximate for subdiv 1
    
    centers = []
    verts = mesh.vertices
    
    for i in range(0, len(verts), verts_per_point):
        if i + verts_per_point <= len(verts):
            # Calculate center of this instance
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
    
    # Initialize vertex offsets on first run (stores shape of each point relative to its center)
    if not _point_vertex_offsets and num_points > 0:
        _point_vertex_offsets = []
        for i in range(num_points):
            base_idx = i * verts_per_point
            if base_idx + verts_per_point <= len(mesh.vertices):
                # Calculate center of this point
                center = Vector((0, 0, 0))
                for j in range(verts_per_point):
                    center += mesh.vertices[base_idx + j].co
                center /= verts_per_point
                
                # Store offsets from center for each vertex
                offsets = []
                for j in range(verts_per_point):
                    offset = mesh.vertices[base_idx + j].co - center
                    offsets.append(offset.copy())
                _point_vertex_offsets.append(offsets)
    
    # Apply interpolated positions using stored offsets
    for i in range(num_points):
        if i >= len(_point_vertex_offsets):
            break
            
        start = _morph_start_positions[i]
        end = _morph_end_positions[i]
        
        # Interpolate center position
        new_center = Vector((
            start.x + (end.x - start.x) * t,
            start.y + (end.y - start.y) * t,
            start.z + (end.z - start.z) * t
        ))
        
        # Apply to all verts of this point using stored offsets
        base_idx = i * verts_per_point
        offsets = _point_vertex_offsets[i]
        
        if base_idx + verts_per_point <= len(mesh.vertices):
            for j in range(verts_per_point):
                if j < len(offsets):
                    mesh.vertices[base_idx + j].co = new_center + offsets[j]
    
    mesh.update()
    
    # Update lines if they exist
    if lines_obj and lines_obj.data:
        update_lines_for_morph(lines_obj, _morph_start_positions, _morph_end_positions, t, props)


def update_lines_for_morph(lines_obj, start_pos, end_pos, t, props):
    """Update line mesh to follow morphed point positions"""
    global _line_connections
    from math import cos, sin, pi
    
    # Use globally stored connections
    if not _line_connections:
        return
    
    connections = _line_connections
    segments = 4  # Cylinder segments
    radius = props.line_thickness / 2
    
    mesh = lines_obj.data
    verts = mesh.vertices
    
    # Each line has (segments * 2) vertices
    verts_per_line = segments * 2
    
    for line_idx, conn in enumerate(connections):
        i, j = int(conn[0]), int(conn[1])
        
        # Interpolate point positions
        if i < len(start_pos) and i < len(end_pos) and j < len(start_pos) and j < len(end_pos):
            # Lerp between start and end positions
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
        
        # Calculate direction
        direction = p2 - p1
        length = direction.length
        if length < 0.001:
            continue
        direction.normalize()
        
        # Create perpendicular vectors for cylinder
        if abs(direction.z) < 0.99:
            perp = direction.cross(Vector((0, 0, 1)))
        else:
            perp = direction.cross(Vector((1, 0, 0)))
        perp.normalize()
        perp2 = direction.cross(perp)
        
        # Update vertices for this line
        base_idx = line_idx * verts_per_line
        
        for end_idx in [0, 1]:
            center = p1 if end_idx == 0 else p2
            for s in range(segments):
                vert_idx = base_idx + end_idx * segments + s
                if vert_idx < len(verts):
                    angle = 2 * pi * s / segments
                    offset = perp * cos(angle) * radius + perp2 * sin(angle) * radius
                    verts[vert_idx].co = center + offset
    
    # Mark mesh as updated
    mesh.update()


def reset_morph_init():
    """Reset morph initialization to force recalculation"""
    global _morph_initialized, _point_vertex_offsets
    _morph_initialized = False
    _point_vertex_offsets = []  # Clear vertex offsets so they get recalculated


# ============================================================================
# EMBEDDED WEBSOCKET SERVER
# ============================================================================

class WebSocketServer:
    """Lightweight WebSocket server built into the addon - no external dependencies"""
    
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
        self.clients = []  # List of (socket, client_type)
        self.running = False
        self.thread = None
        self.message_queue = queue.Queue()
        self.port = 8765
        self._initialized = True
        self._suppress_send = False
    
    def start(self, port=8765):
        """Start the WebSocket server"""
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
            self.thread = threading.Thread(target=self._server_loop, daemon=True)
            self.thread.start()
            
            return True, f"Server started on port {port}"
        except Exception as e:
            return False, str(e)
    
    def stop(self):
        """Stop the WebSocket server"""
        self.running = False
        
        # Close all client connections
        for client, _ in self.clients:
            try:
                client.close()
            except:
                pass
        self.clients.clear()
        
        # Close server socket
        if self.server_socket:
            try:
                self.server_socket.close()
            except:
                pass
            self.server_socket = None
        
        if self.thread:
            self.thread.join(timeout=2)
            self.thread = None
        
        return True, "Server stopped"
    
    def _server_loop(self):
        """Main server loop - accepts connections and handles messages"""
        while self.running:
            # Accept new connections
            try:
                client_socket, addr = self.server_socket.accept()
                client_socket.settimeout(0.1)
                
                # Perform WebSocket handshake
                if self._handshake(client_socket):
                    self.clients.append((client_socket, 'web'))
                    print(f"Plexus Pro: Web client connected from {addr}")
                else:
                    client_socket.close()
            except socket.timeout:
                pass
            except Exception as e:
                if self.running:
                    print(f"Plexus Pro: Server error: {e}")
            
            # Handle messages from clients
            for client, client_type in self.clients[:]:
                try:
                    data = self._recv_frame(client)
                    if data:
                        self.message_queue.put((client, data))
                except socket.timeout:
                    pass
                except Exception as e:
                    # Client disconnected
                    try:
                        client.close()
                    except:
                        pass
                    if (client, client_type) in self.clients:
                        self.clients.remove((client, client_type))
                        print(f"Plexus Pro: Client disconnected")
    
    def _handshake(self, client):
        """Perform WebSocket handshake"""
        try:
            request = client.recv(4096).decode('utf-8')
            
            # Extract Sec-WebSocket-Key
            key = None
            for line in request.split('\r\n'):
                if line.startswith('Sec-WebSocket-Key:'):
                    key = line.split(':')[1].strip()
                    break
            
            if not key:
                return False
            
            # Generate accept key
            GUID = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
            accept_key = base64.b64encode(
                hashlib.sha1((key + GUID).encode()).digest()
            ).decode()
            
            # Send handshake response
            response = (
                "HTTP/1.1 101 Switching Protocols\r\n"
                "Upgrade: websocket\r\n"
                "Connection: Upgrade\r\n"
                f"Sec-WebSocket-Accept: {accept_key}\r\n"
                "\r\n"
            )
            client.send(response.encode())
            return True
        except Exception as e:
            print(f"Plexus Pro: Handshake failed: {e}")
            return False
    
    def _recv_frame(self, client):
        """Receive and decode a WebSocket frame"""
        header = client.recv(2)
        if len(header) < 2:
            return None
        
        fin = (header[0] >> 7) & 1
        opcode = header[0] & 0x0F
        masked = (header[1] >> 7) & 1
        payload_len = header[1] & 0x7F
        
        # Handle close frame
        if opcode == 0x8:
            raise ConnectionError("Client closed connection")
        
        # Extended payload length
        if payload_len == 126:
            ext = client.recv(2)
            payload_len = struct.unpack('>H', ext)[0]
        elif payload_len == 127:
            ext = client.recv(8)
            payload_len = struct.unpack('>Q', ext)[0]
        
        # Mask
        mask = client.recv(4) if masked else None
        
        # Payload
        payload = b''
        while len(payload) < payload_len:
            chunk = client.recv(min(4096, payload_len - len(payload)))
            if not chunk:
                break
            payload += chunk
        
        # Unmask if needed
        if masked and mask:
            payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
        
        if opcode == 0x1:  # Text frame
            return payload.decode('utf-8')
        return None
    
    def _send_frame(self, client, data):
        """Send a WebSocket frame"""
        payload = data.encode('utf-8')
        length = len(payload)
        
        frame = bytearray()
        frame.append(0x81)  # FIN + text opcode
        
        if length <= 125:
            frame.append(length)
        elif length <= 65535:
            frame.append(126)
            frame.extend(struct.pack('>H', length))
        else:
            frame.append(127)
            frame.extend(struct.pack('>Q', length))
        
        frame.extend(payload)
        client.send(bytes(frame))
    
    def broadcast(self, data, exclude=None):
        """Broadcast message to all clients except excluded one"""
        if self._suppress_send:
            return
        
        for client, _ in self.clients[:]:
            if client != exclude:
                try:
                    self._send_frame(client, data)
                except:
                    pass
    
    def send_to_web(self, data):
        """Send message to web clients"""
        self.broadcast(json.dumps(data) if isinstance(data, dict) else data)
    
    def process_messages(self):
        """Process queued messages - call from Blender timer"""
        while not self.message_queue.empty():
            try:
                client, data = self.message_queue.get_nowait()
                self._handle_message(client, data)
            except queue.Empty:
                break
    
    def _handle_message(self, client, data):
        """Handle incoming message from web client"""
        try:
            msg = json.loads(data)
            msg_type = msg.get('type')
            
            if msg_type == 'identify':
                # Client identification
                for i, (c, _) in enumerate(self.clients):
                    if c == client:
                        self.clients[i] = (client, msg.get('client', 'web'))
                        break
            
            elif msg_type == 'sync':
                # Sync parameters from web to Blender
                self._suppress_send = True
                self._apply_web_params(msg.get('params', {}))
                self._suppress_send = False
            
            elif msg_type == 'morph_update':
                # Sync morph state from web to Blender
                self._suppress_send = True
                self._apply_morph_params(msg.get('morph', {}))
                self._suppress_send = False
            
            elif msg_type == 'state_update':
                # Full state update from web
                self._suppress_send = True
                self._apply_web_params(msg.get('params', {}))
                if 'morph' in msg:
                    self._apply_morph_params(msg.get('morph', {}))
                self._suppress_send = False
            
            elif msg_type == 'regenerate':
                # Trigger regeneration
                bpy.ops.plexus.generate('INVOKE_DEFAULT')
            
            elif msg_type == 'request_state':
                # Send current state to requesting client
                state = self._get_blender_state()
                self._send_frame(client, json.dumps({
                    'type': 'state',
                    'params': state
                }))
        
        except json.JSONDecodeError:
            print(f"Plexus Pro: Invalid JSON received")
        except Exception as e:
            print(f"Plexus Pro: Error handling message: {e}")
    
    def _apply_morph_params(self, morph):
        """Apply morph parameters received from web"""
        props = bpy.context.scene.plexus_props
        
        if 'enabled' in morph:
            props.enable_morph = morph['enabled']
        if 'fromShape' in morph:
            props.morph_from = morph['fromShape']
        if 'toShape' in morph:
            props.morph_target = morph['toShape']
        if 'progress' in morph:
            props.morph_progress = morph['progress']
        if 'auto' in morph:
            props.morph_auto = morph['auto']
        if 'pingPong' in morph:
            props.morph_pingpong = morph['pingPong']
        if 'duration' in morph:
            props.morph_duration = int(morph['duration'])
        if 'easing' in morph:
            props.morph_easing = morph['easing']
    
    def _apply_web_params(self, params):
        """Apply parameters received from web to Blender"""
        props = bpy.context.scene.plexus_props
        
        param_map = {
            'pointCount': 'point_count',
            'volumeSize': 'volume_size',
            'maxDistance': 'max_distance',
            'minDistance': 'min_distance',
            'probability': 'probability',
            'pointSize': 'point_size',
            'pointEmission': 'point_emission',
            'lineThickness': 'line_thickness',
            'lineEmission': 'line_emission',
            'lineOpacity': 'line_opacity',
            'globalScale': 'global_scale',
            'globalRotation': 'global_rotation',
            'bloomIntensity': 'bloom_intensity',
            'distributionMode': 'distribution_mode',
            'connectionMode': 'connection_mode',
        }
        
        for web_name, blender_name in param_map.items():
            if web_name in params:
                if hasattr(props, blender_name):
                    setattr(props, blender_name, params[web_name])
        
        # Handle colors
        if 'pointColor' in params:
            props.point_color = hex_to_rgb(params['pointColor'])
        if 'lineColor' in params:
            props.line_color = hex_to_rgb(params['lineColor'])
        
        # Handle point shape
        if 'pointShape' in params:
            shape_map = {
                'sphere': 'ICO',
                'cube': 'CUBE',
                'octahedron': 'OCTA',
                'tetrahedron': 'TETRA',
            }
            if params['pointShape'] in shape_map:
                props.point_type = shape_map[params['pointShape']]
    
    def _get_blender_state(self):
        """Get current Blender state as dict"""
        props = bpy.context.scene.plexus_props
        
        shape_map = {
            'ICO': 'sphere',
            'UV': 'sphere',
            'CUBE': 'cube',
            'TETRA': 'tetrahedron',
            'OCTA': 'octahedron',
        }
        
        return {
            'pointCount': props.point_count,
            'volumeSize': props.volume_size,
            'maxDistance': props.max_distance,
            'minDistance': props.min_distance,
            'probability': props.probability,
            'pointSize': props.point_size,
            'pointEmission': props.point_emission,
            'pointColor': rgb_to_hex(props.point_color),
            'lineThickness': props.line_thickness,
            'lineEmission': props.line_emission,
            'lineOpacity': props.line_opacity,
            'lineColor': rgb_to_hex(props.line_color),
            'globalScale': props.global_scale,
            'globalRotation': props.global_rotation,
            'bloomIntensity': props.bloom_intensity,
            'distributionMode': props.distribution_mode,
            'connectionMode': props.connection_mode,
            'pointShape': shape_map.get(props.point_type, 'sphere'),
            'morph': {
                'enabled': props.enable_morph,
                'fromShape': props.morph_from,
                'toShape': props.morph_target,
                'progress': props.morph_progress,
                'auto': props.morph_auto,
                'pingPong': props.morph_pingpong,
                'duration': props.morph_duration,
                'easing': props.morph_easing,
            }
        }
    
    @property
    def is_running(self):
        return self.running
    
    @property
    def client_count(self):
        return len(self.clients)


# Helper functions
def hex_to_rgb(hex_color):
    """Convert hex color to RGB tuple"""
    hex_color = hex_color.lstrip('#')
    return tuple(int(hex_color[i:i+2], 16) / 255.0 for i in (0, 2, 4))

def rgb_to_hex(rgb):
    """Convert RGB tuple to hex color"""
    return '#{:02x}{:02x}{:02x}'.format(
        int(rgb[0] * 255),
        int(rgb[1] * 255),
        int(rgb[2] * 255)
    )


# Global server instance
_ws_server = None

def get_server():
    global _ws_server
    if _ws_server is None:
        _ws_server = WebSocketServer()
    return _ws_server


# ============================================================================
# TIMER FOR MESSAGE PROCESSING
# ============================================================================

def sync_timer():
    """Timer callback to process WebSocket messages"""
    server = get_server()
    if server.is_running:
        server.process_messages()
    return 0.05  # Run every 50ms


# ============================================================================
# PROPERTY DEFINITIONS
# ============================================================================

class PlexusAnimationLayer(PropertyGroup):
    """Individual animation layer"""
    name: StringProperty(name="Name", default="Layer")
    preset: EnumProperty(
        name="Preset",
        items=[
            ('PULSE', "Pulse", "Pulsing emission"),
            ('GROW', "Grow", "Scale growth"),
            ('REVEAL', "Reveal", "Fade in connections"),
            ('ORBIT', "Orbit", "Rotation"),
            ('BREATHE', "Breathe", "Gentle breathing"),
            ('DRIFT', "Drift", "Floating motion"),
            ('RIPPLE', "Ripple", "Wave from center"),
            ('COLORS', "Colors", "Color shift"),
            ('SCATTER', "Scatter", "Points spread"),
        ],
        default='PULSE'
    )
    enabled: BoolProperty(name="Enabled", default=True)
    intensity: FloatProperty(name="Intensity", default=1.0, min=0, max=2)
    speed: FloatProperty(name="Speed", default=1.0, min=0.1, max=4)
    offset: FloatProperty(name="Offset", default=0, min=0, max=1)
    randomness: FloatProperty(name="Randomness", default=0, min=0, max=1)
    loop_mode: EnumProperty(
        name="Loop Mode",
        items=[
            ('ONCE', "Once", "Play once and stop"),
            ('LOOP', "Loop", "Loop forward continuously"),
            ('PINGPONG', "Ping-Pong", "Animate back and forth seamlessly"),
        ],
        default='PINGPONG',
        description="How the animation repeats"
    )
    loop_duration: IntProperty(
        name="Cycle Duration",
        default=60,
        min=15,
        max=240,
        description="Frames per animation cycle (independent of total animation)"
    )


class PlexusProperties(PropertyGroup):
    """Main Plexus properties"""
    
    # Generation
    point_count: IntProperty(
        name="Point Count",
        default=50,
        min=3,
        max=5000,
        description="Number of points to generate"
    )
    
    volume_shape: EnumProperty(
        name="Volume Shape",
        items=[
            ('CUBE', "Cube", "Cubic distribution"),
            ('SPHERE', "Sphere", "Spherical distribution"),
            ('CYLINDER', "Cylinder", "Cylindrical distribution"),
            ('TORUS', "Torus", "Torus distribution"),
            ('CUSTOM', "Custom Object", "Use custom mesh"),
        ],
        default='SPHERE'
    )
    
    volume_size: FloatProperty(
        name="Size",
        default=5.0,
        min=0.1,
        max=100.0
    )
    
    distribution_mode: EnumProperty(
        name="Distribution",
        items=[
            ('RANDOM', "Random", "Random distribution"),
            ('UNIFORM', "Uniform", "Evenly spaced"),
            ('SURFACE', "Surface", "On volume surface"),
        ],
        default='SURFACE'
    )
    
    seed: IntProperty(
        name="Seed",
        default=42,
        min=0,
        description="Random seed for reproducible results"
    )
    
    # Connection
    connection_mode: EnumProperty(
        name="Connection Mode",
        items=[
            ('DISTANCE', "Distance", "Connect by distance"),
            ('NEAREST', "Nearest N", "Connect to nearest neighbors"),
            ('DELAUNAY', "Delaunay", "Delaunay triangulation"),
        ],
        default='DISTANCE'
    )
    
    max_distance: FloatProperty(
        name="Max Distance",
        default=2.0,
        min=0.01,
        max=50.0
    )
    
    min_distance: FloatProperty(
        name="Min Distance",
        default=0.0,
        min=0.0,
        max=10.0
    )
    
    nearest_count: IntProperty(
        name="Nearest Count",
        default=3,
        min=1,
        max=20
    )
    
    probability: FloatProperty(
        name="Probability",
        default=1.0,
        min=0.0,
        max=1.0
    )
    
    # Points
    enable_points: BoolProperty(
        name="Enable Points",
        default=True
    )
    
    point_type: EnumProperty(
        name="Point Type",
        items=[
            ('ICO', "Icosphere", "Smooth sphere"),
            ('UV', "UV Sphere", "UV mapped sphere"),
            ('CUBE', "Cube", "Cube points"),
            ('TETRA', "Tetrahedron", "Tetrahedral points"),
            ('OCTA', "Octahedron", "Octahedral points"),
            ('CUSTOM', "Custom", "Custom mesh"),
        ],
        default='ICO'
    )
    
    point_size: FloatProperty(
        name="Point Size",
        default=0.08,
        min=0.01,
        max=2.0
    )
    
    point_size_variation: FloatProperty(
        name="Size Variation",
        default=0.0,
        min=0.0,
        max=1.0
    )
    
    point_color: FloatVectorProperty(
        name="Point Color",
        subtype='COLOR',
        default=(0.0, 0.94, 1.0),  # Cyan #00f0ff
        min=0.0,
        max=1.0
    )
    
    point_emission: FloatProperty(
        name="Point Emission",
        default=0.8,
        min=0.0,
        max=50.0
    )
    
    # Lines
    enable_lines: BoolProperty(
        name="Enable Lines",
        default=True
    )
    
    line_thickness: FloatProperty(
        name="Line Thickness",
        default=0.01,
        min=0.001,
        max=0.5
    )
    
    line_color: FloatVectorProperty(
        name="Line Color",
        subtype='COLOR',
        default=(0.0, 0.94, 1.0),  # Cyan #00f0ff
        min=0.0,
        max=1.0
    )
    
    line_emission: FloatProperty(
        name="Line Emission",
        default=0.3,
        min=0.0,
        max=20.0
    )
    
    line_opacity: FloatProperty(
        name="Line Opacity",
        default=0.5,
        min=0.0,
        max=1.0
    )
    
    # Line Gradient
    enable_line_gradient: BoolProperty(
        name="Enable Gradient",
        default=False
    )
    
    line_color_end: FloatVectorProperty(
        name="End Color",
        subtype='COLOR',
        default=(1.0, 0.2, 0.4),
        min=0.0,
        max=1.0
    )
    
    line_gradient_mode: EnumProperty(
        name="Gradient Mode",
        items=[
            ('LINEAR', "Along Line", "Gradient along line"),
            ('DISTANCE', "By Distance", "By distance from center"),
            ('RANDOM', "Random", "Random per line"),
        ],
        default='LINEAR'
    )
    
    # Transform
    global_scale: FloatProperty(
        name="Scale",
        default=1.0,
        min=0.01,
        max=10.0
    )
    
    global_rotation: FloatProperty(
        name="Rotation",
        default=0.0,
        min=0.0,
        max=6.28318
    )
    
    # Post-processing
    bloom_intensity: FloatProperty(
        name="Bloom",
        default=1.5,
        min=0.0,
        max=5.0
    )
    
    # Animation
    anim_duration: IntProperty(
        name="Duration",
        default=120,
        min=1,
        max=1000
    )
    
    anim_speed: FloatProperty(
        name="Speed",
        default=1.0,
        min=0.1,
        max=5.0
    )
    
    # Morphing
    enable_morph: BoolProperty(
        name="Enable Morphing",
        default=False,
        update=lambda self, ctx: reset_morph_init()
    )
    
    morph_from: EnumProperty(
        name="From Shape",
        items=[
            ('current', "Current", "Current plexus shape"),
            ('custom', "Custom ✏️", "User-captured custom shape"),
            ('cube', "Cube", "Cube shape"),
            ('sphere', "Sphere", "Sphere shape"),
            ('cylinder', "Cylinder", "Cylinder shape"),
            ('torus', "Torus", "Torus shape"),
            ('grid', "Grid", "Grid shape"),
            ('spiral', "Spiral", "Spiral shape"),
        ],
        default='current',
        update=lambda self, ctx: reset_morph_init()
    )
    
    morph_target: EnumProperty(
        name="Target Shape",
        items=[
            ('custom', "Custom ✏️", "User-captured custom shape"),
            ('cube', "Cube", "Morph to cube"),
            ('sphere', "Sphere", "Morph to sphere"),
            ('cylinder', "Cylinder", "Morph to cylinder"),
            ('torus', "Torus", "Morph to torus"),
            ('grid', "Grid", "Morph to grid"),
            ('spiral', "Spiral", "Morph to spiral"),
        ],
        default='sphere',
        update=lambda self, ctx: reset_morph_init()
    )
    
    morph_progress: FloatProperty(
        name="Progress",
        default=0.0,
        min=0.0,
        max=1.0,
        subtype='FACTOR',
        update=lambda self, ctx: apply_morph_to_mesh(ctx) if self.enable_morph else None
    )
    
    morph_auto: BoolProperty(
        name="Auto Animate",
        default=False,
        description="Automatically animate morphing"
    )
    
    morph_pingpong: BoolProperty(
        name="Ping-Pong",
        default=True,
        description="Animate back and forth for seamless loop"
    )
    
    morph_duration: IntProperty(
        name="Duration",
        default=120,
        min=30,
        max=300,
        description="Duration of morph animation in frames"
    )
    
    morph_easing: EnumProperty(
        name="Easing",
        items=[
            ('linear', "Linear", "Linear interpolation"),
            ('easeInOut', "Ease In/Out", "Smooth acceleration and deceleration"),
            ('easeIn', "Ease In", "Start slow"),
            ('easeOut', "Ease Out", "End slow"),
            ('bounce', "Bounce", "Bounce effect"),
            ('elastic', "Elastic", "Elastic overshoot"),
        ],
        default='easeInOut'
    )
    
    # Web Sync
    ws_enabled: BoolProperty(
        name="Enable Web Sync",
        default=False,
        description="Enable WebSocket server for web app sync"
    )
    
    ws_port: IntProperty(
        name="Port",
        default=8765,
        min=1024,
        max=65535
    )
    
    ws_auto_sync: BoolProperty(
        name="Auto Sync",
        default=True,
        description="Automatically sync changes to web"
    )
    
    # References
    plexus_object: PointerProperty(
        name="Plexus Object",
        type=bpy.types.Object
    )
    
    source_object: PointerProperty(
        name="Source Object",
        type=bpy.types.Object
    )
    
    # Animation layers
    animation_layers: CollectionProperty(type=PlexusAnimationLayer)
    active_layer_index: IntProperty(default=0)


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
        
        # Reset all morph state when regenerating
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
        
        # Create or update mesh
        self.create_mesh(context, points, connections, props)
        
        # Sync to web if enabled
        server = get_server()
        if server.is_running and props.ws_auto_sync:
            server.send_to_web({
                'type': 'sync',
                'params': server._get_blender_state()
            })
        
        return {'FINISHED'}
    
    def generate_points(self, props):
        """Generate point positions based on settings"""
        random.seed(props.seed)
        points = []
        
        size = props.volume_size
        half = size / 2
        
        for i in range(props.point_count):
            if props.volume_shape == 'CUBE':
                if props.distribution_mode == 'UNIFORM':
                    # Grid distribution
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
                    # Surface distribution
                    side = random.randint(0, 5)
                    u, v = random.uniform(-half, half), random.uniform(-half, half)
                    if side == 0: p = Vector((half, u, v))
                    elif side == 1: p = Vector((-half, u, v))
                    elif side == 2: p = Vector((u, half, v))
                    elif side == 3: p = Vector((u, -half, v))
                    elif side == 4: p = Vector((u, v, half))
                    else: p = Vector((u, v, -half))
                else:
                    # Random distribution
                    p = Vector((
                        random.uniform(-half, half),
                        random.uniform(-half, half),
                        random.uniform(-half, half)
                    ))
            
            elif props.volume_shape == 'SPHERE':
                if props.distribution_mode == 'SURFACE':
                    theta = random.uniform(0, 2 * pi)
                    phi = acos(2 * random.random() - 1)
                    r = half
                else:
                    theta = random.uniform(0, 2 * pi)
                    phi = acos(2 * random.random() - 1)
                    r = half * (random.random() ** (1/3))
                
                p = Vector((
                    r * sin(phi) * cos(theta),
                    r * sin(phi) * sin(theta),
                    r * cos(phi)
                ))
            
            elif props.volume_shape == 'CYLINDER':
                theta = random.uniform(0, 2 * pi)
                y = random.uniform(-half, half)
                if props.distribution_mode == 'SURFACE':
                    r = half * 0.7
                else:
                    r = half * 0.7 * sqrt(random.random())
                
                p = Vector((
                    r * cos(theta),
                    y,
                    r * sin(theta)
                ))
            
            elif props.volume_shape == 'TORUS':
                theta = random.uniform(0, 2 * pi)
                phi = random.uniform(0, 2 * pi)
                R = half * 0.7
                r = half * 0.3
                
                p = Vector((
                    (R + r * cos(phi)) * cos(theta),
                    r * sin(phi),
                    (R + r * cos(phi)) * sin(theta)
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
        n = len(points)
        random.seed(props.seed + 1000)
        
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
                    if random.random() <= props.probability:
                        key = (min(i, j), max(i, j))
                        if key not in [(c[0], c[1]) for c in connections]:
                            connections.append((key[0], key[1], dist))
        
        return connections
    
    def create_mesh(self, context, points, connections, props):
        """Create or update the Plexus mesh"""
        
        # Create or get collection
        if "Plexus" not in bpy.data.collections:
            collection = bpy.data.collections.new("Plexus")
            context.scene.collection.children.link(collection)
        else:
            collection = bpy.data.collections["Plexus"]
        
        # Clear existing objects in collection
        for obj in collection.objects:
            bpy.data.objects.remove(obj, do_unlink=True)
        
        # Create points mesh
        if props.enable_points:
            points_mesh = self.create_points_mesh(points, props)
            points_obj = bpy.data.objects.new("Plexus_Points", points_mesh)
            collection.objects.link(points_obj)
            
            # Apply material
            mat = self.get_or_create_material("Plexus_Point_Mat", props.point_color, props.point_emission)
            points_obj.data.materials.append(mat)
        
        # Create lines mesh
        if props.enable_lines and connections:
            global _line_connections
            # Store connections globally for morph updates
            _line_connections = [(c[0], c[1]) for c in connections]
            
            lines_mesh = self.create_lines_mesh(points, connections, props)
            lines_obj = bpy.data.objects.new("Plexus_Lines", lines_mesh)
            collection.objects.link(lines_obj)
            
            # Apply material
            mat = self.get_or_create_material("Plexus_Line_Mat", props.line_color, props.line_emission, props.line_opacity)
            lines_obj.data.materials.append(mat)
        
        # Apply transforms
        for obj in collection.objects:
            obj.scale = Vector((props.global_scale,) * 3)
            obj.rotation_euler.z = props.global_rotation
    
    def create_points_mesh(self, points, props):
        """Create instanced points geometry"""
        # Create base geometry
        bm = bmesh.new()
        
        if props.point_type == 'CUBE':
            bmesh.ops.create_cube(bm, size=props.point_size)
        elif props.point_type == 'TETRA':
            # Create tetrahedron
            s = props.point_size
            verts = [
                bm.verts.new((s, s, s)),
                bm.verts.new((s, -s, -s)),
                bm.verts.new((-s, s, -s)),
                bm.verts.new((-s, -s, s)),
            ]
            bm.faces.new([verts[0], verts[1], verts[2]])
            bm.faces.new([verts[0], verts[2], verts[3]])
            bm.faces.new([verts[0], verts[3], verts[1]])
            bm.faces.new([verts[1], verts[3], verts[2]])
        elif props.point_type == 'OCTA':
            s = props.point_size
            verts = [
                bm.verts.new((s, 0, 0)),
                bm.verts.new((-s, 0, 0)),
                bm.verts.new((0, s, 0)),
                bm.verts.new((0, -s, 0)),
                bm.verts.new((0, 0, s)),
                bm.verts.new((0, 0, -s)),
            ]
            faces = [
                [0, 2, 4], [2, 1, 4], [1, 3, 4], [3, 0, 4],
                [0, 5, 2], [2, 5, 1], [1, 5, 3], [3, 5, 0],
            ]
            for f in faces:
                bm.faces.new([verts[i] for i in f])
        else:
            # Icosphere
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=props.point_size / 2)
        
        # Get base verts/faces count
        base_verts = len(bm.verts)
        base_faces = len(bm.faces)
        
        # Duplicate for each point
        base_bm = bm.copy()
        bm.clear()
        
        for point in points:
            temp = base_bm.copy()
            bmesh.ops.translate(temp, verts=temp.verts, vec=point)
            
            # Merge into main bmesh
            offset = len(bm.verts)
            for v in temp.verts:
                bm.verts.new(v.co)
            bm.verts.ensure_lookup_table()
            
            for f in temp.faces:
                try:
                    face_verts = [bm.verts[offset + v.index] for v in f.verts]
                    bm.faces.new(face_verts)
                except:
                    pass
            
            temp.free()
        
        base_bm.free()
        
        mesh = bpy.data.meshes.new("Plexus_Points")
        bm.to_mesh(mesh)
        bm.free()
        
        return mesh
    
    def create_lines_mesh(self, points, connections, props):
        """Create lines as cylinder geometry"""
        bm = bmesh.new()
        
        for i, j, dist in connections:
            p1, p2 = points[i], points[j]
            
            # Create cylinder between points
            direction = p2 - p1
            length = direction.length
            if length < 0.001:
                continue
            
            direction.normalize()
            
            # Create cylinder vertices
            segments = 4
            radius = props.line_thickness / 2
            
            for end in [0, 1]:
                center = p1 if end == 0 else p2
                for s in range(segments):
                    angle = 2 * pi * s / segments
                    # Create perpendicular vector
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
            
            # Create faces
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
        
        # Create nodes
        output = nodes.new('ShaderNodeOutputMaterial')
        output.location = (300, 0)
        
        if opacity < 1.0:
            mix = nodes.new('ShaderNodeMixShader')
            mix.location = (100, 0)
            
            transparent = nodes.new('ShaderNodeBsdfTransparent')
            transparent.location = (-100, -100)
            
            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.location = (-100, 100)
            emission_node.inputs['Color'].default_value = (*color, 1.0)
            emission_node.inputs['Strength'].default_value = emission
            
            mat.node_tree.links.new(transparent.outputs[0], mix.inputs[1])
            mat.node_tree.links.new(emission_node.outputs[0], mix.inputs[2])
            mat.node_tree.links.new(mix.outputs[0], output.inputs[0])
            mix.inputs['Fac'].default_value = opacity
            
            mat.blend_method = 'BLEND'
        else:
            emission_node = nodes.new('ShaderNodeEmission')
            emission_node.location = (0, 0)
            emission_node.inputs['Color'].default_value = (*color, 1.0)
            emission_node.inputs['Strength'].default_value = emission
            
            mat.node_tree.links.new(emission_node.outputs[0], output.inputs[0])
        
        return mat


class PLEXUS_OT_StartServer(Operator):
    """Start the WebSocket server"""
    bl_idname = "plexus.start_server"
    bl_label = "Start Server"
    
    def execute(self, context):
        props = context.scene.plexus_props
        server = get_server()
        
        success, msg = server.start(props.ws_port)
        
        if success:
            props.ws_enabled = True
            # Register timer for message processing
            if not bpy.app.timers.is_registered(sync_timer):
                bpy.app.timers.register(sync_timer)
            self.report({'INFO'}, msg)
        else:
            self.report({'ERROR'}, msg)
        
        return {'FINISHED'}


class PLEXUS_OT_StopServer(Operator):
    """Stop the WebSocket server"""
    bl_idname = "plexus.stop_server"
    bl_label = "Stop Server"
    
    def execute(self, context):
        props = context.scene.plexus_props
        server = get_server()
        
        success, msg = server.stop()
        props.ws_enabled = False
        
        # Unregister timer
        if bpy.app.timers.is_registered(sync_timer):
            bpy.app.timers.unregister(sync_timer)
        
        self.report({'INFO'}, msg)
        return {'FINISHED'}


class PLEXUS_OT_SyncToWeb(Operator):
    """Send current state to web app"""
    bl_idname = "plexus.sync_to_web"
    bl_label = "Sync to Web"
    
    def execute(self, context):
        server = get_server()
        if server.is_running:
            server.send_to_web({
                'type': 'sync',
                'params': server._get_blender_state()
            })
            self.report({'INFO'}, "Synced to web")
        else:
            self.report({'WARNING'}, "Server not running")
        return {'FINISHED'}


class PLEXUS_OT_AddAnimLayer(Operator):
    """Add animation layer"""
    bl_idname = "plexus.add_anim_layer"
    bl_label = "Add Layer"
    
    preset: EnumProperty(
        items=[
            ('PULSE', "Pulse", ""),
            ('GROW', "Grow", ""),
            ('ORBIT', "Orbit", ""),
        ],
        default='PULSE'
    )
    
    def execute(self, context):
        props = context.scene.plexus_props
        layer = props.animation_layers.add()
        layer.name = f"Layer {len(props.animation_layers)}"
        layer.preset = self.preset
        props.active_layer_index = len(props.animation_layers) - 1
        return {'FINISHED'}


class PLEXUS_OT_RemoveAnimLayer(Operator):
    """Remove animation layer"""
    bl_idname = "plexus.remove_anim_layer"
    bl_label = "Remove Layer"
    
    def execute(self, context):
        props = context.scene.plexus_props
        if props.animation_layers:
            props.animation_layers.remove(props.active_layer_index)
            props.active_layer_index = max(0, props.active_layer_index - 1)
        return {'FINISHED'}


# ============================================================================
# UI PANELS
# ============================================================================

class PLEXUS_PT_MainPanel(Panel):
    bl_label = "Plexus Pro"
    bl_idname = "PLEXUS_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        # Generate button
        row = layout.row(align=True)
        row.scale_y = 1.5
        row.operator("plexus.generate", text="Generate", icon='MESH_DATA')


class PLEXUS_PT_Generation(Panel):
    bl_label = "Generation"
    bl_idname = "PLEXUS_PT_generation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        layout.prop(props, "point_count")
        layout.prop(props, "volume_shape")
        layout.prop(props, "volume_size")
        layout.prop(props, "distribution_mode")
        layout.prop(props, "seed")


class PLEXUS_PT_Connection(Panel):
    bl_label = "Connection"
    bl_idname = "PLEXUS_PT_connection"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        layout.prop(props, "connection_mode")
        layout.prop(props, "max_distance")
        layout.prop(props, "min_distance")
        if props.connection_mode == 'NEAREST':
            layout.prop(props, "nearest_count")
        layout.prop(props, "probability")


class PLEXUS_PT_Points(Panel):
    bl_label = "Points"
    bl_idname = "PLEXUS_PT_points"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        self.layout.prop(props, "enable_points", text="")
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        layout.enabled = props.enable_points
        
        layout.prop(props, "point_type")
        layout.prop(props, "point_size")
        layout.prop(props, "point_size_variation")
        layout.prop(props, "point_color")
        layout.prop(props, "point_emission")


class PLEXUS_PT_Lines(Panel):
    bl_label = "Lines"
    bl_idname = "PLEXUS_PT_lines"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        self.layout.prop(props, "enable_lines", text="")
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        layout.enabled = props.enable_lines
        
        layout.prop(props, "line_thickness")
        layout.prop(props, "line_color")
        layout.prop(props, "line_emission")
        layout.prop(props, "line_opacity")
        
        # Gradient
        layout.separator()
        layout.prop(props, "enable_line_gradient")
        if props.enable_line_gradient:
            layout.prop(props, "line_color_end")
            layout.prop(props, "line_gradient_mode")


class PLEXUS_PT_Transform(Panel):
    bl_label = "Transform"
    bl_idname = "PLEXUS_PT_transform"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        layout.prop(props, "global_scale")
        layout.prop(props, "global_rotation")


class PLEXUS_PT_Animation(Panel):
    bl_label = "Animation Layers"
    bl_idname = "PLEXUS_PT_animation"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        
        # Animation layers list
        row = layout.row()
        row.template_list("UI_UL_list", "animation_layers", props, "animation_layers", 
                         props, "active_layer_index", rows=3)
        
        col = row.column(align=True)
        col.operator("plexus.add_anim_layer", icon='ADD', text="")
        col.operator("plexus.remove_anim_layer", icon='REMOVE', text="")
        
        # Selected layer properties
        if props.animation_layers:
            layer = props.animation_layers[props.active_layer_index]
            
            box = layout.box()
            box.prop(layer, "preset")
            box.prop(layer, "enabled")
            
            box.separator()
            box.label(text="Timing:")
            box.prop(layer, "loop_mode")
            box.prop(layer, "loop_duration")
            
            box.separator()
            box.label(text="Parameters:")
            box.prop(layer, "intensity", slider=True)
            box.prop(layer, "speed", slider=True)
            box.prop(layer, "offset", slider=True)
            box.prop(layer, "randomness", slider=True)


class PLEXUS_PT_Morph(Panel):
    bl_label = "Shape Morphing"
    bl_idname = "PLEXUS_PT_morph"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw_header(self, context):
        props = context.scene.plexus_props
        self.layout.prop(props, "enable_morph", text="")
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        layout.enabled = props.enable_morph
        
        layout.prop(props, "morph_from")
        layout.prop(props, "morph_target")
        layout.prop(props, "morph_progress", slider=True)
        
        layout.separator()
        
        # Custom Shape Capture
        box = layout.box()
        box.label(text="Custom Shapes (Edit Mode)", icon='EDITMODE_HLT')
        row = box.row(align=True)
        row.operator("plexus.capture_start_shape", text="Capture Start", icon='IMPORT')
        row.operator("plexus.capture_end_shape", text="Capture End", icon='EXPORT')
        
        # Show status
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
        
        layout.separator()
        
        row = layout.row(align=True)
        row.prop(props, "morph_auto", toggle=True)
        row.prop(props, "morph_pingpong", toggle=True)
        
        layout.prop(props, "morph_duration")
        layout.prop(props, "morph_easing")
        
        layout.separator()
        
        row = layout.row(align=True)
        row.operator("plexus.apply_morph", text="Apply Morph", icon='PLAY')
        row.operator("plexus.reset_morph", text="Reset", icon='LOOP_BACK')


class PLEXUS_OT_ApplyMorph(Operator):
    """Apply current morph state to the mesh"""
    bl_idname = "plexus.apply_morph"
    bl_label = "Apply Morph"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _morph_initialized
        _morph_initialized = False  # Force re-init
        apply_morph_to_mesh(context)
        return {'FINISHED'}


class PLEXUS_OT_ResetMorph(Operator):
    """Reset morph to original positions"""
    bl_idname = "plexus.reset_morph"
    bl_label = "Reset Morph"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _morph_start_positions, _morph_end_positions, _morph_original_positions, _morph_initialized
        
        props = context.scene.plexus_props
        props.morph_progress = 0.0
        
        # Clear morph state
        _morph_start_positions = []
        _morph_end_positions = []
        _morph_original_positions = []
        _morph_initialized = False
        
        self.report({'INFO'}, "Morph reset")
        return {'FINISHED'}


class PLEXUS_OT_CaptureStartShape(Operator):
    """Capture current point positions as custom START shape for morphing"""
    bl_idname = "plexus.capture_start_shape"
    bl_label = "Capture Start Shape"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _custom_start_shape, _morph_initialized, _point_vertex_offsets
        
        props = context.scene.plexus_props
        
        # Find points object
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
        
        # Extract current point centers
        current_points = extract_point_centers(points_obj.data, props)
        if not current_points:
            self.report({'WARNING'}, "Could not extract point positions")
            return {'CANCELLED'}
        
        _custom_start_shape = [p.copy() for p in current_points]
        _morph_initialized = False  # Force reinit
        _point_vertex_offsets = []  # Reset offsets
        
        self.report({'INFO'}, f"Captured {len(_custom_start_shape)} points as custom START shape")
        return {'FINISHED'}


class PLEXUS_OT_CaptureEndShape(Operator):
    """Capture current point positions as custom END shape for morphing"""
    bl_idname = "plexus.capture_end_shape"
    bl_label = "Capture End Shape"
    bl_options = {'REGISTER', 'UNDO'}
    
    def execute(self, context):
        global _custom_end_shape, _morph_initialized, _point_vertex_offsets
        
        props = context.scene.plexus_props
        
        # Find points object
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
        
        # Extract current point centers
        current_points = extract_point_centers(points_obj.data, props)
        if not current_points:
            self.report({'WARNING'}, "Could not extract point positions")
            return {'CANCELLED'}
        
        _custom_end_shape = [p.copy() for p in current_points]
        _morph_initialized = False  # Force reinit
        _point_vertex_offsets = []  # Reset offsets
        
        self.report({'INFO'}, f"Captured {len(_custom_end_shape)} points as custom END shape")
        return {'FINISHED'}


class PLEXUS_PT_WebSync(Panel):
    bl_label = "Web Sync"
    bl_idname = "PLEXUS_PT_websync"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'Plexus Pro'
    bl_parent_id = "PLEXUS_PT_main"
    bl_options = {'DEFAULT_CLOSED'}
    
    def draw(self, context):
        layout = self.layout
        props = context.scene.plexus_props
        server = get_server()
        
        # Server status
        if server.is_running:
            row = layout.row()
            row.alert = False
            row.label(text=f"● Server Running (port {props.ws_port})", icon='CHECKMARK')
            
            row = layout.row()
            row.label(text=f"Clients: {server.client_count}")
            
            layout.operator("plexus.stop_server", text="Stop Server", icon='CANCEL')
        else:
            row = layout.row()
            row.label(text="○ Server Stopped", icon='ERROR')
            
            layout.prop(props, "ws_port")
            layout.operator("plexus.start_server", text="Start Server", icon='PLAY')
        
        layout.separator()
        layout.prop(props, "ws_auto_sync")
        
        row = layout.row()
        row.enabled = server.is_running
        row.operator("plexus.sync_to_web", text="Sync Now", icon='FILE_REFRESH')
        
        # Instructions
        layout.separator()
        box = layout.box()
        box.label(text="Open in browser:", icon='INFO')
        box.label(text="PlexusStudio-v2.5/index.html")


# ============================================================================
# REGISTRATION
# ============================================================================

classes = [
    PlexusAnimationLayer,
    PlexusProperties,
    PLEXUS_OT_Generate,
    PLEXUS_OT_StartServer,
    PLEXUS_OT_StopServer,
    PLEXUS_OT_SyncToWeb,
    PLEXUS_OT_AddAnimLayer,
    PLEXUS_OT_RemoveAnimLayer,
    PLEXUS_OT_ApplyMorph,
    PLEXUS_OT_ResetMorph,
    PLEXUS_OT_CaptureStartShape,
    PLEXUS_OT_CaptureEndShape,
    PLEXUS_PT_MainPanel,
    PLEXUS_PT_Generation,
    PLEXUS_PT_Connection,
    PLEXUS_PT_Points,
    PLEXUS_PT_Lines,
    PLEXUS_PT_Transform,
    PLEXUS_PT_Animation,
    PLEXUS_PT_Morph,
    PLEXUS_PT_WebSync,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    
    bpy.types.Scene.plexus_props = PointerProperty(type=PlexusProperties)
    
    # Add frame change handler for morphing
    if plexus_frame_handler not in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.append(plexus_frame_handler)
    
    print(f"Plexus Pro {VERSION} registered")
    print("WebSocket server built-in - no external dependencies required!")


def unregister():
    # Stop server if running
    server = get_server()
    if server.is_running:
        server.stop()
    
    # Unregister timer
    if bpy.app.timers.is_registered(sync_timer):
        bpy.app.timers.unregister(sync_timer)
    
    # Remove frame change handler
    if plexus_frame_handler in bpy.app.handlers.frame_change_post:
        bpy.app.handlers.frame_change_post.remove(plexus_frame_handler)
    
    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)
    
    del bpy.types.Scene.plexus_props
    
    print("Plexus Pro unregistered")


# Frame change handler for morphing
def plexus_frame_handler(scene):
    """Called on every frame change to apply morphing"""
    try:
        apply_morph_to_mesh(bpy.context)
    except Exception as e:
        pass  # Silently ignore errors during playback


if __name__ == "__main__":
    register()
