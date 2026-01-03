/**
 * PlexusPro Three.js Renderer
 * ===========================
 * Renders plexus points, lines, and triangles with interactive editing.
 */

import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

export class PlexusRenderer {
    constructor(container, options = {}) {
        this.container = container;
        this.options = {
            backgroundColor: 0x0a0a0f,
            pointColor: 0x00f0ff,
            lineColor: 0x00f0ff,
            triangleColor: 0x3366ff,
            pointSize: 0.08,
            lineWidth: 0.01,
            pointEmission: 0.8,
            lineEmission: 0.3,
            lineOpacity: 0.5,
            triangleOpacity: 0.15,
            enablePostProcessing: true,
            ...options
        };

        this.scene = null;
        this.camera = null;
        this.renderer = null;
        this.controls = null;

        // Plexus objects
        this.pointsGroup = null;
        this.linesGroup = null;
        this.trianglesMesh = null;
        this.highlightSphere = null;

        // Materials
        this.pointMaterial = null;
        this.lineMaterial = null;
        this.triangleMaterial = null;
        this.highlightMaterial = null;

        // State
        this.points = [];
        this.connections = [];
        this.triangles = [];
        this.selectedPointIndex = -1;
        this.hoveredPointIndex = -1;

        // Callbacks
        this.onPointSelect = options.onPointSelect || (() => {});
        this.onPointMove = options.onPointMove || (() => {});
        this.onPointHover = options.onPointHover || (() => {});

        // Editing
        this.editMode = false;
        this.isDragging = false;
        this.dragPlane = new THREE.Plane();
        this.raycaster = new THREE.Raycaster();
        this.mouse = new THREE.Vector2();

        this._init();
    }

    _init() {
        // Scene
        this.scene = new THREE.Scene();
        this.scene.background = new THREE.Color(this.options.backgroundColor);

        // Camera
        const aspect = this.container.clientWidth / this.container.clientHeight;
        this.camera = new THREE.PerspectiveCamera(60, aspect, 0.1, 1000);
        this.camera.position.set(8, 6, 8);

        // Renderer
        this.renderer = new THREE.WebGLRenderer({
            antialias: true,
            alpha: true
        });
        this.renderer.setSize(this.container.clientWidth, this.container.clientHeight);
        this.renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
        this.container.appendChild(this.renderer.domElement);

        // Controls
        this.controls = new OrbitControls(this.camera, this.renderer.domElement);
        this.controls.enableDamping = true;
        this.controls.dampingFactor = 0.05;
        this.controls.minDistance = 2;
        this.controls.maxDistance = 50;

        // Lights
        const ambientLight = new THREE.AmbientLight(0xffffff, 0.3);
        this.scene.add(ambientLight);

        const directionalLight = new THREE.DirectionalLight(0xffffff, 0.7);
        directionalLight.position.set(5, 10, 7);
        this.scene.add(directionalLight);

        // Groups
        this.pointsGroup = new THREE.Group();
        this.linesGroup = new THREE.Group();
        this.scene.add(this.pointsGroup);
        this.scene.add(this.linesGroup);

        // Materials
        this._createMaterials();

        // Highlight sphere
        this._createHighlight();

        // Grid helper (optional)
        const gridHelper = new THREE.GridHelper(10, 10, 0x333333, 0x222222);
        gridHelper.position.y = -3;
        this.scene.add(gridHelper);

        // Events
        this._setupEvents();

        // Start render loop
        this._animate();
    }

    _createMaterials() {
        // Point material (emissive)
        this.pointMaterial = new THREE.MeshStandardMaterial({
            color: this.options.pointColor,
            emissive: this.options.pointColor,
            emissiveIntensity: this.options.pointEmission,
            metalness: 0.3,
            roughness: 0.4
        });

        // Line material
        this.lineMaterial = new THREE.MeshStandardMaterial({
            color: this.options.lineColor,
            emissive: this.options.lineColor,
            emissiveIntensity: this.options.lineEmission,
            metalness: 0.2,
            roughness: 0.6,
            transparent: true,
            opacity: this.options.lineOpacity
        });

        // Triangle material
        this.triangleMaterial = new THREE.MeshStandardMaterial({
            color: this.options.triangleColor,
            emissive: this.options.triangleColor,
            emissiveIntensity: 0.3,
            transparent: true,
            opacity: this.options.triangleOpacity,
            side: THREE.DoubleSide,
            depthWrite: false
        });

        // Highlight material
        this.highlightMaterial = new THREE.MeshStandardMaterial({
            color: 0xffff00,
            emissive: 0xffff00,
            emissiveIntensity: 2.0,
            transparent: true,
            opacity: 0.8
        });
    }

    _createHighlight() {
        const geometry = new THREE.SphereGeometry(0.15, 16, 16);
        this.highlightSphere = new THREE.Mesh(geometry, this.highlightMaterial);
        this.highlightSphere.visible = false;
        this.scene.add(this.highlightSphere);
    }

    _setupEvents() {
        // Resize
        window.addEventListener('resize', () => this._onResize());

        // Mouse events for editing
        this.renderer.domElement.addEventListener('mousedown', (e) => this._onMouseDown(e));
        this.renderer.domElement.addEventListener('mousemove', (e) => this._onMouseMove(e));
        this.renderer.domElement.addEventListener('mouseup', (e) => this._onMouseUp(e));
    }

    _onResize() {
        const width = this.container.clientWidth;
        const height = this.container.clientHeight;

        this.camera.aspect = width / height;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(width, height);
    }

    _onMouseDown(event) {
        if (!this.editMode) return;

        this._updateMouse(event);
        const index = this._raycastPoints();

        if (index !== -1) {
            this.selectedPointIndex = index;
            this.isDragging = true;
            this.controls.enabled = false;

            // Set up drag plane
            const point = this.points[index];
            const cameraDir = new THREE.Vector3();
            this.camera.getWorldDirection(cameraDir);
            this.dragPlane.setFromNormalAndCoplanarPoint(cameraDir.negate(), point);

            this.onPointSelect(index, point);
            this._updateHighlight();
        }
    }

    _onMouseMove(event) {
        this._updateMouse(event);

        if (this.editMode && this.isDragging && this.selectedPointIndex !== -1) {
            // Drag point
            const intersection = new THREE.Vector3();
            this.raycaster.setFromCamera(this.mouse, this.camera);

            if (this.raycaster.ray.intersectPlane(this.dragPlane, intersection)) {
                this.points[this.selectedPointIndex].copy(intersection);
                this._updatePointMesh(this.selectedPointIndex);
                this._updateLines();
                this._updateHighlight();
                this.onPointMove(this.selectedPointIndex, intersection);
            }
        } else if (this.editMode) {
            // Hover detection
            const index = this._raycastPoints();
            if (index !== this.hoveredPointIndex) {
                this.hoveredPointIndex = index;
                this.onPointHover(index, index !== -1 ? this.points[index] : null);

                // Update cursor
                this.renderer.domElement.style.cursor = index !== -1 ? 'pointer' : 'default';
            }
        }
    }

    _onMouseUp(event) {
        if (this.isDragging) {
            this.isDragging = false;
            this.controls.enabled = true;
        }
    }

    _updateMouse(event) {
        const rect = this.renderer.domElement.getBoundingClientRect();
        this.mouse.x = ((event.clientX - rect.left) / rect.width) * 2 - 1;
        this.mouse.y = -((event.clientY - rect.top) / rect.height) * 2 + 1;
    }

    _raycastPoints() {
        if (this.points.length === 0) return -1;

        this.raycaster.setFromCamera(this.mouse, this.camera);
        const threshold = this.options.pointSize * 2;

        let closestIndex = -1;
        let closestDistance = Infinity;

        for (let i = 0; i < this.points.length; i++) {
            const point = this.points[i];
            const distance = this.raycaster.ray.distanceToPoint(point);

            if (distance < threshold && distance < closestDistance) {
                closestDistance = distance;
                closestIndex = i;
            }
        }

        return closestIndex;
    }

    _updateHighlight() {
        if (this.selectedPointIndex !== -1 && this.selectedPointIndex < this.points.length) {
            this.highlightSphere.position.copy(this.points[this.selectedPointIndex]);
            this.highlightSphere.visible = true;
        } else {
            this.highlightSphere.visible = false;
        }
    }

    _animate() {
        requestAnimationFrame(() => this._animate());
        this.controls.update();
        this.renderer.render(this.scene, this.camera);
    }

    // === Public API ===

    setPlexusData(data) {
        const { points, connections, triangles = [] } = data;

        // Store points as Three.js vectors
        this.points = points.map(p => new THREE.Vector3(p.x, p.y, p.z));
        this.connections = connections;
        this.triangles = triangles;

        this._rebuildGeometry();
    }

    _rebuildGeometry() {
        this._buildPoints();
        this._buildLines();
        this._buildTriangles();
        this._updateHighlight();
    }

    _buildPoints() {
        // Clear existing
        while (this.pointsGroup.children.length > 0) {
            const mesh = this.pointsGroup.children[0];
            mesh.geometry.dispose();
            this.pointsGroup.remove(mesh);
        }

        // Create icosphere geometry (shared)
        const pointGeometry = new THREE.IcosahedronGeometry(this.options.pointSize, 1);

        // Create mesh for each point
        for (const point of this.points) {
            const mesh = new THREE.Mesh(pointGeometry, this.pointMaterial);
            mesh.position.copy(point);
            this.pointsGroup.add(mesh);
        }
    }

    _updatePointMesh(index) {
        if (index < this.pointsGroup.children.length) {
            this.pointsGroup.children[index].position.copy(this.points[index]);
        }
    }

    _buildLines() {
        // Clear existing
        while (this.linesGroup.children.length > 0) {
            const mesh = this.linesGroup.children[0];
            mesh.geometry.dispose();
            this.linesGroup.remove(mesh);
        }

        // Create tube for each connection
        for (const conn of this.connections) {
            const [i, j] = conn;
            if (i >= this.points.length || j >= this.points.length) continue;

            const start = this.points[i];
            const end = this.points[j];

            const path = new THREE.LineCurve3(start, end);
            const tubeGeometry = new THREE.TubeGeometry(
                path,
                1,
                this.options.lineWidth,
                8,
                false
            );

            const mesh = new THREE.Mesh(tubeGeometry, this.lineMaterial);
            this.linesGroup.add(mesh);
        }
    }

    _updateLines() {
        // Rebuild all lines (could optimize to update specific connections)
        this._buildLines();
    }

    _buildTriangles() {
        // Remove existing
        if (this.trianglesMesh) {
            this.trianglesMesh.geometry.dispose();
            this.scene.remove(this.trianglesMesh);
            this.trianglesMesh = null;
        }

        if (this.triangles.length === 0) return;

        // Build geometry from triangles
        const positions = [];
        const indices = [];
        let vertIndex = 0;

        for (const tri of this.triangles) {
            const [i, j, k] = tri;
            if (i >= this.points.length || j >= this.points.length || k >= this.points.length) {
                continue;
            }

            const p1 = this.points[i];
            const p2 = this.points[j];
            const p3 = this.points[k];

            positions.push(p1.x, p1.y, p1.z);
            positions.push(p2.x, p2.y, p2.z);
            positions.push(p3.x, p3.y, p3.z);

            indices.push(vertIndex, vertIndex + 1, vertIndex + 2);
            vertIndex += 3;
        }

        if (positions.length === 0) return;

        const geometry = new THREE.BufferGeometry();
        geometry.setAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
        geometry.setIndex(indices);
        geometry.computeVertexNormals();

        this.trianglesMesh = new THREE.Mesh(geometry, this.triangleMaterial);
        this.scene.add(this.trianglesMesh);
    }

    updatePoint(index, position) {
        if (index < 0 || index >= this.points.length) return;

        this.points[index].set(position.x, position.y, position.z);
        this._updatePointMesh(index);
        this._updateLines();

        if (index === this.selectedPointIndex) {
            this._updateHighlight();
        }
    }

    setEditMode(enabled) {
        this.editMode = enabled;
        if (!enabled) {
            this.selectedPointIndex = -1;
            this.hoveredPointIndex = -1;
            this.isDragging = false;
            this._updateHighlight();
            this.renderer.domElement.style.cursor = 'default';
        }
    }

    selectPoint(index) {
        this.selectedPointIndex = index;
        this._updateHighlight();
    }

    deselectPoint() {
        this.selectedPointIndex = -1;
        this._updateHighlight();
    }

    // === Visual Settings ===

    setPointColor(color) {
        this.options.pointColor = color;
        this.pointMaterial.color.set(color);
        this.pointMaterial.emissive.set(color);
    }

    setLineColor(color) {
        this.options.lineColor = color;
        this.lineMaterial.color.set(color);
        this.lineMaterial.emissive.set(color);
    }

    setTriangleColor(color) {
        this.options.triangleColor = color;
        this.triangleMaterial.color.set(color);
        this.triangleMaterial.emissive.set(color);
    }

    setPointSize(size) {
        this.options.pointSize = size;
        this._buildPoints();
    }

    setLineWidth(width) {
        this.options.lineWidth = width;
        this._buildLines();
    }

    setPointEmission(intensity) {
        this.options.pointEmission = intensity;
        this.pointMaterial.emissiveIntensity = intensity;
    }

    setLineEmission(intensity) {
        this.options.lineEmission = intensity;
        this.lineMaterial.emissiveIntensity = intensity;
    }

    setLineOpacity(opacity) {
        this.options.lineOpacity = opacity;
        this.lineMaterial.opacity = opacity;
    }

    setTriangleOpacity(opacity) {
        this.options.triangleOpacity = opacity;
        this.triangleMaterial.opacity = opacity;
    }

    setBackgroundColor(color) {
        this.scene.background.set(color);
    }

    // === Camera ===

    resetCamera() {
        this.camera.position.set(8, 6, 8);
        this.camera.lookAt(0, 0, 0);
        this.controls.reset();
    }

    focusOnPlexus() {
        if (this.points.length === 0) return;

        // Calculate bounding box
        const box = new THREE.Box3();
        for (const point of this.points) {
            box.expandByPoint(point);
        }

        const center = box.getCenter(new THREE.Vector3());
        const size = box.getSize(new THREE.Vector3());
        const maxDim = Math.max(size.x, size.y, size.z);

        this.controls.target.copy(center);
        this.camera.position.copy(center).add(new THREE.Vector3(maxDim * 1.5, maxDim, maxDim * 1.5));
        this.controls.update();
    }

    // === Cleanup ===

    dispose() {
        // Dispose geometries and materials
        this.pointsGroup.traverse(obj => {
            if (obj.geometry) obj.geometry.dispose();
        });
        this.linesGroup.traverse(obj => {
            if (obj.geometry) obj.geometry.dispose();
        });

        if (this.trianglesMesh) {
            this.trianglesMesh.geometry.dispose();
        }

        this.pointMaterial.dispose();
        this.lineMaterial.dispose();
        this.triangleMaterial.dispose();
        this.highlightMaterial.dispose();

        this.renderer.dispose();
        this.container.removeChild(this.renderer.domElement);
    }
}

export default PlexusRenderer;
