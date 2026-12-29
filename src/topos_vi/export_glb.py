"""Export a CityModel as a binary glTF (.glb) preview / intermediate."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import trimesh
from trimesh.visual.material import PBRMaterial

from .build import CityModel


def _srgb_channel_to_linear(channel: int) -> float:
    v = channel / 255.0
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def srgb_hex_to_linear(hex_color: int) -> list[float]:
    return [
        _srgb_channel_to_linear((hex_color >> 16) & 255),
        _srgb_channel_to_linear((hex_color >> 8) & 255),
        _srgb_channel_to_linear(hex_color & 255),
        1.0,
    ]


def export_glb(model: CityModel, path: str | Path) -> Path:
    """Write one scene with one mesh per material.

    Vertices are unshared (three per triangle), so the exporter writes flat
    normals and the boxes stay crisp when the file is opened in Blender.
    """
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    scene = trimesh.Scene()
    for mat_name in sorted(model.triangles):
        tris = model.triangles[mat_name]
        if not len(tris):
            continue
        mat_def = model.materials[mat_name]
        verts = np.ascontiguousarray(tris.reshape(-1, 3), dtype=np.float32)
        faces = np.arange(len(verts), dtype=np.int64).reshape(-1, 3)
        material = PBRMaterial(
            name=mat_name,
            baseColorFactor=srgb_hex_to_linear(mat_def.color),
            metallicFactor=mat_def.metallic,
            roughnessFactor=mat_def.roughness,
            doubleSided=False,
        )
        mesh = trimesh.Trimesh(
            vertices=verts,
            faces=faces,
            process=False,
            visual=trimesh.visual.TextureVisuals(material=material),
        )
        scene.add_geometry(mesh, geom_name=mat_name, node_name=mat_name)
    scene.export(str(path), file_type="glb")
    return path
