"""
PlexusPro WebSocket Server
==========================
Bidirectional WebSocket server for real-time web-Blender sync.

Features:
- RFC 6455 compliant WebSocket implementation
- Multi-client support
- Automatic reconnection handling
- Thread-safe message queue
- Blender timer integration
"""

import bpy
import socket
import struct
import hashlib
import base64
import threading
import queue
import json
import time
from typing import List, Tuple, Optional, Callable, Dict, Any

from .protocol import SyncProtocol, MessageType, create_welcome_message


class WebSocketServer:
    """
    Singleton WebSocket server for Blender-Web sync.
    """

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._initialized = False
        return cls._instance

    def __init__(self):
        if self._initialized:
            return

        self.server_socket: Optional[socket.socket] = None
        self.clients: List[Tuple[socket.socket, str]] = []  # (socket, client_type)
        self.running = False
        self.is_running = False
        self.thread: Optional[threading.Thread] = None
        self.message_queue: queue.Queue = queue.Queue()
        self.port = 8765

        # Callbacks
        self._on_message: Optional[Callable[[Dict], None]] = None
        self._on_connect: Optional[Callable[[str], None]] = None
        self._on_disconnect: Optional[Callable[[str], None]] = None

        # Suppress echo
        self._suppress_send = False

        # Timer handle
        self._timer_registered = False

        self._initialized = True

    def start(self, port: int = 8765) -> Tuple[bool, str]:
        """
        Start the WebSocket server.

        Args:
            port: Port to listen on

        Returns:
            (success, message) tuple
        """
        if self.running:
            return True, f"Already running on port {self.port}"

        self.port = port

        try:
            self.server_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self.server_socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self.server_socket.bind(('0.0.0.0', port))
            self.server_socket.listen(5)
            self.server_socket.settimeout(1.0)

            self.running = True
            self.is_running = True

            # Start server thread
            self.thread = threading.Thread(target=self._server_loop, daemon=True)
            self.thread.start()

            # Register Blender timer for message processing
            if not self._timer_registered:
                bpy.app.timers.register(
                    self._process_messages,
                    first_interval=0.1,
                    persistent=True
                )
                self._timer_registered = True

            return True, f"Server started on port {port}"

        except OSError as e:
            if e.errno == 10048:  # Address already in use
                return False, f"Port {port} is already in use"
            return False, str(e)
        except Exception as e:
            return False, str(e)

    def stop(self) -> Tuple[bool, str]:
        """Stop the WebSocket server"""
        self.running = False
        self.is_running = False

        # Close all clients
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

        return True, "Server stopped"

    def _server_loop(self):
        """Main server loop (runs in thread)"""
        while self.running:
            try:
                client_socket, address = self.server_socket.accept()
                # Handle WebSocket handshake
                if self._handle_handshake(client_socket):
                    # Start client handler thread
                    threading.Thread(
                        target=self._client_loop,
                        args=(client_socket,),
                        daemon=True
                    ).start()

            except socket.timeout:
                continue
            except Exception as e:
                if self.running:
                    print(f"Server error: {e}")
                    break

    def _handle_handshake(self, client_socket: socket.socket) -> bool:
        """
        Handle WebSocket handshake (RFC 6455).

        Returns:
            True if handshake successful
        """
        try:
            data = client_socket.recv(4096).decode('utf-8')

            if 'Upgrade: websocket' not in data:
                client_socket.close()
                return False

            # Extract Sec-WebSocket-Key
            key = None
            for line in data.split('\r\n'):
                if line.startswith('Sec-WebSocket-Key:'):
                    key = line.split(':')[1].strip()
                    break

            if not key:
                client_socket.close()
                return False

            # Calculate accept key
            magic = '258EAFA5-E914-47DA-95CA-C5AB0DC85B11'
            accept_key = base64.b64encode(
                hashlib.sha1((key + magic).encode()).digest()
            ).decode()

            # Send handshake response
            response = (
                'HTTP/1.1 101 Switching Protocols\r\n'
                'Upgrade: websocket\r\n'
                'Connection: Upgrade\r\n'
                f'Sec-WebSocket-Accept: {accept_key}\r\n'
                '\r\n'
            )
            client_socket.send(response.encode())

            # Add to clients list
            print(f"[PlexusPro WS] Adding client. List size before: {len(self.clients)}")
            self.clients.append((client_socket, 'web'))
            print(f"[PlexusPro WS] Client added. List size after: {len(self.clients)}")

            # Send welcome message
            self._send_to_client(client_socket, create_welcome_message())

            # Trigger connect callback
            if self._on_connect:
                self._on_connect('web')

            return True

        except Exception as e:
            print(f"Handshake error: {e}")
            try:
                client_socket.close()
            except:
                pass
            return False

    def _client_loop(self, client_socket: socket.socket):
        """Handle messages from a client (runs in thread)"""
        while self.running:
            try:
                data = client_socket.recv(4096)
                if not data:
                    break

                message = self._decode_frame(data)
                if message:
                    self.message_queue.put(message)

            except socket.timeout:
                continue
            except Exception as e:
                break

        # Remove client
        self.clients = [(c, t) for c, t in self.clients if c != client_socket]
        try:
            client_socket.close()
        except:
            pass

        # Trigger disconnect callback
        if self._on_disconnect:
            self._on_disconnect('web')

    def _process_messages(self) -> Optional[float]:
        """
        Process incoming messages (runs in Blender main thread).

        Returns:
            Interval for next call, or None to stop
        """
        if not self.running:
            self._timer_registered = False
            return None

        try:
            # Process up to 10 messages per tick
            for _ in range(10):
                if self.message_queue.empty():
                    break

                msg_str = self.message_queue.get_nowait()
                message = SyncProtocol.parse_message(msg_str)

                # Handle message
                if self._on_message:
                    self._on_message(message)

        except Exception as e:
            print(f"Message processing error: {e}")

        return 0.05  # 50ms interval

    def _decode_frame(self, data: bytes) -> Optional[str]:
        """
        Decode WebSocket frame (RFC 6455).

        Returns:
            Decoded message string or None
        """
        if len(data) < 2:
            return None

        # First byte: FIN + opcode
        opcode = data[0] & 0x0F

        # Close frame
        if opcode == 0x8:
            return None

        # Second byte: MASK + payload length
        masked = (data[1] >> 7) & 1
        payload_len = data[1] & 0x7F

        offset = 2

        # Extended payload length
        if payload_len == 126:
            payload_len = struct.unpack('>H', data[2:4])[0]
            offset = 4
        elif payload_len == 127:
            payload_len = struct.unpack('>Q', data[2:10])[0]
            offset = 10

        # Masking key
        if masked:
            mask = data[offset:offset + 4]
            offset += 4

            # Unmask payload
            payload = bytearray(data[offset:offset + payload_len])
            for i in range(len(payload)):
                payload[i] ^= mask[i % 4]
            return payload.decode('utf-8')
        else:
            return data[offset:offset + payload_len].decode('utf-8')

    def _encode_frame(self, message: str) -> bytes:
        """
        Encode message as WebSocket frame.

        Returns:
            Encoded frame bytes
        """
        payload = message.encode('utf-8')
        length = len(payload)

        if length <= 125:
            header = bytes([0x81, length])
        elif length <= 65535:
            header = bytes([0x81, 126]) + struct.pack('>H', length)
        else:
            header = bytes([0x81, 127]) + struct.pack('>Q', length)

        return header + payload

    def _send_to_client(self, client: socket.socket, message: str):
        """Send message to a specific client"""
        try:
            frame = self._encode_frame(message)
            client.send(frame)
        except Exception as e:
            print(f"Send error: {e}")

    def send_to_all(self, message: str):
        """Send message to all connected clients"""
        if self._suppress_send:
            return

        frame = self._encode_frame(message)
        for client, client_type in self.clients[:]:
            if client_type == 'web':
                try:
                    client.send(frame)
                except:
                    self.clients.remove((client, client_type))

    def send_full_state(self, params: Dict, points: List, connections: List, **kwargs):
        """
        Send full state sync to all clients.

        Args:
            params: Current parameters
            points: Point positions
            connections: Connection pairs
            **kwargs: Additional state (morph, effectors, etc.)
        """
        if self._suppress_send:
            return

        message = SyncProtocol.create_full_sync(
            params=params,
            points=points,
            connections=connections,
            custom_offsets=kwargs.get('custom_offsets'),
            morph_state=kwargs.get('morph_state'),
            effectors=kwargs.get('effectors'),
            source="blender"
        )
        self.send_to_all(message)

    def send_param_change(self, param: str, value: Any):
        """Send parameter change to all clients"""
        if self._suppress_send:
            return

        message = SyncProtocol.create_param_change(param, value, "blender")
        self.send_to_all(message)

    def send_point_moved(self, index: int, offset: Tuple[float, float, float]):
        """Send point moved message to all clients"""
        if self._suppress_send:
            return

        message = SyncProtocol.create_point_moved(index, offset, "blender")
        self.send_to_all(message)

    def send_reset_points(self):
        """Send reset points message to all clients"""
        if self._suppress_send:
            return

        message = SyncProtocol.create_reset_points("blender")
        self.send_to_all(message)

    def set_suppress(self, suppress: bool):
        """Set send suppression (prevents echo)"""
        self._suppress_send = suppress

    def set_message_handler(self, handler: Callable[[Dict], None]):
        """Set callback for incoming messages"""
        self._on_message = handler

    def set_connect_handler(self, handler: Callable[[str], None]):
        """Set callback for client connections"""
        self._on_connect = handler

    def set_disconnect_handler(self, handler: Callable[[str], None]):
        """Set callback for client disconnections"""
        self._on_disconnect = handler

    @property
    def client_count(self) -> int:
        """Number of connected clients"""
        return len(self.clients)


# Singleton accessor
def get_server() -> WebSocketServer:
    """Get the singleton WebSocket server instance"""
    return WebSocketServer()
