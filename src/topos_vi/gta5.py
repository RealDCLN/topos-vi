"""Prepare the intermediate bundle for the Blender/Sollumz GTA V add-on-map export.

Writes, under <out_dir>:
  manifest.json          what tiles, materials and textures exist
  textures/<tex>.dds     one small tiling diffuse DDS per material
  tiles/<tile>.npz       triangles + collision of one 250 m tile
"""

from __future__ import annotations

import json
import zlib
from pathlib import Path

import numpy as np

from .build import palette
from .places import District
from .tarifas import TarifasSource
from .textures import generate_texture, texture_specs, write_dds
from .tiles import build_tiles


def _seed(name: str) -> int:
    return zlib.crc32(name.encode("utf-8")) & 0xFFFFFFFF


def write_gta5_source(
    district: District,
    source: TarifasSource,
    out_dir: str | Path,
    ytyp_name: str = "hv_harbour",
    ymap_name: str = "hv_harbour",
    lod_dist: float = 650.0,
    log=print,
) -> dict:
    out = Path(out_dir)
    (out / "tiles").mkdir(parents=True, exist_ok=True)
    (out / "textures").mkdir(parents=True, exist_ok=True)

    mats = palette()
    specs = texture_specs(mats)
    material_entries = []
    for spec in specs:
        rgba = generate_texture(mats[spec.material].color, spec.pattern, _seed(spec.texture))
        write_dds(out / "textures" / f"{spec.texture}.dds", rgba)
        material_entries.append(
            {
                "material": spec.material,
                "texture": spec.texture,
                "dds": f"textures/{spec.texture}.dds",
                "uv_scale": spec.uv_scale,
            }
        )
    mat_index = {m["material"]: i for i, m in enumerate(material_entries)}
    log(f"textures: {len(material_entries)} written to {out / 'textures'}")

    tiles, origin = build_tiles(district, source, log=log)
    tile_entries = []
    for t in tiles:
        mats_used = [m for m in mat_index if m in t.materials]
        tri_parts = [t.materials[m] for m in mats_used]
        id_parts = [np.full(len(t.materials[m]), mat_index[m], dtype=np.int32) for m in mats_used]
        tris = np.concatenate(tri_parts, axis=0).astype(np.float32) if tri_parts else np.zeros((0, 3, 3), np.float32)
        tri_mat = np.concatenate(id_parts, axis=0) if id_parts else np.zeros((0,), np.int32)
        col_arrays = {}
        cols_manifest = []
        for k, (cname, ctris) in enumerate(t.cols):
            key = f"col_{k}"
            col_arrays[key] = ctris.astype(np.float32)
            cols_manifest.append({"name": cname, "key": key, "tris": int(len(ctris))})
        npz = out / "tiles" / f"{t.name}.npz"
        np.savez_compressed(npz, tris=tris, tri_mat=tri_mat, **col_arrays)
        tile_entries.append(
            {
                "name": t.name,
                "npz": f"tiles/{t.name}.npz",
                "entity": [round(float(v), 4) for v in t.entity],
                "tris": int(len(tris)),
                "cols": cols_manifest,
                "col_tris": int(sum(c["tris"] for c in cols_manifest)),
            }
        )

    manifest = {
        "place": district.slug,
        "place_name": district.name,
        "origin_tarifas": [origin[0], origin[1]],
        "ytyp_name": ytyp_name,
        "ymap_name": ymap_name,
        "ytd_name": ytyp_name,
        "lod_dist": lod_dist,
        "materials": material_entries,
        "tiles": tile_entries,
        "totals": {
            "tiles": len(tile_entries),
            "triangles": int(sum(t["tris"] for t in tile_entries)),
            "collision_triangles": int(sum(t["col_tris"] for t in tile_entries)),
        },
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest
