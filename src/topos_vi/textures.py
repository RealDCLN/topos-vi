"""Procedural tileable diffuse textures (DDS) for the GTA V add-on-map assets.

Sollumz embeds textures in the .ydr as DDS data, so this module writes plain
uncompressed A8R8G8B8 DDS files (64x64 by default: 16 KB each).  The patterns
are deterministic and stylised: asphalt grain, paving slabs, plaster, roof
tiles, grass, sea, dry earth.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from pathlib import Path

import numpy as np

TEX_SIZE = 64
TEX_PREFIX = "hv_"


@dataclass(frozen=True)
class TextureSpec:
    material: str  # Topos material name (palette key)
    texture: str  # name inside the game / DDS file stem, e.g. hv_asphalt
    pattern: str
    uv_scale: float  # texture repeats per metre


# material -> (pattern, uv_scale).  Materials not listed get ("mottle", 0.15).
_MATERIAL_STYLE: dict[str, tuple[str, float]] = {
    "asphalt": ("asphalt", 0.2),
    "tar": ("asphalt", 0.2),
    "runway": ("runway", 0.1),
    "parking_lot": ("asphalt", 0.2),
    "track": ("sand", 0.2),
    "pavement": ("paving", 0.2),
    "pedestrian": ("paving_warm", 0.2),
    "site_ground": ("terrain", 0.12),
    "bare_ground": ("terrain", 0.1),
    "earth": ("terrain", 0.12),
    "rock": ("plaster", 0.15),
    "sand": ("sand", 0.15),
    "grass": ("grass", 0.1),
    "forest": ("forest", 0.1),
    "pitch": ("grass", 0.12),
    "wood_deck": ("wood", 0.25),
    "pool_water": ("water", 0.2),
    "water_sea": ("water", 0.04),
    "terrain": ("terrain", 0.05),
    "roof_terracotta": ("roof_tile", 0.2),
    "roof_concrete": ("concrete", 0.15),
    "window_glass": ("glass", 0.2),
    "tree_leaves": ("forest", 0.25),
    "tree_trunk": ("wood", 0.35),
}


def texture_specs(materials) -> list[TextureSpec]:
    """One texture per material name in the palette (materials: dict[str, Material])."""
    specs: list[TextureSpec] = []
    for mat in materials:
        if mat.startswith("facade_"):
            pattern, scale = "plaster", 0.125
        else:
            pattern, scale = _MATERIAL_STYLE.get(mat, ("mottle", 0.15))
        specs.append(TextureSpec(material=mat, texture=TEX_PREFIX + mat, pattern=pattern, uv_scale=scale))
    return specs


# --------------------------------------------------------------------------- #
# Pattern generation
# --------------------------------------------------------------------------- #


def _hex_rgb(hex_color: int) -> np.ndarray:
    return np.array([(hex_color >> 16) & 255, (hex_color >> 8) & 255, hex_color & 255], dtype=np.float32) / 255.0


def _smooth_noise(rng: np.random.Generator, size: int, cells: int) -> np.ndarray:
    """Tileable value noise in [0, 1], shape (size, size)."""
    g = rng.random((cells, cells)).astype(np.float32)
    coords = np.linspace(0.0, cells, size, endpoint=False, dtype=np.float32)
    i0 = coords.astype(np.int32) % cells
    i1 = (i0 + 1) % cells
    f = coords - np.floor(coords)
    f = f * f * (3 - 2 * f)  # smoothstep
    a = g[np.ix_(i0, i0)]
    b = g[np.ix_(i0, i1)]
    c = g[np.ix_(i1, i0)]
    d = g[np.ix_(i1, i1)]
    top = a * (1 - f)[None, :] + b * f[None, :]
    bot = c * (1 - f)[None, :] + d * f[None, :]
    return top * (1 - f)[:, None] + bot * f[:, None]


def _mottle(rng, size, cells=8, amp=0.07) -> np.ndarray:
    return 1.0 + (_smooth_noise(rng, size, cells) - 0.5) * 2.0 * amp


def _grid_lines(size: int, period: int, offset: int = 0) -> np.ndarray:
    """1.0 on grid lines, 0.0 elsewhere."""
    idx = (np.arange(size) + offset) % period
    line = (idx == 0).astype(np.float32)
    return np.maximum(line[:, None], line[None, :])


def _cells(size: int, period: int, rng, variation: float) -> np.ndarray:
    """Per-cell brightness multiplier for a grid of `period` px cells."""
    n = size // period
    vals = 1.0 + (rng.random((n, n)).astype(np.float32) - 0.5) * 2.0 * variation
    return np.kron(vals, np.ones((period, period), dtype=np.float32))


def generate_texture(base_hex: int, pattern: str, seed: int, size: int = TEX_SIZE) -> np.ndarray:
    """Return an RGBA uint8 array (size, size, 4)."""
    rng = np.random.default_rng(seed)
    base = _hex_rgb(base_hex)
    rgb = np.ones((size, size, 3), dtype=np.float32) * base[None, None, :]

    def apply(mult: np.ndarray):
        nonlocal rgb
        rgb = rgb * mult[..., None]

    if pattern == "asphalt":
        apply(_mottle(rng, size, 16, 0.05))
        speck = rng.normal(0.0, 0.035, (size, size)).astype(np.float32)
        light = rng.random((size, size)) > 0.965
        speck[light] += 0.18
        apply(1.0 + speck)
    elif pattern == "runway":
        apply(_mottle(rng, size, 8, 0.04))
        apply(_cells(size, 16, rng, 0.03))
    elif pattern == "paving":
        apply(_mottle(rng, size, 16, 0.045))
        apply(_cells(size, 16, rng, 0.05))
        apply(1.0 - _grid_lines(size, 16) * 0.16)
    elif pattern == "paving_warm":
        apply(_mottle(rng, size, 16, 0.05))
        apply(_cells(size, 8, rng, 0.06))
        apply(1.0 - _grid_lines(size, 8) * 0.12)
    elif pattern == "plaster":
        apply(_mottle(rng, size, 4, 0.055))
        apply(_mottle(rng, size, 16, 0.025))
        streaks = 1.0 + (rng.random((1, size)).astype(np.float32) - 0.5) * 0.03
        apply(np.repeat(streaks, size, axis=0))
    elif pattern == "roof_tile":
        rows = 8
        cols = 8
        yy = np.arange(size)
        row = (yy // rows)
        apply(_mottle(rng, size, 8, 0.06))
        # horizontal shadow under each course and staggered vertical joins
        row_shadow = np.where(yy % rows == 0, 0.80, 1.0).astype(np.float32)
        apply(np.repeat(row_shadow[:, None], size, axis=1))
        seam = np.zeros((size, size), dtype=np.float32)
        for r in range(size // rows + 1):
            off = (cols // 2) if (r % 2) else 0
            y0, y1 = r * rows, min((r + 1) * rows, size)
            if y0 >= size:
                continue
            xs = (np.arange(size) + off) % cols
            seam[y0:y1, xs == 0] = 1.0
        apply(1.0 - seam * 0.22)
        apply(_cells(size, rows, rng, 0.05))
    elif pattern == "concrete":
        apply(_mottle(rng, size, 8, 0.075))
        apply(1.0 + rng.normal(0.0, 0.025, (size, size)).astype(np.float32))
    elif pattern == "glass":
        apply(_mottle(rng, size, 8, 0.05))
        # subtle vertical brightening (sky reflection towards the top)
        grad = np.linspace(0.94, 1.06, size, dtype=np.float32)[:, None]
        apply(np.repeat(grad, size, axis=1))
        # a few soft lighter reflection streaks
        streaks = rng.random((1, size)).astype(np.float32)
        streak = np.where(streaks > 0.86, (streaks - 0.86) * 0.9, 0.0).astype(np.float32)
        apply(1.0 + np.repeat(streak, size, axis=0) + (rng.random((size, 1)).astype(np.float32) - 0.5) * 0.02)
    elif pattern == "grass":
        apply(_mottle(rng, size, 6, 0.11))
        apply(1.0 + rng.normal(0.0, 0.07, (size, size)).astype(np.float32))
    elif pattern == "forest":
        apply(_mottle(rng, size, 6, 0.14))
        apply(1.0 + rng.normal(0.0, 0.08, (size, size)).astype(np.float32))
    elif pattern == "water":
        apply(_mottle(rng, size, 4, 0.08))
        apply(_mottle(rng, size, 12, 0.03))
    elif pattern == "sand":
        apply(_mottle(rng, size, 8, 0.055))
        apply(1.0 + rng.normal(0.0, 0.03, (size, size)).astype(np.float32))
    elif pattern == "terrain":
        apply(_mottle(rng, size, 6, 0.09))
        apply(_mottle(rng, size, 14, 0.04))
        apply(1.0 + rng.normal(0.0, 0.03, (size, size)).astype(np.float32))
    elif pattern == "wood":
        planks = (np.arange(size) % 8 == 0).astype(np.float32)
        grain = 1.0 + (rng.random((1, size)).astype(np.float32) - 0.5) * 0.06
        apply(np.repeat(grain, size, axis=0))
        apply(1.0 - planks[:, None] * 0.25)
        apply(_mottle(rng, size, 8, 0.05))
    else:  # mottle
        apply(_mottle(rng, size, 8, 0.07))
        apply(1.0 + rng.normal(0.0, 0.025, (size, size)).astype(np.float32))

    rgb = np.clip(rgb, 0.0, 1.0)
    out = np.empty((size, size, 4), dtype=np.uint8)
    out[:, :, :3] = (rgb * 255.0 + 0.5).astype(np.uint8)
    out[:, :, 3] = 255
    return out


# --------------------------------------------------------------------------- #
# DDS (uncompressed A8R8G8B8, i.e. BGRA byte order)
# --------------------------------------------------------------------------- #


def dds_bytes(rgba: np.ndarray) -> bytes:
    """Encode an (H, W, 4) RGBA uint8 image as an uncompressed DDS."""
    h, w, c = rgba.shape
    if c != 4:
        raise ValueError("expected RGBA")
    header = b"DDS " + struct.pack(
        "<7I",
        124,  # dwSize
        0x1 | 0x2 | 0x4 | 0x8 | 0x1000,  # CAPS | HEIGHT | WIDTH | PITCH | PIXELFORMAT
        h,
        w,
        w * 4,  # pitch
        0,  # depth
        1,  # mip map count
    )
    header += b"\x00" * 44  # dwReserved[11]
    header += struct.pack(
        "<II4s5I",
        32,  # dwSize of DDS_PIXELFORMAT
        0x41,  # DDPF_RGB | DDPF_ALPHAPIXELS
        b"\x00\x00\x00\x00",  # fourCC
        32,  # RGBBitCount
        0x00FF0000,  # R mask
        0x0000FF00,  # G mask
        0x000000FF,  # B mask
        0xFF000000,  # A mask
    )
    header += struct.pack("<5I", 0x1000, 0, 0, 0, 0)  # caps + 4 reserved
    bgra = rgba[:, :, [2, 1, 0, 3]].astype(np.uint8)
    return header + bgra.tobytes()


def write_dds(path: str | Path, rgba: np.ndarray) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(dds_bytes(rgba))
    return path
