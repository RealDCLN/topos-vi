"""Read the pre-built Heraklion map data from RealDCLN/tarifas-heraklion.

The Tarifas browser game ships its city as 2,090 chunk files of 250 m under
public/heraklion/map/.  Each chunk is:

    [uint32 json_len][json header (padded to 4)][typed arrays...]

The header maps every array name to [dtype, offset, count] where offset is
relative to the start of the array block.  Coordinate arrays ("<layer>P") hold
x, z pairs in 1/50 m relative to the chunk's north-west corner; index arrays
("<layer>I") hold triangle indices.  Buildings ("bld") are a flat Int16 list.

Only the parts needed for the map exporter live here; nothing else of Tarifas
is required.
"""

from __future__ import annotations

import json
import struct
import time
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import numpy as np

from . import geo

MAP_URL = (
    "https://raw.githubusercontent.com/RealDCLN/tarifas-heraklion/main/"
    "public/heraklion/map/"
)
DTYPES = {"i2": np.int16, "u2": np.uint16, "u4": np.uint32}


def _download(url: str, dst: Path, retries: int = 3) -> bool:
    """Fetch url to dst unless it is already cached.  Returns False on 404."""
    if dst.exists():
        return dst.stat().st_size > 0
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.name + ".part")
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "topos-vi/0.1"})
            with urllib.request.urlopen(req, timeout=90) as resp:
                data = resp.read()
            tmp.write_bytes(data)
            tmp.replace(dst)
            return True
        except Exception as exc:  # noqa: BLE001 - urllib raises many types
            if getattr(exc, "code", None) == 404:
                return False
            if attempt == retries - 1:
                raise RuntimeError(f"download failed: {url}: {exc}") from exc
            time.sleep(1.5 * (attempt + 1))
    return False


@dataclass
class Chunk:
    i: int
    j: int
    ox: float
    oz: float
    meta: dict
    arrays: dict[str, np.ndarray]

    @property
    def key(self) -> str:
        return f"{self.i}_{self.j}"


def decode_chunk(i: int, j: int, raw: bytes) -> Chunk:
    """Decode one Tarifas chunk file into its header and named numpy arrays."""
    n = struct.unpack_from("<I", raw, 0)[0]
    meta = json.loads(raw[4 : 4 + n].decode("utf-8"))
    base = 4 + n
    arrays: dict[str, np.ndarray] = {}
    for name, (dtype, off, length) in meta["s"].items():
        arrays[name] = np.frombuffer(
            raw, dtype=np.dtype(DTYPES[dtype]).newbyteorder("<"), count=length, offset=base + off
        )
    ox, oz = geo.chunk_origin(i, j)
    return Chunk(i=i, j=j, ox=ox, oz=oz, meta=meta, arrays=arrays)


@dataclass
class Building:
    style: int
    levels: int
    height: float  # metres
    seed: int
    area: int  # m^2 (tarifas: min(round(area), 32000))
    rings: list[np.ndarray]  # each (n, 3) int: x_rel, z_rel (1/50 m), flag
    ox: float
    oz: float


def iter_buildings(chunk: Chunk) -> Iterator[Building]:
    """Yield the buildings stored in a chunk.

    Layout of the flat "bld" array per building:
      style, levels, round(height*10), seed, min(round(area),32000), n_rings
      then per ring: n_vertices, then n_vertices * (x_rel, z_rel, flag)
    x_rel / z_rel are in 1/50 m relative to the chunk origin; flag encodes the
    street front (bits 0-1 sort, bits 2-3 how busy, bits >= 4 yard infill).
    """
    b = chunk.arrays.get("bld")
    if b is None:
        return
    p = 0
    total = len(b)
    while p < total:
        style, levels, hdm, seed, area, nr = (int(v) for v in b[p : p + 6])
        p += 6
        rings: list[np.ndarray] = []
        for _ in range(nr):
            n = int(b[p])
            p += 1
            ring = b[p : p + 3 * n].reshape(n, 3).astype(np.float64)
            # keep as float metres relative to the chunk, flag as int in col 2
            ring[:, :2] /= geo.Q
            rings.append(ring)
            p += 3 * n
        yield Building(
            style=style,
            levels=levels,
            height=hdm / 10.0,
            seed=seed,
            area=area,
            rings=rings,
            ox=chunk.ox,
            oz=chunk.oz,
        )


class HeightField:
    """Ground height grid: 481 x 481 samples every 25 m, in metres.

    Same interpolation as Tarifas' makeHeight(): each 25 m cell is split along
    its x+z diagonal.  The grid stores tenths of a metre as Int16 LE.
    """

    def __init__(self, tenths: np.ndarray):
        self.grid = (tenths.astype(np.float32) / 10.0).reshape(geo.GRID_NZ, geo.GRID_NX)

    def __call__(self, x, z):
        fx = np.clip((np.asarray(x, dtype=np.float64) - geo.X0) / geo.CELL, 0.0, geo.GRID_NX - 1.0001)
        fz = np.clip((np.asarray(z, dtype=np.float64) - geo.Z0) / geo.CELL, 0.0, geo.GRID_NZ - 1.0001)
        i = np.floor(fx).astype(np.int64)
        j = np.floor(fz).astype(np.int64)
        u = fx - i
        v = fz - j
        a = self.grid[j, i]
        b = self.grid[j, i + 1]
        c = self.grid[j + 1, i]
        d = self.grid[j + 1, i + 1]
        first = a + u * (b - a) + v * (c - a)
        second = d + (1 - u) * (c - d) + (1 - v) * (b - d)
        return np.where(u + v <= 1.0, first, second)

    def grid_points(self, i0: int, i1: int, j0: int, j1: int) -> tuple[np.ndarray, np.ndarray]:
        """Grid sample x and z coordinates covering chunks i0..i1, j0..j1."""
        xs = geo.X0 + geo.CHUNK * i0 + geo.CELL * np.arange((i1 - i0 + 1) * int(geo.CHUNK / geo.CELL) + 1)
        zs = geo.Z0 + geo.CHUNK * j0 + geo.CELL * np.arange((j1 - j0 + 1) * int(geo.CHUNK / geo.CELL) + 1)
        return xs, zs


class TarifasSource:
    """Lazy, cached access to the Tarifas Heraklion map files."""

    def __init__(self, cache_dir: str | Path):
        self.cache = Path(cache_dir)
        self._index: set[tuple[int, int]] | None = None
        self._heights: HeightField | None = None

    def chunk_keys(self) -> set[tuple[int, int]]:
        if self._index is None:
            dst = self.cache / "index.json"
            if not _download(MAP_URL + "index.json", dst):
                raise RuntimeError("could not download Tarifas index.json")
            self._index = {(int(a), int(b)) for a, b in json.loads(dst.read_text())}
        return self._index

    def chunk(self, i: int, j: int) -> Chunk | None:
        if (i, j) not in self.chunk_keys():
            return None
        dst = self.cache / "c" / f"{i}_{j}.bin"
        if not _download(MAP_URL + f"c/{i}_{j}.bin", dst):
            return None
        return decode_chunk(i, j, dst.read_bytes())

    def heights(self) -> HeightField:
        if self._heights is None:
            dst = self.cache / "height.bin"
            if not _download(MAP_URL + "height.bin", dst):
                raise RuntimeError("could not download Tarifas height.bin")
            arr = np.frombuffer(dst.read_bytes(), dtype="<i2")
            if arr.size != geo.GRID_NX * geo.GRID_NZ:
                raise RuntimeError(f"height.bin has {arr.size} samples, expected {geo.GRID_NX * geo.GRID_NZ}")
            self._heights = HeightField(arr)
        return self._heights
