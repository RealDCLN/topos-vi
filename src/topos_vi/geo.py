"""World coordinate system shared with the Tarifas Heraklion map.

Tarifas world space: x = metres east, z = metres SOUTH, y = up.
Origin (x = 0, z = 0) is a little north-west of the Lions fountain in Heraklion.
The map sheet is a 48 x 48 grid of 250 m chunks, from x0/z0 to x0+12000/z0+12000.

glTF / Three.js space used by the mesh exporters here is the same
(x east, y up, z south), which is right-handed with +Y up, matching how
Three.js (and therefore Tarifas) already uses it. Blender and Sollumz convert
it to Z-up with Y = north on import.
"""

from __future__ import annotations

import math

# Heraklion anchor (Tarifas src/cities/heraklion/city.js)
LAT0 = 35.339
LON0 = 25.133

_PHI = math.radians(LAT0)
M_LAT = 111132.92 - 559.82 * math.cos(2 * _PHI) + 1.175 * math.cos(4 * _PHI)
M_LON = 111412.84 * math.cos(_PHI) - 93.5 * math.cos(3 * _PHI)

X0 = -6000.0
Z0 = -1750.0
CHUNK = 250.0  # metres, chunk edge
CELL = 25.0  # metres, terrain grid step
NCX = 48  # chunks east-west
NCZ = 48  # chunks north-south
GRID_NX = int(NCX * CHUNK / CELL) + 1  # 481
GRID_NZ = int(NCZ * CHUNK / CELL) + 1  # 481

# Tarifas chunk fixed point: 50 units per metre (2 cm)
Q = 50.0

# Lift above the terrain for the different surface layers (metres)
ASPHALT_LIFT = 0.06
KERB_LIFT = 0.18
WATER_LIFT = 0.02


def to_world(lat: float, lon: float) -> tuple[float, float]:
    """(lat, lon) -> Tarifas world (x east, z south) in metres."""
    return (lon - LON0) * M_LON, -(lat - LAT0) * M_LAT


def to_latlon(x: float, z: float) -> tuple[float, float]:
    """Tarifas world (x east, z south) -> (lat, lon)."""
    return -z / M_LAT + LAT0, x / M_LON + LON0


def chunk_origin(i: int, j: int) -> tuple[float, float]:
    """World (x, z) of the north-west corner of chunk (i, j)."""
    return X0 + i * CHUNK, Z0 + j * CHUNK
