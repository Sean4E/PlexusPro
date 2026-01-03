/**
 * PlexusPro WebSocket Client
 * ==========================
 * Real-time synchronization with Blender addon.
 */

export class WebSocketClient {
    constructor(options = {}) {
        this.url = options.url || 'ws://localhost:8765';
        this.autoReconnect = options.autoReconnect !== false;
        this.reconnectDelay = options.reconnectDelay || 2000;
        this.maxReconnects = options.maxReconnects || 10;

        this.ws = null;
        this.connected = false;
        this.reconnectAttempts = 0;
        this.messageQueue = [];

        // Callbacks
        this.onConnect = options.onConnect || (() => {});
        this.onDisconnect = options.onDisconnect || (() => {});
        this.onMessage = options.onMessage || (() => {});
        this.onError = options.onError || (() => {});
        this.onStateChange = options.onStateChange || (() => {});
    }

    connect() {
        if (this.ws && this.ws.readyState === WebSocket.OPEN) {
            return Promise.resolve();
        }

        return new Promise((resolve, reject) => {
            try {
                this.ws = new WebSocket(this.url);
                this._notifyState('connecting');

                this.ws.onopen = () => {
                    this.connected = true;
                    this.reconnectAttempts = 0;
                    this._notifyState('connected');
                    this.onConnect();

                    // Send queued messages
                    while (this.messageQueue.length > 0) {
                        const msg = this.messageQueue.shift();
                        this._sendImmediate(msg);
                    }

                    resolve();
                };

                this.ws.onclose = (event) => {
                    const wasConnected = this.connected;
                    this.connected = false;
                    this._notifyState('disconnected');
                    this.onDisconnect(event);

                    if (wasConnected && this.autoReconnect) {
                        this._attemptReconnect();
                    }
                };

                this.ws.onerror = (error) => {
                    this.onError(error);
                    reject(error);
                };

                this.ws.onmessage = (event) => {
                    try {
                        const data = JSON.parse(event.data);
                        this._handleMessage(data);
                    } catch (e) {
                        console.error('Failed to parse message:', e);
                    }
                };

            } catch (error) {
                reject(error);
            }
        });
    }

    disconnect() {
        this.autoReconnect = false;
        if (this.ws) {
            this.ws.close();
            this.ws = null;
        }
        this.connected = false;
        this._notifyState('disconnected');
    }

    send(type, payload = {}) {
        const message = {
            type,
            payload,
            timestamp: Date.now(),
            source: 'web'
        };

        if (this.connected && this.ws?.readyState === WebSocket.OPEN) {
            this._sendImmediate(message);
        } else {
            this.messageQueue.push(message);
        }
    }

    _sendImmediate(message) {
        try {
            this.ws.send(JSON.stringify(message));
        } catch (e) {
            console.error('Failed to send message:', e);
            this.messageQueue.push(message);
        }
    }

    _handleMessage(data) {
        const type = data.type;
        // Blender sends data at root level, not in payload wrapper
        // Pass the whole message as payload for handlers to use
        const payload = data;

        switch (type) {
            case 'fullSync':
                this.onMessage('fullSync', payload);
                break;

            case 'paramChange':
                this.onMessage('paramChange', payload);
                break;

            case 'pointMoved':
                this.onMessage('pointMoved', payload);
                break;

            case 'resetPoints':
                this.onMessage('resetPoints', payload);
                break;

            case 'effectorUpdate':
                this.onMessage('effectorUpdate', payload);
                break;

            case 'morphState':
                this.onMessage('morphState', payload);
                break;

            case 'presetApply':
                this.onMessage('presetApply', payload);
                break;

            case 'welcome':
                console.log('Connected to Blender server v' + (data.version || '?'));
                break;

            case 'ping':
                this.send('pong', { timestamp: Date.now() });
                break;

            case 'pong':
                // Latency measurement
                if (data.timestamp) {
                    const latency = Date.now() - data.timestamp;
                    this.onMessage('latency', { latency });
                }
                break;

            case 'error':
                this.onError(new Error(data.message || 'Unknown error'));
                break;

            default:
                this.onMessage(type, payload);
        }
    }

    _attemptReconnect() {
        if (this.reconnectAttempts >= this.maxReconnects) {
            this._notifyState('failed');
            return;
        }

        this.reconnectAttempts++;
        this._notifyState('reconnecting');

        setTimeout(() => {
            if (!this.connected && this.autoReconnect) {
                this.connect().catch(() => {
                    this._attemptReconnect();
                });
            }
        }, this.reconnectDelay);
    }

    _notifyState(state) {
        this.onStateChange(state, {
            attempts: this.reconnectAttempts,
            maxAttempts: this.maxReconnects
        });
    }

    // === Convenience Methods ===

    requestFullSync() {
        this.send('requestSync', {});
    }

    sendParamChange(params) {
        this.send('paramChange', params);
    }

    sendPointMoved(index, position) {
        this.send('pointMoved', {
            index,
            position: { x: position.x, y: position.y, z: position.z }
        });
    }

    sendResetPoints() {
        this.send('resetPoints', {});
    }

    sendEffectorUpdate(effectors) {
        this.send('effectorUpdate', { effectors });
    }

    sendMorphState(state) {
        this.send('morphState', state);
    }

    ping() {
        this.send('ping', { timestamp: Date.now() });
    }

    get state() {
        if (!this.ws) return 'disconnected';
        switch (this.ws.readyState) {
            case WebSocket.CONNECTING: return 'connecting';
            case WebSocket.OPEN: return 'connected';
            case WebSocket.CLOSING: return 'closing';
            case WebSocket.CLOSED: return 'disconnected';
            default: return 'unknown';
        }
    }

    get isConnected() {
        return this.connected && this.ws?.readyState === WebSocket.OPEN;
    }
}

export default WebSocketClient;
