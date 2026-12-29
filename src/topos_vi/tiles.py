"""Split a district into 250 m tile models for the GTA V / VI add-on map."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import geo
from .build import build_buildings, build_surfaces, build_terrain, build_trees
from .places import District
from .tarifas import TarifasSource

# Collision is kept simple: the terrain grid (including the flat sea surface at
# z = 0, so nobody falls out of the map) plus building walls and roofs.  The
# road/pavement detail layers are visual only; they sit 6-18 cm above terrain.
COLLISION_TERRAIN_MATS = {"terrain", "water_sea"}
COLLISION_PREFIXES = ("facade_", "roof_")
# PyMateria's bound-geometry encoder gets very slow for big meshes (~18k tris =
# 2 minutes, ~4.5k tris = 2 s), and vicerpf accepts up to 4,096 collision
# files, so collision is split into pieces of at most this many triangles.
MAX_COL_TRIS = 1500


@dataclass
class Tile:
    name: str  # GTA model/archetype name, e.g. hv_24_5
    i: int
    j: int
    center: tuple[float, float]  # Tarifas world (x east, z south) of the tile centre
    entity: tuple[float, float, float]  # Blender coords of the entity in the district frame
    # material name -> (N, 3, 3) triangles, local to the tile centre, Blender coords (X east, Y north, Z up)
    materials: dict[str, np.ndarray]
    # collision pieces: [(ybn name, (K, 3, 3) triangles in the district frame, Blender coords)]
    cols: list[tuple[str, np.ndarray]]


def _is_collision_material(name: str) -> bool:
    return name in COLLISION_TERRAIN_MATS or name.startswith(COLLISION_PREFIXES)


def build_tiles(
    district: District, source: TarifasSource, log=print
) -> tuple[list[Tile], tuple[float, float]]:
    """Build one tile per existing 250 m chunk of the district.

    Returns (tiles, origin) where origin is the district centre in Tarifas
    world coordinates (x east, z south).
    """
    hf = source.heights()
    i0, i1, j0, j1 = district.chunk_range()
    keys = source.chunk_keys()
    x_min = geo.X0 + i0 * geo.CHUNK
    x_max = geo.X0 + (i1 + 1) * geo.CHUNK
    z_min = geo.Z0 + j0 * geo.CHUNK
    z_max = geo.Z0 + (j1 + 1) * geo.CHUNK
    ox = (x_min + x_max) / 2.0
    oz = (z_min + z_max) / 2.0

    tiles: list[Tile] = []
    for i in range(i0, i1 + 1):
        for j in range(j0, j1 + 1):
            if (i, j) not in keys:
                continue
            ch = source.chunk(i, j)
            if ch is None:
                continue
            bucket: dict[str, list[np.ndarray]] = {}
            stats = {
                "surfaces": {},
                "buildings": 0,
                "buildings_skipped": 0,
                "building_tris": 0,
                "window_tris": 0,
                "trees": 0,
                "tree_tris": 0,
            }
            build_terrain(hf, (i, i, j, j), bucket)
            build_surfaces(ch, hf, bucket, stats)
            build_buildings(ch, hf, bucket, stats)
            build_trees(ch, hf, bucket, stats)

            cx = ch.ox + geo.CHUNK / 2.0
            cz = ch.oz + geo.CHUNK / 2.0
            local: dict[str, np.ndarray] = {}
            col_parts: list[np.ndarray] = []
            for mat, parts in bucket.items():
                if not parts:
                    continue
                tris = np.concatenate(parts, axis=0).astype(np.float64)  # x east, y up, z south
                if not len(tris):
                    continue
                local[mat] = np.stack(
                    [tris[..., 0] - cx, -(tris[..., 2] - cz), tris[..., 1]], axis=-1
                ).astype(np.float32)
                if _is_collision_material(mat):
                    col_parts.append(
                        np.stack(
                            [tris[..., 0] - ox, -(tris[..., 2] - oz), tris[..., 1]], axis=-1
                        ).astype(np.float32)
                    )
            collision = (
                np.concatenate(col_parts, axis=0) if col_parts else np.zeros((0, 3, 3), dtype=np.float32)
            )
            base = f"hv_col_{i}_{j}"
            n_pieces = max(1, int(np.ceil(len(collision) / MAX_COL_TRIS)))
            cols: list[tuple[str, np.ndarray]] = []
            if len(collision):
                for k in range(n_pieces):
                    piece = collision[k * MAX_COL_TRIS : (k + 1) * MAX_COL_TRIS]
                    cname = base if n_pieces == 1 else f"{base}_{k}"
                    cols.append((cname, piece.astype(np.float32)))

            name = f"hv_{i}_{j}"
            tiles.append(
                Tile(
                    name=name,
                    i=i,
                    j=j,
                    center=(cx, cz),
                    entity=(cx - ox, -(cz - oz), 0.0),
                    materials=local,
                    cols=cols,
                )
            )
            log(
                f"  tile {name}: {sum(len(t) for t in local.values()):,} tris, "
                f"{len(collision):,} collision tris in {len(cols)} pieces"
            )
    return tiles, (ox, oz)
