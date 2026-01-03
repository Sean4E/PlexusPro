/**
 * PlexusPro Main Application
 * ==========================
 * Orchestrates engine, renderer, controls, and sync.
 */

import { PlexusEngine } from './core/PlexusEngine.js';
import { PlexusRenderer } from './rendering/PlexusRenderer.js';
import { WebSocketClient } from './sync/WebSocketClient.js';
import { Controls, PLEXUS_CONTROLS_CONFIG } from './ui/Controls.js';

export class PlexusApp {
    constructor() {
        this.engine = new PlexusEngine();
        this.renderer = null;
        this.controls = null;
        this.wsClient = null;

        // Current parameters
        this.params = {
            seed: 0,
            pointCount: 50,
            shape: 'sphere',
            distribution: 'random',
            size: 5.0,
            maxDistance: 2.0,
            minDistance: 0.0,
            probability: 1.0,
            connectionMode: 'distance',
            nearestCount: 3,
            enablePoints: true,
            enableLines: true,
            enableTriangles: false,
            triangleMaxEdge: 2.5,
            triangleMaxArea: 3.0,
            editMode: false
        };

        // Visual settings
        this.visual = {
            pointSize: 0.08,
            pointColor: '#00f0ff',
            pointEmission: 0.8,
            lineWidth: 0.01,
            lineColor: '#00f0ff',
            lineEmission: 0.3,
            lineOpacity: 0.5,
            triangleColor: '#3366ff',
            triangleOpacity: 0.15
        };

        // State
        this.syncEnabled = false;
        this.lastSyncTime = 0;
    }

    init(containerSelector, controlsSelector) {
        // Initialize renderer
        const container = document.querySelector(containerSelector);
        if (!container) {
            throw new Error(`Container not found: ${containerSelector}`);
        }

        this.renderer = new PlexusRenderer(container, {
            ...this.visual,
            onPointSelect: (index, pos) => this._onPointSelect(index, pos),
            onPointMove: (index, pos) => this._onPointMove(index, pos),
            onPointHover: (index, pos) => this._onPointHover(index, pos)
        });

        // Initialize controls
        const controlsContainer = document.querySelector(controlsSelector);
        if (controlsContainer) {
            this.controls = new Controls(controlsContainer, (id, value, param) => {
                this._onControlChange(id, value, param);
            });
            this.controls.init(PLEXUS_CONTROLS_CONFIG);
        }

        // Initialize WebSocket client
        this.wsClient = new WebSocketClient({
            url: 'ws://localhost:8765',
            onConnect: () => this._onWsConnect(),
            onDisconnect: () => this._onWsDisconnect(),
            onMessage: (type, payload) => this._onWsMessage(type, payload),
            onError: (error) => this._onWsError(error),
            onStateChange: (state, info) => this._onWsStateChange(state, info)
        });

        // Generate initial plexus
        this._generate();

        // Update status
        this._updateStatus('Ready');

        return this;
    }

    // === Generation ===

    _generate() {
        const data = this.engine.generate(this.params);
        this.renderer.setPlexusData(data);
        this._updateStats(data);

        // Sync to Blender if connected
        if (this.syncEnabled) {
            this._syncToBlender();
        }
    }

    _updateStats(data) {
        const statsEl = document.getElementById('stats');
        if (statsEl) {
            statsEl.innerHTML = `
                Points: ${data.points.length} |
                Connections: ${data.connections.length} |
                Triangles: ${data.triangles?.length || 0}
            `;
        }
    }

    // === Control Handling ===

    _onControlChange(id, value, param) {
        // Handle actions
        if (param === 'connect') {
            this.connect();
            return;
        }
        if (param === 'sync') {
            this._syncToBlender();
            return;
        }
        if (param === 'resetPoints') {
            this.resetPoints();
            return;
        }

        // Handle visual parameters
        if (this._isVisualParam(id)) {
            this._updateVisual(id, value);
            return;
        }

        // Handle edit mode
        if (id === 'editMode') {
            this.renderer.setEditMode(value);
            return;
        }

        // Handle generation parameters
        if (param && param in this.params) {
            this.params[param] = value;
            this._generate();
        }
    }

    _isVisualParam(id) {
        return ['pointSize', 'pointColor', 'pointEmission',
                'lineWidth', 'lineColor', 'lineEmission', 'lineOpacity',
                'triangleColor', 'triangleOpacity'].includes(id);
    }

    _updateVisual(id, value) {
        this.visual[id] = value;

        switch (id) {
            case 'pointSize':
                this.renderer.setPointSize(value);
                break;
            case 'pointColor':
                this.renderer.setPointColor(value);
                break;
            case 'pointEmission':
                this.renderer.setPointEmission(value);
                break;
            case 'lineWidth':
                this.renderer.setLineWidth(value);
                break;
            case 'lineColor':
                this.renderer.setLineColor(value);
                break;
            case 'lineEmission':
                this.renderer.setLineEmission(value);
                break;
            case 'lineOpacity':
                this.renderer.setLineOpacity(value);
                break;
            case 'triangleColor':
                this.renderer.setTriangleColor(value);
                break;
            case 'triangleOpacity':
                this.renderer.setTriangleOpacity(value);
                break;
        }
    }

    // === Point Editing ===

    _onPointSelect(index, position) {
        console.log(`Selected point ${index}`, position);
    }

    _onPointMove(index, position) {
        // Store offset in engine
        const original = this.engine.getOriginalPoint(index);
        if (original) {
            this.engine.setPointOffset(index, {
                x: position.x - original.x,
                y: position.y - original.y,
                z: position.z - original.z
            });
        }

        // Sync to Blender
        if (this.syncEnabled) {
            this.wsClient.sendPointMoved(index, position);
        }
    }

    _onPointHover(index, position) {
        const hoverEl = document.getElementById('hover-info');
        if (hoverEl) {
            if (index !== -1 && position) {
                hoverEl.textContent = `Point ${index}: (${position.x.toFixed(2)}, ${position.y.toFixed(2)}, ${position.z.toFixed(2)})`;
            } else {
                hoverEl.textContent = '';
            }
        }
    }

    resetPoints() {
        this.engine.clearOffsets();
        this._generate();

        if (this.syncEnabled) {
            this.wsClient.sendResetPoints();
        }
    }

    // === WebSocket ===

    connect() {
        this._updateStatus('Connecting...');
        this.wsClient.connect().catch(err => {
            this._updateStatus('Connection failed');
        });
    }

    disconnect() {
        this.wsClient.disconnect();
    }

    _onWsConnect() {
        this.syncEnabled = true;
        this._updateStatus('Connected to Blender');
        this._updateConnectionButton(true);

        // Request full sync from Blender
        this.wsClient.requestFullSync();
    }

    _onWsDisconnect() {
        this.syncEnabled = false;
        this._updateStatus('Disconnected');
        this._updateConnectionButton(false);
    }

    _onWsMessage(type, payload) {
        switch (type) {
            case 'fullSync':
                this._handleFullSync(payload);
                break;

            case 'paramChange':
                this._handleParamChange(payload);
                break;

            case 'pointMoved':
                this._handlePointMoved(payload);
                break;

            case 'resetPoints':
                this.engine.clearOffsets();
                this._generate();
                break;

            case 'latency':
                console.log(`Latency: ${payload.latency}ms`);
                break;
        }
    }

    _onWsError(error) {
        console.error('WebSocket error:', error);
        this._updateStatus('Connection error');
    }

    _onWsStateChange(state, info) {
        if (state === 'reconnecting') {
            this._updateStatus(`Reconnecting... (${info.attempts}/${info.maxAttempts})`);
        }
    }

    _handleFullSync(payload) {
        // Update parameters (Blender sends 'state', support both 'state' and 'params')
        const params = payload.state || payload.params;
        if (params) {
            this._applyParams(params);
        }

        // Update visual settings
        if (payload.visual) {
            this._applyVisual(payload.visual);
        }

        // Regenerate
        this._generate();
    }

    _handleParamChange(payload) {
        // Map Blender params to web params
        const paramMap = {
            point_count: 'pointCount',
            shape: 'shape',
            distribution: 'distribution',
            size: 'size',
            max_distance: 'maxDistance',
            min_distance: 'minDistance',
            probability: 'probability',
            connection_mode: 'connectionMode',
            nearest_count: 'nearestCount',
            seed: 'seed',
            enable_points: 'enablePoints',
            enable_lines: 'enableLines',
            enable_triangles: 'enableTriangles',
            triangle_max_edge: 'triangleMaxEdge'
        };

        for (const [blenderKey, value] of Object.entries(payload)) {
            const webKey = paramMap[blenderKey] || blenderKey;
            if (webKey in this.params) {
                this.params[webKey] = value;

                // Update control
                if (this.controls) {
                    this.controls.setValue(webKey, value, true);
                }
            }
        }

        this._generate();
    }

    _handlePointMoved(payload) {
        const { index, position } = payload;
        if (index >= 0 && position) {
            this.renderer.updatePoint(index, position);

            // Store offset
            const original = this.engine.getOriginalPoint(index);
            if (original) {
                this.engine.setPointOffset(index, {
                    x: position.x - original.x,
                    y: position.y - original.y,
                    z: position.z - original.z
                });
            }
        }
    }

    _syncToBlender() {
        if (!this.syncEnabled) return;

        // Convert web params to Blender format
        const blenderParams = {
            point_count: this.params.pointCount,
            shape: this.params.shape.toUpperCase(),
            distribution: this.params.distribution.toUpperCase(),
            size: this.params.size,
            max_distance: this.params.maxDistance,
            min_distance: this.params.minDistance,
            probability: this.params.probability,
            connection_mode: this.params.connectionMode.toUpperCase(),
            nearest_count: this.params.nearestCount,
            seed: this.params.seed,
            enable_points: this.params.enablePoints,
            enable_lines: this.params.enableLines,
            enable_triangles: this.params.enableTriangles,
            triangle_max_edge: this.params.triangleMaxEdge
        };

        this.wsClient.sendParamChange(blenderParams);
    }

    _applyParams(params) {
        const paramMap = {
            point_count: 'pointCount',
            shape: 'shape',
            distribution: 'distribution',
            size: 'size',
            max_distance: 'maxDistance',
            min_distance: 'minDistance',
            probability: 'probability',
            connection_mode: 'connectionMode',
            nearest_count: 'nearestCount',
            seed: 'seed'
        };

        for (const [blenderKey, value] of Object.entries(params)) {
            const webKey = paramMap[blenderKey] || blenderKey;
            if (webKey in this.params) {
                // Convert uppercase enums to lowercase
                this.params[webKey] = typeof value === 'string' ? value.toLowerCase() : value;

                if (this.controls) {
                    this.controls.setValue(webKey, this.params[webKey], true);
                }
            }
        }
    }

    _applyVisual(visual) {
        for (const [key, value] of Object.entries(visual)) {
            if (key in this.visual) {
                this.visual[key] = value;
                this._updateVisual(key, value);

                if (this.controls) {
                    this.controls.setValue(key, value, true);
                }
            }
        }
    }

    // === UI Updates ===

    _updateStatus(message) {
        const statusEl = document.getElementById('sync-status');
        if (statusEl) {
            statusEl.textContent = message;
            statusEl.className = this.syncEnabled ? 'connected' : '';
        }
    }

    _updateConnectionButton(connected) {
        const btn = document.getElementById('connectBtn');
        if (btn) {
            btn.textContent = connected ? 'Disconnect' : 'Connect to Blender';
        }
    }

    // === Public API ===

    setParam(key, value) {
        if (key in this.params) {
            this.params[key] = value;
            if (this.controls) {
                this.controls.setValue(key, value, true);
            }
            this._generate();
        }
    }

    getParams() {
        return { ...this.params };
    }

    getEngine() {
        return this.engine;
    }

    getRenderer() {
        return this.renderer;
    }

    exportJSON() {
        return JSON.stringify({
            params: this.params,
            visual: this.visual,
            customOffsets: this.engine.customOffsets
        }, null, 2);
    }

    importJSON(json) {
        try {
            const data = typeof json === 'string' ? JSON.parse(json) : json;

            if (data.params) {
                this._applyParams(data.params);
            }
            if (data.visual) {
                this._applyVisual(data.visual);
            }
            if (data.customOffsets) {
                this.engine.customOffsets = data.customOffsets;
            }

            this._generate();
        } catch (e) {
            console.error('Failed to import JSON:', e);
        }
    }
}

// Auto-initialize if container exists
document.addEventListener('DOMContentLoaded', () => {
    const container = document.getElementById('plexus-container');
    const controls = document.getElementById('controls-panel');

    if (container) {
        window.plexusApp = new PlexusApp().init('#plexus-container', '#controls-panel');
    }
});

export default PlexusApp;
