"""
PlexusPro WebSocket Sync Test
=============================
Paste this into Blender's Text Editor and run it.
Based on the working ColorPalette implementation.
"""

bl_info = {
    "name": "PlexusPro WebSync Test",
    "author": "4E Virtual Design",
    "version": (1, 0, 0),
    "blender": (4, 0, 0),
    "location": "View3D > Sidebar > PlexusPro",
    "description": "WebSocket sync test for PlexusPro",
    "category": "3D View",
}

import bpy
from bpy.props import BoolProperty, IntProperty
from bpy.types import Operator, Panel, PropertyGroup
import threading
import json
import socket
import struct
import hashlib
import base64

# ============================================================================
# WEBSOCKET SERVER (Same pattern as ColorPalette UPP)
# ============================================================================

class SimpleWebSocketServer:
    """Minimal WebSocket server - no external dependencies."""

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
        print(f"[PlexusPro WS] Server started on ws://{self.host}:{self.port}")

        while self.running:
            try:
                client_socket, address = self.server_socket.accept()
                client_thread = threading.Thread(
                    target=self._handle_client,
                    args=(client_socket, address),
                    daemon=True
                )
                client_thread.start()
            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"[PlexusPro WS] Accept error: {e}")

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
        print("[PlexusPro WS] Server stopped")

    def _handle_client(self, client_socket, address):
        try:
            # Perform WebSocket handshake
            request = client_socket.recv(4096).decode('utf-8')
            if 'Upgrade: websocket' not in request:
                client_socket.close()
                return

            # Extract Sec-WebSocket-Key
            key = None
            for line in request.split('\r\n'):
                if line.startswith('Sec-WebSocket-Key:'):
                    key = line.split(': ')[1].strip()
                    break

            if not key:
                client_socket.close()
                return

            # Generate accept key
            accept_key = base64.b64encode(
                hashlib.sha1((key + '258EAFA5-E914-47DA-95CA-C5AB0DC85B11').encode()).digest()
            ).decode()

            # Send handshake response
            response = (
                'HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\n'
                'Connection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept_key}\r\n\r\n'
            )
            client_socket.send(response.encode())

            self.clients.append(client_socket)
            print(f"[PlexusPro WS] Client connected from {address}")
            print(f"[PlexusPro WS] Total clients: {len(self.clients)}")

            if self.on_connect:
                self.on_connect(client_socket)

            # Message loop
            while self.running:
                try:
                    message = self._recv_frame(client_socket)
                    if message is None:
                        break
                    print(f"[PlexusPro WS] Received: {message[:100]}...")
                    if self.on_message:
                        self.on_message(client_socket, message)
                except:
                    break

        except Exception as e:
            print(f"[PlexusPro WS] Client error: {e}")
        finally:
            if client_socket in self.clients:
                self.clients.remove(client_socket)
            try:
                client_socket.close()
            except:
                pass
            if self.on_disconnect:
                self.on_disconnect(client_socket)
            print(f"[PlexusPro WS] Client disconnected. Remaining: {len(self.clients)}")

    def _recv_frame(self, client_socket):
        """Receive and decode a WebSocket frame."""
        try:
            header = client_socket.recv(2)
            if len(header) < 2:
                return None

            opcode = header[0] & 0x0F
            if opcode == 0x8:  # Close frame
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
        """Send a message to a specific client."""
        try:
            payload = message.encode('utf-8')
            frame = bytearray()
            frame.append(0x81)  # Text frame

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
            print(f"[PlexusPro WS] Send error: {e}")

    def broadcast(self, message, exclude=None):
        """Send a message to all connected clients."""
        for client in self.clients[:]:
            if client != exclude:
                self.send(client, message)


# Global WebSocket server instance
_ws_server = None
_ws_thread = None


# ============================================================================
# PROPERTIES
# ============================================================================

class PlexusProProps(PropertyGroup):
    websocket_port: IntProperty(
        name="Port",
        min=1024, max=65535, default=8765,
        description="WebSocket server port"
    )
    websocket_running: BoolProperty(
        name="Server Running",
        default=False,
        description="Whether the WebSocket server is running"
    )


# ============================================================================
# OPERATORS
# ============================================================================

class PLEXUSPRO_OT_StartWebSocket(Operator):
    """Start WebSocket server for web app sync"""
    bl_idname = "plexuspro.start_websocket"
    bl_label = "Start Web Sync"
    bl_options = {'REGISTER'}

    def execute(self, context):
        global _ws_server, _ws_thread

        props = context.scene.plexuspro_props

        if props.websocket_running:
            self.report({'WARNING'}, "Server already running")
            return {'CANCELLED'}

        def on_message(client, message):
            try:
                data = json.loads(message)
                print(f"[PlexusPro WS] Message type: {data.get('type')}")

                # Handle different message types
                if data.get('type') == 'requestSync':
                    # Send current state back
                    response = json.dumps({
                        'type': 'fullSync',
                        'version': '2.0',
                        'state': {
                            'pointCount': 50,
                            'shape': 'sphere',
                            'size': 5.0,
                            'seed': 0
                        },
                        'points': [],
                        'connections': []
                    })
                    _ws_server.send(client, response)
                    print("[PlexusPro WS] Sent fullSync response")

            except Exception as e:
                print(f"[PlexusPro WS] Message error: {e}")

        def on_connect(client):
            # Send welcome message
            welcome = json.dumps({
                'type': 'welcome',
                'version': '2.0'
            })
            _ws_server.send(client, welcome)
            print("[PlexusPro WS] Sent welcome message")

        _ws_server = SimpleWebSocketServer('localhost', props.websocket_port)
        _ws_server.on_message = on_message
        _ws_server.on_connect = on_connect

        _ws_thread = threading.Thread(target=_ws_server.start, daemon=True)
        _ws_thread.start()

        props.websocket_running = True
        self.report({'INFO'}, f"WebSocket server started on port {props.websocket_port}")
        return {'FINISHED'}


class PLEXUSPRO_OT_StopWebSocket(Operator):
    """Stop WebSocket server"""
    bl_idname = "plexuspro.stop_websocket"
    bl_label = "Stop Web Sync"
    bl_options = {'REGISTER'}

    def execute(self, context):
        global _ws_server, _ws_thread

        props = context.scene.plexuspro_props

        if not props.websocket_running:
            self.report({'WARNING'}, "Server not running")
            return {'CANCELLED'}

        if _ws_server:
            _ws_server.stop()
            _ws_server = None

        props.websocket_running = False
        self.report({'INFO'}, "WebSocket server stopped")
        return {'FINISHED'}


# ============================================================================
# PANEL
# ============================================================================

class PLEXUSPRO_PT_WebSyncPanel(Panel):
    """PlexusPro Web Sync Panel"""
    bl_label = "PlexusPro Web Sync"
    bl_idname = "PLEXUSPRO_PT_websync"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'PlexusPro'

    def draw(self, context):
        layout = self.layout
        props = context.scene.plexuspro_props

        layout.label(text="Web Synchronization", icon='WORLD')
        layout.separator()

        if props.websocket_running:
            row = layout.row()
            row.alert = False
            row.label(text="Server Running", icon='CHECKMARK')

            num_clients = len(_ws_server.clients) if _ws_server else 0
            layout.label(text=f"Clients: {num_clients}", icon='USER')

            layout.operator("plexuspro.stop_websocket", text="Stop Server", icon='CANCEL')
        else:
            row = layout.row()
            row.label(text="Server Stopped", icon='X')

            layout.prop(props, "websocket_port", text="Port")
            layout.operator("plexuspro.start_websocket", text="Start Server", icon='PLAY')

        layout.separator()
        layout.label(text="Open in browser:")
        layout.label(text="https://sean4e.github.io/PlexusPro/")


# ============================================================================
# REGISTER
# ============================================================================

classes = [
    PlexusProProps,
    PLEXUSPRO_OT_StartWebSocket,
    PLEXUSPRO_OT_StopWebSocket,
    PLEXUSPRO_PT_WebSyncPanel,
]


def register():
    for cls in classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.plexuspro_props = bpy.props.PointerProperty(type=PlexusProProps)
    print("[PlexusPro] Registered")


def unregister():
    global _ws_server

    if _ws_server:
        _ws_server.stop()
        _ws_server = None

    for cls in reversed(classes):
        bpy.utils.unregister_class(cls)

    del bpy.types.Scene.plexuspro_props
    print("[PlexusPro] Unregistered")


if __name__ == "__main__":
    register()
