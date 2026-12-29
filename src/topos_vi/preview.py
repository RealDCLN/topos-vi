"""Offline preview renders of a CityModel (no Blender, no GPU)."""

from __future__ import annotations

import math
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from .build import SURFACE_SPECS, CityModel

# Order in which top-down layers are drawn (later = on top).
_TOP_LAYER_ORDER = [
    "terrain",
    "sand",
    "grass",
    "forest",
    "pitch",
    "bare_ground",
    "site_ground",
    "earth",
    "rock",
    "pavement",
    "pedestrian",
    "wood_deck",
    "pool_water",
    "parking_lot",
    "runway",
    "track",
    "tar",
    "asphalt",
]


def _rgb(hex_color: int) -> tuple[int, int, int]:
    return ((hex_color >> 16) & 255, (hex_color >> 8) & 255, hex_color & 255)


def render_top(
    model: CityModel,
    path: str | Path,
    width_px: int = 2400,
    title: str | None = None,
) -> Path:
    """Top-down map-style render (north up) with matplotlib."""
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.collections import PolyCollection
    from matplotlib.patches import Patch

    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)

    xmin, _ymin, zmin, xmax, _ymax, zmax = model.bounds
    w, h = xmax - xmin, zmax - zmin
    height_px = int(width_px * h / w)
    dpi = 150
    fig = plt.figure(figsize=(width_px / dpi, height_px / dpi), dpi=dpi)
    ax = fig.add_axes([0.0, 0.0, 1.0, 1.0])
    ax.set_xlim(xmin, xmax)
    ax.set_ylim(zmax, zmin)  # z grows south, so invert to put north up
    ax.set_aspect("equal")
    ax.axis("off")
    sea = _rgb(model.materials["water_sea"].color)
    fig.patch.set_facecolor(tuple(c / 255 for c in sea))
    ax.set_facecolor(tuple(c / 255 for c in sea))

    def add_material(mat_name: str, alpha: float = 1.0, zorder: float = 1.0, color=None):
        tris = model.triangles.get(mat_name)
        if tris is None or not len(tris):
            return
        polys = tris[:, :, [0, 2]]  # x, z
        rgb = color if color is not None else _rgb(model.materials[mat_name].color)
        coll = PolyCollection(
            polys,
            facecolors=[(rgb[0] / 255, rgb[1] / 255, rgb[2] / 255, alpha)],
            edgecolors="none",
            linewidths=0,
            antialiased=False,
            zorder=zorder,
        )
        ax.add_collection(coll)

    add_material("water_sea", zorder=0)
    add_material("terrain", zorder=1)
    for k, mat in enumerate(_TOP_LAYER_ORDER[1:]):
        add_material(mat, zorder=2 + k * 0.1)
    # Roofs on top: terracotta first, concrete second, so both read.
    add_material("roof_terracotta", zorder=10)
    add_material("roof_concrete", zorder=11)

    if title:
        ax.text(
            0.012,
            0.985,
            title,
            transform=ax.transAxes,
            ha="left",
            va="top",
            fontsize=13,
            color="#ffffff",
            fontweight="bold",
            bbox=dict(boxstyle="round,pad=0.45", facecolor="#1d2a33", edgecolor="none", alpha=0.72),
            zorder=20,
        )
        ax.text(
            0.988,
            0.012,
            "Topos VI preview  |  map data: Tarifas Heraklion (OpenStreetMap ODbL)",
            transform=ax.transAxes,
            ha="right",
            va="bottom",
            fontsize=7.5,
            color="#f2f6f8",
            bbox=dict(boxstyle="round,pad=0.3", facecolor="#1d2a33", edgecolor="none", alpha=0.55),
            zorder=20,
        )
        # North arrow
        ax.annotate(
            "N",
            xy=(0.965, 0.93),
            xytext=(0.965, 0.85),
            xycoords="axes fraction",
            textcoords="axes fraction",
            ha="center",
            va="center",
            fontsize=13,
            fontweight="bold",
            color="#ffffff",
            arrowprops=dict(arrowstyle="-|>", color="#ffffff", lw=2),
            zorder=20,
        )
    fig.savefig(path, dpi=dpi, facecolor=fig.get_facecolor())
    plt.close(fig)
    return path


def _normalize(v: np.ndarray) -> np.ndarray:
    n = np.linalg.norm(v)
    return v / n if n else v


def render_oblique(
    model: CityModel,
    path: str | Path,
    size: tuple[int, int] = (1920, 1200),
    yaw_deg: float = 14.0,
    pitch_deg: float = 28.0,
    margin: float = 0.03,
    haze: float = 0.22,
    max_triangles: int | None = None,
) -> Path:
    """Painter's-algorithm oblique render with PIL (software, no GPU).

    Camera looks roughly north (towards the sea).  yaw_deg turns the view
    clockwise (positive = looking north-east), pitch_deg tilts down.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    yaw, pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    fwd = np.array([math.sin(yaw) * math.cos(pitch), -math.sin(pitch), -math.cos(yaw) * math.cos(pitch)])
    right = _normalize(np.cross(fwd, np.array([0.0, 1.0, 0.0])))
    up = _normalize(np.cross(right, fwd))

    # Combine triangles and colours
    tris_list, col_list = [], []
    for mat_name, tris in model.triangles.items():
        if not len(tris):
            continue
        tris_list.append(tris.astype(np.float32))
        rgb = np.array(_rgb(model.materials[mat_name].color), dtype=np.float32) / 255.0
        col_list.append(np.tile(rgb, (len(tris), 1)))
    tris = np.concatenate(tris_list, axis=0)
    cols = np.concatenate(col_list, axis=0)

    # Back-face culling (single-sided geometry)
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    visible = normals @ fwd < 0
    tris, cols, normals = tris[visible], cols[visible], normals[visible]

    # Project
    sx = tris @ right
    sy = tris @ up
    depth = (tris @ fwd).mean(axis=1)

    W, H = size
    x0, x1 = float(sx.min()), float(sx.max())
    y0, y1 = float(sy.min()), float(sy.max())
    scale = min(W * (1 - 2 * margin) / (x1 - x0), H * (1 - 2 * margin) / (y1 - y0))
    cx = W / 2 - (x0 + x1) / 2 * scale
    cy = H / 2 + (y0 + y1) / 2 * scale
    px = sx * scale + cx
    py = cy - sy * scale

    # Shading: warm sun from the south-west, raised high
    sun = _normalize(np.array([-0.45, 0.85, 0.40]))
    nlen = np.linalg.norm(normals, axis=1)
    nlen[nlen == 0] = 1.0
    lambert = np.clip((normals @ sun) / nlen, 0.0, 1.0)
    shade = 0.52 + 0.48 * lambert
    dmin, dmax = float(depth.min()), float(depth.max())
    fog = haze * (depth - dmin) / max(dmax - dmin, 1e-6)
    fog_col = np.array([0.80, 0.86, 0.90], dtype=np.float32)
    shaded = cols * shade[:, None] * (1 - fog[:, None]) + fog_col * fog[:, None]
    rgb8 = np.clip(shaded * 255.0 + 0.5, 0, 255).astype(np.uint8)

    # Far triangles first
    order = np.argsort(-depth)
    if max_triangles is not None and len(order) > max_triangles:
        order = order[:max_triangles]
        all_depth = depth
    # Background: hazy sky gradient
    arr = np.zeros((H, W, 3), dtype=np.uint8)
    top = np.array([96, 150, 196], dtype=np.float32)
    horizon = np.array([214, 226, 232], dtype=np.float32)
    t = np.linspace(0, 1, H, dtype=np.float32)[:, None]
    grad = (top[None, :] * (1 - t) + horizon[None, :] * t)
    arr[:, :, :] = np.repeat(grad[:, None, :], W, axis=1).astype(np.uint8)
    img = Image.fromarray(arr, "RGB")
    draw = ImageDraw.Draw(img)

    p = np.empty((len(order), 3, 2), dtype=np.float32)
    p[:, :, 0] = px[order]
    p[:, :, 1] = py[order]
    c = rgb8[order]
    # cull triangles fully off-screen
    onscreen = ~(
        (p[:, :, 0].max(axis=1) < 0)
        | (p[:, :, 0].min(axis=1) > W)
        | (p[:, :, 1].max(axis=1) < 0)
        | (p[:, :, 1].min(axis=1) > H)
    )
    p, c = p[onscreen], c[onscreen]
    plist = p.tolist()
    clist = [tuple(int(v) for v in col) for col in c.tolist()]
    for pts, col in zip(plist, clist):
        draw.polygon(
            ((pts[0][0], pts[0][1]), (pts[1][0], pts[1][1]), (pts[2][0], pts[2][1])),
            fill=col,
        )
    img.save(path)
    return path
