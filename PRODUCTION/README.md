# PlexusPro Production v1.0

Professional plexus generator ecosystem by 4E Virtual Design.

## Architecture

```
PRODUCTION/
├── blender/
│   └── plexus_pro/
│       ├── __init__.py          # Addon entry (50+ properties)
│       ├── core/
│       │   ├── __init__.py
│       │   ├── engine.py        # PlexusEngine + SeededRandom (LCG)
│       │   ├── shapes.py        # 10 shape generators
│       │   ├── connections.py   # Distance/Nearest/Delaunay
│       │   ├── effectors.py     # Block/Attract/Repel/Scale
│       │   └── morph.py         # 15 easing functions
│       ├── sync/
│       │   ├── __init__.py
│       │   ├── server.py        # WebSocket server (RFC 6455)
│       │   └── protocol.py      # Sync protocol v2.0
│       ├── ui/
│       │   ├── __init__.py
│       │   ├── panels.py        # Complete N-Panel UI
│       │   └── operators.py     # All Blender operators
│       └── editing/
│           ├── __init__.py
│           └── point_editor.py  # Interactive point editing
│
├── web/
│   ├── index.html               # Main web application
│   ├── css/
│   │   └── style.css            # Modern dark theme
│   └── js/
│       ├── PlexusApp.js         # Main orchestrator
│       ├── core/
│       │   └── PlexusEngine.js  # Exact Python mirror
│       ├── sync/
│       │   └── WebSocketClient.js  # Auto-reconnect
│       ├── rendering/
│       │   └── PlexusRenderer.js   # Three.js + editing
│       └── ui/
│           └── Controls.js      # Dynamic control panels
│
└── README.md
```

## Key Features

- **Deterministic Generation**: Same seed = same plexus on both platforms
- **Real-time Sync**: Bidirectional WebSocket communication
- **Interactive Editing**: Drag points in either interface
- **Effector System**: Block, Attract, Repel, Scale
- **Morphing**: Smooth shape transitions with easing
- **Multiple Sources**: Volume, Sphere, Grid, Mesh, Collection
- **Triangle Faces**: Optional face generation
- **Presets**: Save/load configurations

## Installation

### Blender Addon
1. Zip the `blender/plexus_pro` folder
2. Blender > Edit > Preferences > Add-ons > Install
3. Enable "Plexus Pro"

### Web Application
1. Open `web/index.html` in a browser
2. Or serve with any HTTP server

## Sync Protocol v2

```json
{
  "version": "2.0",
  "type": "fullSync",
  "timestamp": 1234567890,
  "state": {
    "seed": 12345,
    "pointCount": 50,
    "shape": "sphere",
    "distribution": "uniform",
    ...
  },
  "points": [[x,y,z], ...],
  "connections": [[i,j], ...],
  "customOffsets": [null, [dx,dy,dz], ...]
}
```
