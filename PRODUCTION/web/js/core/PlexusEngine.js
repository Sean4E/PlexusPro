/**
 * PlexusPro Core Engine (JavaScript)
 * ===================================
 * Matches Blender Python implementation exactly for sync compatibility.
 */

/**
 * Seeded Random Number Generator
 * Linear Congruential Generator matching Blender exactly.
 * Formula: s = (s * 9301 + 49297) % 233280
 */
export class SeededRandom {
    constructor(seed = 0) {
        this.s = seed;
    }

    next() {
        this.s = (this.s * 9301 + 49297) % 233280;
        return this.s / 233280;
    }

    reset(seed) {
        this.s = seed;
    }
}

/**
 * Shape Generator
 * Generates point distributions identical to Blender.
 */
export class ShapeGenerator {
    constructor(seed = 0) {
        this.rng = new SeededRandom(seed);
        this.seed = seed;
    }

    generate(shape, count, size, distribution = 'random') {
        this.rng.reset(this.seed);

        const generators = {
            cube: () => this._cube(count, size, distribution),
            sphere: () => this._sphere(count, size, distribution),
            grid: () => this._grid(count, size, distribution),
            torus: () => this._torus(count, size, distribution),
            cylinder: () => this._cylinder(count, size, distribution),
            helix: () => this._helix(count, size, distribution),
            spiral: () => this._spiral(count, size, distribution),
            wave: () => this._wave(count, size, distribution),
        };

        const generator = generators[shape.toLowerCase()] || generators.sphere;
        const points = generator();

        // Ensure exact count
        while (points.length < count) {
            points.push({ x: 0, y: 0, z: 0 });
        }
        return points.slice(0, count);
    }

    _cube(count, size, distribution) {
        const points = [];
        const half = size / 2;

        if (distribution === 'uniform') {
            const n = Math.ceil(Math.pow(count, 1/3));
            const spacing = size / Math.max(n - 1, 1);
            for (let x = 0; x < n; x++) {
                for (let y = 0; y < n; y++) {
                    for (let z = 0; z < n; z++) {
                        if (points.length >= count) break;
                        points.push({
                            x: x * spacing - half,
                            y: y * spacing - half,
                            z: z * spacing - half
                        });
                    }
                }
            }
        } else if (distribution === 'surface') {
            for (let i = 0; i < count; i++) {
                const face = Math.floor(this.rng.next() * 6);
                const u = (this.rng.next() - 0.5) * size;
                const v = (this.rng.next() - 0.5) * size;

                let p;
                if (face === 0) p = { x: half, y: u, z: v };
                else if (face === 1) p = { x: -half, y: u, z: v };
                else if (face === 2) p = { x: u, y: half, z: v };
                else if (face === 3) p = { x: u, y: -half, z: v };
                else if (face === 4) p = { x: u, y: v, z: half };
                else p = { x: u, y: v, z: -half };
                points.push(p);
            }
        } else { // random
            for (let i = 0; i < count; i++) {
                points.push({
                    x: (this.rng.next() - 0.5) * size,
                    y: (this.rng.next() - 0.5) * size,
                    z: (this.rng.next() - 0.5) * size
                });
            }
        }
        return points;
    }

    _sphere(count, size, distribution) {
        const points = [];
        const radius = size / 2;

        if (distribution === 'uniform') {
            // Fibonacci sphere - perfectly even distribution
            const goldenRatio = (1 + Math.sqrt(5)) / 2;
            for (let i = 0; i < count; i++) {
                const theta = 2 * Math.PI * i / goldenRatio;
                const phi = Math.acos(1 - 2 * (i + 0.5) / count);
                points.push({
                    x: radius * Math.sin(phi) * Math.cos(theta),
                    y: radius * Math.sin(phi) * Math.sin(theta),
                    z: radius * Math.cos(phi)
                });
            }
        } else if (distribution === 'surface') {
            // Random points on sphere surface
            for (let i = 0; i < count; i++) {
                const theta = this.rng.next() * Math.PI * 2;
                const phi = Math.acos(2 * this.rng.next() - 1);
                points.push({
                    x: radius * Math.sin(phi) * Math.cos(theta),
                    y: radius * Math.sin(phi) * Math.sin(theta),
                    z: radius * Math.cos(phi)
                });
            }
        } else { // random (volume) - matches Blender exactly
            for (let i = 0; i < count; i++) {
                const theta = this.rng.next() * Math.PI * 2;
                const phi = Math.acos(2 * this.rng.next() - 1);
                const r = radius * Math.pow(this.rng.next(), 1/3); // Cube root for uniform volume
                points.push({
                    x: r * Math.sin(phi) * Math.cos(theta),
                    y: r * Math.sin(phi) * Math.sin(theta),
                    z: r * Math.cos(phi)
                });
            }
        }
        return points;
    }

    _grid(count, size, distribution) {
        const points = [];
        const half = size / 2;
        const n = Math.ceil(Math.pow(count, 1/3));
        const spacing = size / Math.max(n - 1, 1);

        for (let x = 0; x < n; x++) {
            for (let y = 0; y < n; y++) {
                for (let z = 0; z < n; z++) {
                    if (points.length >= count) break;
                    let jitter = { x: 0, y: 0, z: 0 };
                    if (distribution === 'random') {
                        jitter = {
                            x: (this.rng.next() - 0.5) * spacing * 0.3,
                            y: (this.rng.next() - 0.5) * spacing * 0.3,
                            z: (this.rng.next() - 0.5) * spacing * 0.3
                        };
                    }
                    points.push({
                        x: x * spacing - half + jitter.x,
                        y: y * spacing - half + jitter.y,
                        z: z * spacing - half + jitter.z
                    });
                }
            }
        }
        return points;
    }

    _torus(count, size, distribution) {
        const points = [];
        const R = size / 2;
        const r = size / 6;

        for (let i = 0; i < count; i++) {
            const u = this.rng.next() * Math.PI * 2;
            const v = this.rng.next() * Math.PI * 2;
            points.push({
                x: (R + r * Math.cos(v)) * Math.cos(u),
                y: r * Math.sin(v),
                z: (R + r * Math.cos(v)) * Math.sin(u)
            });
        }
        return points;
    }

    _cylinder(count, size, distribution) {
        const points = [];
        const radius = size / 4;
        const height = size;

        for (let i = 0; i < count; i++) {
            const angle = this.rng.next() * Math.PI * 2;
            const y = (this.rng.next() - 0.5) * height;
            points.push({
                x: radius * Math.cos(angle),
                y: y,
                z: radius * Math.sin(angle)
            });
        }
        return points;
    }

    _helix(count, size, distribution) {
        const points = [];
        const turns = 3;
        const radius = size / 4;
        const height = size;

        for (let i = 0; i < count; i++) {
            const t = i / Math.max(count - 1, 1);
            const angle = t * turns * Math.PI * 2;
            const y = t * height - height / 2;
            points.push({
                x: radius * Math.cos(angle),
                y: y,
                z: radius * Math.sin(angle)
            });
        }
        return points;
    }

    _spiral(count, size, distribution) {
        const points = [];
        const height = size;

        for (let i = 0; i < count; i++) {
            const t = i / Math.max(count - 1, 1);
            const angle = t * 6 * Math.PI;
            const radius = (size / 2) * (0.2 + t * 0.8);
            const y = (t - 0.5) * height;
            points.push({
                x: radius * Math.cos(angle),
                y: y,
                z: radius * Math.sin(angle)
            });
        }
        return points;
    }

    _wave(count, size, distribution) {
        const points = [];
        const half = size / 2;
        const n = Math.ceil(Math.sqrt(count));

        for (let i = 0; i < count; i++) {
            const x = (i % n) / Math.max(n - 1, 1) * size - half;
            const z = Math.floor(i / n) / Math.max(n - 1, 1) * size - half;
            const y = Math.sin(x * 2) * Math.cos(z * 2) * half * 0.3;
            points.push({ x, y, z });
        }
        return points;
    }
}

/**
 * Connection Generator
 */
export class ConnectionGenerator {
    constructor(seed = 0) {
        this.rng = new SeededRandom(seed);
        this.seed = seed;
    }

    generate(points, options = {}) {
        const {
            mode = 'distance',
            maxDistance = 2.0,
            minDistance = 0.0,
            probability = 1.0,
            nearestCount = 3
        } = options;

        this.rng.reset(this.seed);

        if (mode === 'nearest') {
            return this._nearestN(points, nearestCount, maxDistance);
        }
        return this._distanceBased(points, maxDistance, minDistance, probability);
    }

    _distanceBased(points, maxDist, minDist, probability) {
        const connections = [];
        const n = points.length;

        for (let i = 0; i < n; i++) {
            for (let j = i + 1; j < n; j++) {
                const dist = this._distance(points[i], points[j]);
                if (dist >= minDist && dist <= maxDist) {
                    if (probability >= 1.0 || this.rng.next() <= probability) {
                        connections.push([i, j, dist]);
                    }
                }
            }
        }
        return connections;
    }

    _nearestN(points, n, maxDist) {
        const connections = [];
        const added = new Set();
        const numPoints = points.length;

        for (let i = 0; i < numPoints; i++) {
            const distances = [];
            for (let j = 0; j < numPoints; j++) {
                if (i !== j) {
                    const dist = this._distance(points[i], points[j]);
                    if (dist <= maxDist) {
                        distances.push({ j, dist });
                    }
                }
            }
            distances.sort((a, b) => a.dist - b.dist);

            for (const { j, dist } of distances.slice(0, n)) {
                const key = i < j ? `${i}-${j}` : `${j}-${i}`;
                if (!added.has(key)) {
                    added.add(key);
                    connections.push([Math.min(i, j), Math.max(i, j), dist]);
                }
            }
        }
        return connections;
    }

    _distance(p1, p2) {
        const dx = p1.x - p2.x;
        const dy = p1.y - p2.y;
        const dz = p1.z - p2.z;
        return Math.sqrt(dx * dx + dy * dy + dz * dz);
    }
}

/**
 * Main Plexus Engine
 */
export class PlexusEngine {
    constructor() {
        this.points = [];
        this.connections = [];
        this.customOffsets = [];
        this._originalPoints = [];
    }

    generate(params) {
        const {
            seed = 0,
            pointCount = 50,
            shape = 'sphere',
            distribution = 'random',
            size = 5.0,
            maxDistance = 2.0,
            minDistance = 0.0,
            probability = 1.0,
            connectionMode = 'distance',
            nearestCount = 3
        } = params;

        // Generate points
        const shapeGen = new ShapeGenerator(seed);
        this._originalPoints = shapeGen.generate(shape, pointCount, size, distribution);

        // Apply custom offsets
        this.points = this._applyOffsets(this._originalPoints);

        // Generate connections
        const connGen = new ConnectionGenerator(seed + 1000);
        this.connections = connGen.generate(this.points, {
            mode: connectionMode,
            maxDistance,
            minDistance,
            probability,
            nearestCount
        });

        return {
            points: this.points,
            connections: this.connections
        };
    }

    _applyOffsets(points) {
        return points.map((p, i) => {
            if (i < this.customOffsets.length && this.customOffsets[i]) {
                return {
                    x: p.x + this.customOffsets[i].x,
                    y: p.y + this.customOffsets[i].y,
                    z: p.z + this.customOffsets[i].z
                };
            }
            return { ...p };
        });
    }

    setPointOffset(index, offset) {
        while (this.customOffsets.length <= index) {
            this.customOffsets.push(null);
        }
        this.customOffsets[index] = { ...offset };
    }

    clearOffsets() {
        this.customOffsets = [];
    }

    getOriginalPoint(index) {
        if (index >= 0 && index < this._originalPoints.length) {
            return { ...this._originalPoints[index] };
        }
        return null;
    }

    toJSON() {
        return {
            points: this.points,
            connections: this.connections.map(c => [c[0], c[1]]),
            customOffsets: this.customOffsets
        };
    }

    fromJSON(data) {
        if (data.points) this.points = data.points;
        if (data.connections) {
            this.connections = data.connections.map(c => [c[0], c[1], 0]);
        }
        if (data.customOffsets) this.customOffsets = data.customOffsets;
    }
}

export default PlexusEngine;
