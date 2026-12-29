"""Build a stylised 3D city model from Tarifas Heraklion chunk data.

Output is a set of triangle soups keyed by material name, in glTF space
(x east, y up, z south), all triangles flat-shaded (unshared vertices).
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
from shapely.geometry import Polygon

from . import geo
from .places import District
from .tarifas import HeightField, TarifasSource, iter_buildings

# --------------------------------------------------------------------------- #
# Palette
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Material:
    name: str
    color: int  # sRGB hex
    roughness: float = 0.9
    metallic: float = 0.0


# Tarifas surface layers -> (material name, sRGB colour, lift above terrain)
# lift values: "asphalt" / "track" sit almost on the terrain, everything else
# is a raised pavement / kerb layer, water is nearly at terrain level.
SURFACE_SPECS: list[tuple[str, str, int, str]] = [
    ("asphalt", "asphalt", 0x3B3E44, "road"),
    ("tar", "tar", 0x34363B, "kerb"),
    ("run", "runway", 0x595C62, "kerb"),
    ("lot", "parking_lot", 0x6D6E71, "kerb"),
    ("track", "track", 0xB48C63, "road"),
    ("walk", "pavement", 0xD3C8B4, "kerb"),
    ("ped", "pedestrian", 0xC9B594, "kerb"),
    ("site", "site_ground", 0xBCAD94, "kerb"),
    ("ground", "bare_ground", 0xC7B58E, "kerb"),
    ("earth", "earth", 0xA78A62, "kerb"),
    ("rock", "rock", 0xB2A38B, "kerb"),
    ("sand", "sand", 0xE2D1AB, "kerb"),
    ("grass", "grass", 0x84A25A, "kerb"),
    ("forest", "forest", 0x5E7E49, "kerb"),
    ("pitch", "pitch", 0x699F5E, "kerb"),
    ("wood", "wood_deck", 0x7A5A3E, "kerb"),
    ("water", "pool_water", 0x2F7F96, "water"),
]

# Facade colours: the Tarifas/Athens palette of off-whites, creams, ochres,
# terracotta, pinks and cut stone plus a colourful minority of pastels.
TINTS: list[int] = [
    0xF2F1EE, 0xEDE9E0, 0xE9DFCA, 0xEEF0F0, 0xE6DAC2, 0xF5F3EE, 0xE6E6E3,
    0xEBDCBD, 0xEEEBE5, 0xF0E6D6, 0xE3D5B8, 0xE9EBEA,
    0xE9C79C, 0xDFA985, 0xEDD3A0, 0xE0B8AE, 0xC6D0CE, 0xF3EFE6,
    0xD9CAAC, 0xCBBB9C, 0xE0D2B4, 0xC6BCA8,
    0xEFD9CB, 0xC4C2BC, 0xE6C4A8, 0xCDD6D0, 0xB3B0A8, 0xE9D49E, 0xD9A688, 0xD2C1A6,
]

TERRAIN_COLOR = 0xB9AC86  # dry Greek lowland earth
SEA_COLOR = 0x27788F  # Cretan sea
ROOF_TERRACOTTA = 0xB0674A
ROOF_CONCRETE = 0xB5AA98


def facade_material(index: int) -> str:
    return f"facade_{index:02d}"


def palette() -> dict[str, Material]:
    mats: dict[str, Material] = {}
    for idx, hexcol in enumerate(TINTS):
        mats[facade_material(idx)] = Material(facade_material(idx), hexcol, 0.85)
    mats["roof_terracotta"] = Material("roof_terracotta", ROOF_TERRACOTTA, 0.9)
    mats["roof_concrete"] = Material("roof_concrete", ROOF_CONCRETE, 0.9)
    mats["terrain"] = Material("terrain", TERRAIN_COLOR, 1.0)
    mats["water_sea"] = Material("water_sea", SEA_COLOR, 0.25)
    for _src, name, hexcol, _lift in SURFACE_SPECS:
        mats[name] = Material(name, hexcol, 0.9)
    mats["window_glass"] = Material("window_glass", 0x2A3947, 0.25)
    mats["tree_leaves"] = Material("tree_leaves", 0x4F7A3A, 0.95)
    mats["tree_trunk"] = Material("tree_trunk", 0x5B4632, 0.95)
    return mats


# --------------------------------------------------------------------------- #
# Deterministic hash / facade tint selection, following the Tarifas map tools
# (tools/grid.mjs rnd(), tools/geo.mjs TINTS + tintIndex()); see CREDITS.md
# --------------------------------------------------------------------------- #


def _imul(a: int, b: int) -> int:
    return ((a & 0xFFFFFFFF) * (b & 0xFFFFFFFF)) & 0xFFFFFFFF


def js_rnd(a: int, b: int = 0, c: int = 0) -> float:
    h = (_imul(a, 374761393) + _imul(b, 668265263) + _imul(c, 2147483647)) & 0xFFFFFFFF
    h = _imul(h ^ (h >> 13), 1274126177)
    h ^= h >> 16
    h = _imul(h, 2246822519)
    h ^= h >> 13
    return h / 4294967296.0


def tint_index(seed: int, style: int) -> int:
    if style == 1:
        return 12 + int(js_rnd(seed, 40) * 6)
    if style == 4:
        return 5
    if style == 7:
        return 18 + int(js_rnd(seed, 42) * 4)
    if js_rnd(seed, 43) < 0.32:
        return 22 + int(js_rnd(seed, 44) * 8)
    return int(js_rnd(seed, 41) * 12)


# --------------------------------------------------------------------------- #
# Model container
# --------------------------------------------------------------------------- #


@dataclass
class CityModel:
    place: District
    materials: dict[str, Material]
    triangles: dict[str, np.ndarray]
    stats: dict = field(default_factory=dict)
    bounds: tuple[float, float, float, float, float, float] = (0, 0, 0, 0, 0, 0)

    def all_triangles(self) -> np.ndarray:
        if not self.triangles:
            return np.zeros((0, 3, 3), dtype=np.float32)
        return np.concatenate(list(self.triangles.values()), axis=0)


# --------------------------------------------------------------------------- #
# Geometry helpers
# --------------------------------------------------------------------------- #


def _face_normals(tris: np.ndarray) -> np.ndarray:
    """Unnormalised normals of (N, 3, 3) triangles."""
    return np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])


def _orient_up(tris: np.ndarray) -> np.ndarray:
    """Return a copy of tris with every upward-facing triangle flipped to +Y."""
    tris = tris.copy()
    ny = _face_normals(tris)[:, 1]
    flip = ny < 0
    tris[flip] = tris[flip][:, [0, 2, 1]]
    return tris


def _drop_degenerate(tris: np.ndarray, eps: float = 1e-9) -> np.ndarray:
    if not len(tris):
        return tris
    n = _face_normals(tris)
    keep = (n * n).sum(axis=1) > eps
    return tris[keep]


def _add(bucket: dict[str, list[np.ndarray]], material: str, tris: np.ndarray) -> None:
    if len(tris):
        bucket.setdefault(material, []).append(tris.astype(np.float32))


class _BucketView:
    """View of a shared bucket that only exposes new entries for some keys.

    Used so build_trees sees just the green triangles of the current chunk
    while still appending its output to the shared district bucket.
    """

    def __init__(self, base: dict[str, list[np.ndarray]], starts: dict[str, int]):
        self.base = base
        self.starts = starts

    def get(self, key, default=None):
        if key in self.starts:
            return self.base.get(key, [])[self.starts[key]:]
        return self.base.get(key, default)

    def setdefault(self, key, default=None):
        return self.base.setdefault(key, default)

    def __getitem__(self, key):
        return self.base[key]

    def __contains__(self, key):
        return key in self.base


# --------------------------------------------------------------------------- #
# Terrain (height grid, 25 m cells)
# --------------------------------------------------------------------------- #


def build_terrain(
    hf: HeightField, chunk_range: tuple[int, int, int, int], bucket: dict[str, list[np.ndarray]]
) -> dict:
    i0, i1, j0, j1 = chunk_range
    xs, zs = hf.grid_points(i0, i1, j0, j1)
    X, Z = np.meshgrid(xs, zs)
    Y = np.asarray(hf(X, Z), dtype=np.float64)
    nz, nx = Y.shape
    ids = np.arange(nz * nx).reshape(nz, nx)
    a, b = ids[:-1, :-1], ids[:-1, 1:]
    c, d = ids[1:, :-1], ids[1:, 1:]
    faces = np.concatenate(
        [np.stack([a, c, b], axis=-1).reshape(-1, 3), np.stack([b, c, d], axis=-1).reshape(-1, 3)],
        axis=0,
    )

    def soup(y_flat: np.ndarray) -> np.ndarray:
        verts = np.column_stack([X.ravel(), y_flat.ravel(), Z.ravel()])
        return _orient_up(verts[faces])

    raw_y = Y.ravel()
    wet_vertex = raw_y <= 0.05
    wet_tri = wet_vertex[faces].all(axis=1)

    # Land (and the shallow edge of water) is clamped at sea level so the
    # terrain meets the flat sea without a hole.
    land_tris = soup(np.maximum(raw_y, 0.0))[~wet_tri]
    sea_flat = np.zeros_like(raw_y)
    sea_tris = _orient_up(
        np.column_stack([X.ravel(), sea_flat, Z.ravel()])[faces]
    )[wet_tri]

    land_tris = _drop_degenerate(land_tris)
    _add(bucket, "terrain", land_tris)
    _add(bucket, "water_sea", sea_tris)
    return {"terrain_tris": int(len(land_tris)), "sea_tris": int(len(sea_tris))}


# --------------------------------------------------------------------------- #
# Surfaces (roads, pavements, squares, grass, water, ...)
# --------------------------------------------------------------------------- #


def build_surfaces(
    chunk, hf: HeightField, bucket: dict[str, list[np.ndarray]], stats: dict
) -> None:
    for layer, material, _hex, lift_kind in SURFACE_SPECS:
        P = chunk.arrays.get(layer + "P")
        I = chunk.arrays.get(layer + "I")
        if P is None or I is None or len(P) < 6 or len(I) < 3:
            continue
        pts = P.reshape(-1, 2).astype(np.float64) / geo.Q
        x = chunk.ox + pts[:, 0]
        z = chunk.oz + pts[:, 1]
        lift = {
            "road": geo.ASPHALT_LIFT,
            "kerb": geo.KERB_LIFT,
            "water": geo.WATER_LIFT,
        }[lift_kind]
        y = np.asarray(hf(x, z), dtype=np.float64) + lift
        verts = np.column_stack([x, y, z])
        faces = I.reshape(-1, 3).astype(np.int64)
        n_pts = len(verts)
        if faces.max() >= n_pts:
            faces = faces[faces.max(axis=1) < n_pts]
        tris = _orient_up(verts[faces])
        tris = _drop_degenerate(tris)
        if not len(tris):
            continue
        _add(bucket, material, tris)
        stats["surfaces"][material] = stats["surfaces"].get(material, 0) + int(len(tris))


# --------------------------------------------------------------------------- #
# Buildings
# --------------------------------------------------------------------------- #


def _roof_triangles(shell_xz: np.ndarray, holes_xz: list[np.ndarray]) -> np.ndarray:
    """Triangulate a building footprint with holes.  Returns (N, 2, 2) xz tris."""
    empty = np.zeros((0, 2, 2))
    try:
        poly = Polygon(shell_xz, holes_xz)
        if not poly.is_valid:
            poly = poly.buffer(0)
        if poly.is_empty:
            return empty
        polys = [poly] if poly.geom_type == "Polygon" else [g for g in getattr(poly, "geoms", []) if g.geom_type == "Polygon"]
    except Exception:  # noqa: BLE001 - malformed OSM footprint
        return empty

    result: list[np.ndarray] = []
    for pg in polys:
        try:
            dt = shapely.constrained_delaunay_triangles(pg)
        except Exception:  # noqa: BLE001
            continue
        for t in dt.geoms:
            if pg.contains(t.representative_point()):
                coords = np.asarray(t.exterior.coords)[:3, :2]
                result.append(coords)
    return np.asarray(result) if result else empty


def _building_triangles(
    b, hf: HeightField
) -> tuple[np.ndarray, np.ndarray, int, np.ndarray]:
    """Return (wall_tris, roof_tris, facade_index, window_tris) for one building."""
    empty = np.zeros((0, 3, 3))
    rings = [r for r in b.rings if len(r) >= 3]
    if not rings:
        return empty, empty, 0, empty

    outer = rings[0]
    world = [np.column_stack([b.ox + r[:, 0], b.oz + r[:, 1]]) for r in rings]
    hgt = b.height if b.height > 1.0 else max(b.levels, 1) * 3.2
    hgt = float(min(max(hgt, 2.5), 140.0))
    ground = float(np.mean(hf(world[0][:, 0], world[0][:, 1]))) + 0.15
    sink = 0.8
    base = ground - sink
    top = ground + hgt

    walls: list[np.ndarray] = []
    windows: list[np.ndarray] = []
    make_windows = hgt >= 6.0
    window_floors: list[tuple[float, float]] = []
    if make_windows:
        for fl in range(1, 9):  # skip the ground floor, cap tall towers at 8 rows
            wb = ground + 3.1 * fl + 0.15
            wt = wb + 1.5
            if wt > top - 0.6:
                break
            window_floors.append((wb, wt))
    for ri, ring in enumerate(world):
        n = len(ring)
        if n < 3:
            continue
        area2 = np.sum(ring[:, 0] * np.roll(ring[:, 1], -1) - np.roll(ring[:, 0], -1) * ring[:, 1])
        if abs(area2) < 1e-6:
            continue
        orient = 1.0 if area2 > 0 else -1.0
        if ri > 0:
            orient = -orient  # holes face into the courtyard
        nxt = np.roll(ring, -1, axis=0)
        d = nxt - ring
        length = np.hypot(d[:, 0], d[:, 1])
        ok = length > 0.05
        p = ring[ok]
        q = nxt[ok]
        d = d[ok]
        length = length[ok]
        outward = np.column_stack([d[:, 1], -d[:, 0]]) * (orient / length)[:, None]
        p0 = np.column_stack([p[:, 0], np.full(len(p), base), p[:, 1]])
        q0 = np.column_stack([q[:, 0], np.full(len(q), base), q[:, 1]])
        q1 = np.column_stack([q[:, 0], np.full(len(q), top), q[:, 1]])
        p1 = np.column_stack([p[:, 0], np.full(len(p), top), p[:, 1]])
        t1 = np.stack([p0, q0, q1], axis=1)
        t2 = np.stack([p0, q1, p1], axis=1)
        quad = np.concatenate([t1, t2], axis=0)
        # Make sure the horizontal part of each normal points outward.
        nrm = _face_normals(quad)
        horiz = nrm[:, 0] * np.tile(outward[:, 0], 2) + nrm[:, 2] * np.tile(outward[:, 1], 2)
        bad = horiz < 0
        quad[bad] = quad[bad][:, [0, 2, 1]]
        walls.append(quad)

        # Geometric windows on outer-ring walls only.
        if ri == 0 and make_windows and window_floors:
            n_out = outward  # (E, 2) unit outward in xz
            tang = d / length[:, None]  # unit tangent along edge
            for ei in range(len(p)):
                L = float(length[ei])
                if L < 3.0:
                    continue
                bays = max(1, int(L // 3.6))
                usable = L - 1.0
                step = usable / bays
                centres = 0.5 + (np.arange(bays, dtype=np.float64) + 0.5) * step
                pos = p[ei][None, :] + (centres / L)[:, None] * d[ei][None, :]
                off = n_out[ei][None, :] * 0.05
                tg = tang[ei][None, :] * 0.65
                lx = pos[:, 0] - tg[:, 0] + off[:, 0]
                lz = pos[:, 1] - tg[:, 1] + off[:, 1]
                rx = pos[:, 0] + tg[:, 0] + off[:, 0]
                rz = pos[:, 1] + tg[:, 1] + off[:, 1]
                for zb, zt in window_floors:
                    nb = len(centres)
                    p0 = np.column_stack([lx, np.full(nb, zb), lz])
                    q0 = np.column_stack([rx, np.full(nb, zb), rz])
                    q1 = np.column_stack([rx, np.full(nb, zt), rz])
                    p1 = np.column_stack([lx, np.full(nb, zt), lz])
                    t1 = np.stack([p0, q0, q1], axis=1)
                    t2 = np.stack([p0, q1, p1], axis=1)
                    wq = np.concatenate([t1, t2], axis=0)
                    wn = _face_normals(wq)
                    wh = wn[:, 0] * n_out[ei][0] + wn[:, 2] * n_out[ei][1]
                    wbad = wh < 0
                    wq[wbad] = wq[wbad][:, [0, 2, 1]]
                    windows.append(wq)

    wall_tris = np.concatenate(walls, axis=0) if walls else np.zeros((0, 3, 3))
    window_tris = np.concatenate(windows, axis=0) if windows else np.zeros((0, 3, 3))

    # Roof
    roof_xz = _roof_triangles(world[0], world[1:])
    if len(roof_xz):
        roof = np.concatenate(
            [roof_xz, np.full((len(roof_xz), 3, 1), top)], axis=2
        )  # (N, 3, 3) with (x, z, y)
        roof = roof[:, :, [0, 2, 1]]  # -> (x, y, z)
        roof = _orient_up(roof)
        roof = _drop_degenerate(roof)
    else:
        roof = np.zeros((0, 3, 3))

    facade_idx = max(0, min(len(TINTS) - 1, tint_index(b.seed, b.style)))
    return wall_tris, roof, facade_idx, window_tris


def build_buildings(
    chunk, hf: HeightField, bucket: dict[str, list[np.ndarray]], stats: dict
) -> None:
    stats.setdefault("window_tris", 0)
    for b in iter_buildings(chunk):
        try:
            walls, roof, facade_idx, windows = _building_triangles(b, hf)
        except Exception:  # noqa: BLE001 - one bad footprint must not kill the build
            stats["buildings_skipped"] += 1
            continue
        if not len(walls):
            stats["buildings_skipped"] += 1
            continue
        _add(bucket, facade_material(facade_idx), walls)
        if len(roof):
            roof_mat = "roof_terracotta" if js_rnd(b.seed, 61) < 0.38 else "roof_concrete"
            _add(bucket, roof_mat, roof)
        if len(windows):
            _add(bucket, "window_glass", windows)
            stats["window_tris"] += int(len(windows))
        stats["buildings"] += 1
        stats["building_tris"] += len(walls) + len(roof)


# --------------------------------------------------------------------------- #
# Trees
# --------------------------------------------------------------------------- #

TREE_DENSITY = {"grass": 160.0, "forest": 70.0}
TREE_MAX_PER_CHUNK = 90


def _box_tris(
    cx: float, cz: float, y0: float, y1: float, h: float, faces: str = "all"
) -> np.ndarray:
    """Axis-aligned box in tarifas coords (x east, y up, z south), outward winding."""
    x0, x1 = cx - h, cx + h
    z0, z1 = cz - h, cz + h
    quads: list[tuple[np.ndarray, tuple[float, float, float]]] = []
    if faces == "all":
        quads.append((np.array([[x0, y1, z0], [x1, y1, z0], [x1, y1, z1], [x0, y1, z1]]), (0, 1, 0)))
        quads.append((np.array([[x0, y0, z0], [x1, y0, z0], [x1, y0, z1], [x0, y0, z1]]), (0, -1, 0)))
    quads.append((np.array([[x1, y0, z0], [x1, y0, z1], [x1, y1, z1], [x1, y1, z0]]), (1, 0, 0)))
    quads.append((np.array([[x0, y0, z0], [x0, y0, z1], [x0, y1, z1], [x0, y1, z0]]), (-1, 0, 0)))
    quads.append((np.array([[x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]]), (0, 0, 1)))
    quads.append((np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0]]), (0, 0, -1)))
    out: list[np.ndarray] = []
    for c, nrm in quads:
        n = np.cross(c[1] - c[0], c[2] - c[0])
        if float(np.dot(n, nrm)) < 0.0:
            c = c[[0, 2, 1, 3]]
        out.append(np.stack([c[[0, 1, 2]], c[[0, 2, 3]]], axis=0))
    return np.concatenate(out, axis=0)


def build_trees(
    chunk, hf: HeightField, bucket: dict[str, list[np.ndarray]], stats: dict
) -> None:
    stats.setdefault("trees", 0)
    stats.setdefault("tree_tris", 0)
    rng = np.random.default_rng(chunk.i * 7919 + chunk.j * 104729 + 1)

    bboxes: list[tuple[float, float, float, float]] = []
    for b in iter_buildings(chunk):
        rings = [r for r in b.rings if len(r) >= 3]
        if not rings:
            continue
        r = rings[0]
        bx = b.ox + r[:, 0]
        bz = b.oz + r[:, 1]
        bboxes.append((float(bx.min()) - 0.5, float(bx.max()) + 0.5, float(bz.min()) - 0.5, float(bz.max()) + 0.5))
    bbox_arr = np.asarray(bboxes, dtype=np.float64) if bboxes else np.zeros((0, 4))

    count = 0
    for material in ("grass", "forest"):
        density = TREE_DENSITY[material]
        for arr in bucket.get(material, []):
            if count >= TREE_MAX_PER_CHUNK:
                break
            tris = np.asarray(arr, dtype=np.float64)
            if len(tris) == 0:
                continue
            ax, az = tris[:, 0, 0], tris[:, 0, 2]
            bx, bz = tris[:, 1, 0], tris[:, 1, 2]
            cx_, cz_ = tris[:, 2, 0], tris[:, 2, 2]
            area = 0.5 * np.abs((bx - ax) * (cz_ - az) - (cx_ - ax) * (bz - az))
            hits = np.nonzero(rng.random(len(tris)) < (area / density))[0]
            for idx in hits:
                if count >= TREE_MAX_PER_CHUNK:
                    break
                # barycentric sample inside the triangle
                r1 = math.sqrt(float(rng.random()))
                r2 = float(rng.random())
                wa = 1.0 - r1
                wb = r1 * (1.0 - r2)
                wc = r1 * r2
                t = tris[idx]
                x = float(t[0, 0] * wa + t[1, 0] * wb + t[2, 0] * wc)
                z = float(t[0, 2] * wa + t[1, 2] * wb + t[2, 2] * wc)
                y = float(hf(x, z))
                if y <= 0.2:
                    continue
                if len(bbox_arr):
                    inside = (
                        (x >= bbox_arr[:, 0])
                        & (x <= bbox_arr[:, 1])
                        & (z >= bbox_arr[:, 2])
                        & (z <= bbox_arr[:, 3])
                    )
                    if inside.any():
                        continue
                scale = float(0.85 + rng.random() * 0.40)
                trunk = _box_tris(x, z, y, y + 2.4 * scale, 0.16 * scale, faces="sides")
                lower = _box_tris(x, z, y + 1.8 * scale, y + 4.2 * scale, 1.7 * scale)
                upper = _box_tris(x, z, y + 3.6 * scale, y + 5.8 * scale, 1.1 * scale)
                _add(bucket, "tree_trunk", trunk)
                _add(bucket, "tree_leaves", np.concatenate([lower, upper], axis=0))
                stats["trees"] += 1
                stats["tree_tris"] += int(len(trunk) + len(lower) + len(upper))
                count += 1


# --------------------------------------------------------------------------- #
# Entry point
# --------------------------------------------------------------------------- #


def build_city(district: District, source: TarifasSource, log=print) -> CityModel:
    hf = source.heights()
    i0, i1, j0, j1 = district.chunk_range()
    keys = source.chunk_keys()
    chunks = []
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            if (i, j) not in keys:
                continue
            ch = source.chunk(i, j)
            if ch is not None:
                chunks.append(ch)
    log(f"district {district.slug}: chunks i={i0}..{i1} j={j0}..{j1}, loaded {len(chunks)}")

    bucket: dict[str, list[np.ndarray]] = {}
    stats: dict = {
        "chunks": len(chunks),
        "buildings": 0,
        "buildings_skipped": 0,
        "building_tris": 0,
        "window_tris": 0,
        "trees": 0,
        "tree_tris": 0,
        "surfaces": {},
        "surface_tris": 0,
    }
    stats.update(build_terrain(hf, (i0, i1, j0, j1), bucket))
    for n, ch in enumerate(chunks, 1):
        green_starts = {m: len(bucket.get(m, [])) for m in ("grass", "forest")}
        build_surfaces(ch, hf, bucket, stats)
        build_buildings(ch, hf, bucket, stats)
        build_trees(ch, hf, _BucketView(bucket, green_starts), stats)
        if n % 10 == 0 or n == len(chunks):
            log(f"  processed {n}/{len(chunks)} chunks (buildings: {stats['buildings']})")
    stats["surface_tris"] = sum(stats["surfaces"].values())

    triangles = {k: np.concatenate(v, axis=0) for k, v in bucket.items() if v}
    allt = np.concatenate(list(triangles.values()), axis=0)
    flat = allt.reshape(-1, 3)
    bounds = (
        float(flat[:, 0].min()),
        float(flat[:, 1].min()),
        float(flat[:, 2].min()),
        float(flat[:, 0].max()),
        float(flat[:, 1].max()),
        float(flat[:, 2].max()),
    )
    stats["triangles"] = int(sum(len(t) for t in triangles.values()))
    return CityModel(
        place=district,
        materials=palette(),
        triangles=triangles,
        stats=stats,
        bounds=bounds,
    )
