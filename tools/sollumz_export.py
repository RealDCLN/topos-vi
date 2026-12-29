"""Headless Blender + Sollumz exporter: Topos manifest -> GTA V Legacy add-on map assets.

Run inside Blender (4.2+, Sollumz 2.9.x with szio + pymateria installed):

    blender -b --factory-startup --online-mode \
        --python tools/sollumz_export.py -- <manifest.json> <out_dir> [addon_module] [limit]

Writes binary GEN8 (GTA V Legacy) files directly into <out_dir>:
    <tile>.ydr        drawable, one per 250 m tile, textures embedded
    <col>.ybn         collision geometry bound, one per tile (world frame of the map)
    <ymap>.ymap       one map with one HD entity per tile
    <ytyp>.ytyp       one archetype per tile
"""

from __future__ import annotations

import importlib
import json
import sys
import time
import traceback
from pathlib import Path

import bpy
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1 :] if "--" in sys.argv else []
if len(argv) < 2:
    print("TOPOS usage: blender -b --python sollumz_export.py -- <manifest.json> <out_dir> [addon] [limit]")
    sys.exit(2)

MANIFEST = Path(argv[0]).resolve()
OUT = Path(argv[1]).resolve()
ADDON = argv[2] if len(argv) > 2 else "bl_ext.user_default.sollumz"
LIMIT = int(argv[3]) if len(argv) > 3 else 0

BASE = str(MANIFEST.parent)
OUT.mkdir(parents=True, exist_ok=True)


def mod(name: str):
    return importlib.import_module(ADDON + "." + name)


def main() -> None:
    t_start = time.time()
    manifest = json.loads(MANIFEST.read_text(encoding="utf-8"))

    bpy.ops.wm.read_homefile(use_empty=True)
    if ADDON not in bpy.context.preferences.addons:
        print("TOPOS enabling addon", ADDON)
        bpy.ops.preferences.addon_enable(module=ADDON)

    shader_mod = mod("ydr.shader_materials")
    drawablehelper = mod("tools.drawablehelper")
    boundhelper = mod("tools.boundhelper")
    meshhelper = mod("tools.meshhelper")
    colmat = mod("ybn.collision_materials")
    sollprops = mod("sollumz_properties")
    ymap_maps_mod = mod("ymap_next.properties.map")
    SollumType = sollprops.SollumType

    scene = bpy.context.scene
    view_layer = bpy.context.view_layer

    # ------------------------------------------------------------------ materials
    # Textures are NOT embedded in the .ydr models: each model only names its
    # diffuse texture (e.g. "hv_asphalt"), and one shared .ytd holds them all.
    # (Embedded textures make vicerpf create one new picture per model and
    # texture, which is 666 store pictures for 29 tiles; a shared .ytd keeps
    # it at ~51.)
    materials: dict[int, object] = {}
    tex_images: dict[str, object] = {}
    for idx, entry in enumerate(manifest["materials"]):
        tex_name = entry["texture"]
        dds = (MANIFEST.parent / entry["dds"]).resolve()
        mat = shader_mod.create_shader("default.sps")
        mat.name = tex_name
        node = mat.node_tree.nodes.get("DiffuseSampler")
        img = bpy.data.images.load(str(dds))
        img.name = tex_name + ".dds"
        img.pack()
        node.image = img
        node.texture_properties.embedded = False
        materials[idx] = mat
        tex_images[tex_name] = img
    print(f"TOPOS materials: {len(materials)} (not embedded, shared .ytd)")

    # ------------------------------------------------------------------ shared .ytd
    ytd_name = manifest.get("ytd_name", manifest["ytyp_name"]).lower()
    bpy.ops.sollumz.txd_create()
    txd = scene.sz_txds.texture_dictionaries[0]
    txd.name = ytd_name
    for entry in manifest["materials"]:
        txd.new_texture(tex_images[entry["texture"]])
    print(f"TOPOS texture dictionary {ytd_name}: {len(txd.textures)} textures")

    def deselect_all():
        for o in list(bpy.context.selected_objects):
            o.select_set(False)

    # ------------------------------------------------------------------ tiles
    tiles = manifest["tiles"]
    if LIMIT:
        tiles = tiles[:LIMIT]
    drawables = []
    composites = []
    tex_scale = {i: float(m["uv_scale"]) for i, m in enumerate(manifest["materials"])}

    for ti, tile in enumerate(tiles, 1):
        t0 = time.time()
        data = np.load(MANIFEST.parent / tile["npz"])
        tris = data["tris"]
        tri_mat = data["tri_mat"]
        cols = tile.get("cols", [])
        name = tile["name"].lower()
        n_tris = int(len(tris))
        if n_tris == 0:
            print(f"TOPOS tile {name}: empty, skipped")
            continue

        # --- drawable mesh
        mesh = bpy.data.meshes.new(name)
        verts = tris.reshape(-1, 3).astype(np.float32)
        faces = np.arange(n_tris * 3, dtype=np.int32).reshape(-1, 3).tolist()
        mesh.from_pydata(verts.tolist(), [], faces)
        mesh.update()

        used = sorted(set(int(v) for v in tri_mat.tolist()))
        slot_of = {mid: slot for slot, mid in enumerate(used)}
        for mid in used:
            mesh.materials.append(materials[mid])
        for pi, poly in enumerate(mesh.polygons):
            poly.material_index = slot_of[int(tri_mat[pi])]

        uv = mesh.uv_layers.new(name="UVMap 0")
        uvs = np.empty((n_tris * 3, 2), dtype=np.float32)
        tri_f = tris.astype(np.float64)
        nrm = np.cross(tri_f[:, 1] - tri_f[:, 0], tri_f[:, 2] - tri_f[:, 0])
        nlen = np.linalg.norm(nrm, axis=1)
        nlen[nlen == 0] = 1.0
        nrm /= nlen[:, None]
        scales = np.array([tex_scale[int(m)] for m in tri_mat.tolist()], dtype=np.float64)
        flat = tri_f.reshape(-1, 3)
        nrm_r = np.repeat(nrm, 3, axis=0)
        sc_r = np.repeat(scales, 3)
        is_flat = np.abs(nrm_r[:, 2]) > 0.5
        horizontal = np.column_stack([flat[:, 0], flat[:, 1]]) * sc_r[:, None]
        # vertical faces: u runs along the wall (x for walls facing N/S, y for walls facing E/W)
        ax = np.abs(nrm_r[:, 0])
        ay = np.abs(nrm_r[:, 1])
        denom = np.maximum(ax + ay, 1e-6)
        u_wall = (flat[:, 0] * ay + flat[:, 1] * ax) / denom * sc_r
        v_wall = flat[:, 2] * sc_r
        uvs[:, 0] = np.where(is_flat, horizontal[:, 0], u_wall)
        uvs[:, 1] = np.where(is_flat, horizontal[:, 1], v_wall)
        uv.data.foreach_set("uv", uvs.ravel())
        mesh.update()

        meshhelper.mesh_rename_uv_maps_by_order(mesh)
        meshhelper.mesh_add_missing_uv_maps(mesh)
        meshhelper.mesh_add_missing_color_attrs(mesh)
        meshhelper.mesh_rename_color_attrs_by_order(mesh)

        obj = bpy.data.objects.new(name, mesh)
        scene.collection.objects.link(obj)
        deselect_all()
        obj.select_set(True)
        view_layer.objects.active = obj
        drawable = drawablehelper.convert_obj_to_drawable(obj)
        drawable.name = name
        obj.name = name + ".model"
        drawables.append(drawable)

        # --- collision: world-space geometry bounds under composites -> .ybn files
        n_col_tris = 0
        for cinfo in cols:
            col_name = cinfo["name"].lower()
            col = data[cinfo["key"]]
            if not len(col):
                continue
            cmesh = bpy.data.meshes.new(col_name)
            cverts = col.reshape(-1, 3).astype(np.float32)
            cfaces = np.arange(len(col) * 3, dtype=np.int32).reshape(-1, 3).tolist()
            cmesh.from_pydata(cverts.tolist(), [], cfaces)
            cmesh.update()
            cmesh.materials.append(colmat.create_collision_material_from_index(0))
            cobj = bpy.data.objects.new(col_name, cmesh)
            scene.collection.objects.link(cobj)
            deselect_all()
            cobj.select_set(True)
            view_layer.objects.active = cobj
            comp = boundhelper.convert_obj_to_composite(cobj, SollumType.BOUND_GEOMETRY, None)
            comp.name = col_name
            composites.append(comp)
            n_col_tris += len(col)
        deselect_all()

        print(
            f"TOPOS tile {ti}/{len(tiles)} {name}: {n_tris} tris, {len(used)} materials, "
            f"{n_col_tris} col tris in {len(cols)} pieces ({time.time() - t0:.1f}s)"
        )

    # ------------------------------------------------------------------ YTYP + archetypes
    ytyp_name = manifest["ytyp_name"].lower()
    deselect_all()
    bpy.ops.sollumz.createytyp()
    ytyp = scene.ytyps[0]
    ytyp.name = ytyp_name
    for d in drawables:
        deselect_all()
        d.select_set(True)
        view_layer.objects.active = d
        res = bpy.ops.sollumz.createarchetypefromselected()
        if res != {"FINISHED"}:
            raise RuntimeError(f"createarchetypefromselected failed for {d.name}: {res}")
    print(f"TOPOS ytyp {ytyp_name}: {len(ytyp.archetypes)} archetypes")

    # ------------------------------------------------------------------ YMAP
    ymap_name = manifest["ymap_name"].lower()
    maps = ymap_maps_mod.get_maps(bpy.context, create_if_missing=True)
    group = maps.new_group()
    group.name = ymap_name
    md = group.new_map()
    md.name = ymap_name
    for tile, d in zip([t for t in tiles if t["tris"] > 0], drawables):
        e = group.new_entity()
        e.archetype_name = d.name.lower()
        e.lod_level = "HD"
        e.lod_dist = float(manifest.get("lod_dist", 650.0))
        e.position = tuple(float(v) for v in tile["entity"])
        e.map_data_uuid = md.uuid
    print(f"TOPOS ymap {ymap_name}: {len(group.entities)} entities (t={time.time() - t_start:.1f}s)")

    # ------------------------------------------------------------------ export
    deselect_all()
    for o in drawables + composites:
        o.select_set(True)
    view_layer.objects.active = drawables[0] if drawables else None

    import os

    t_export = time.time()
    export_kwargs = dict(
        directory=str(OUT),
        direct_export=True,
        use_custom_settings=True,
        target_formats={"NATIVE"},
        target_versions={"GEN8"},
        limit_to_selected=True,
        exclude_skeleton=False,
        ymap_exclude_entities=False,
        ymap_box_occluders=False,
        ymap_model_occluders=False,
        ymap_car_generators=False,
        apply_transforms=False,
        mesh_domain="FACE_CORNER",
        export_ytyps=True,
        export_ytyps_include="ALL",
        export_ymaps=True,
        export_ymaps_include="ALL",
        export_ytds=True,
        export_ytds_include="ALL",
    )
    if os.environ.get("TOPOS_PROFILE"):
        import cProfile
        import io
        import pstats

        pr = cProfile.Profile()
        pr.enable()
        res = bpy.ops.sollumz.export_assets(**export_kwargs)
        pr.disable()
        s = io.StringIO()
        pstats.Stats(pr, stream=s).sort_stats("cumulative").print_stats(28)
        print(s.getvalue())
    else:
        res = bpy.ops.sollumz.export_assets(**export_kwargs)
    print(f"TOPOS export_assets -> {res} in {time.time() - t_export:.1f}s")
    if res != {"FINISHED"}:
        raise RuntimeError(f"export_assets returned {res}")

    produced = sorted(p.name for p in OUT.iterdir() if p.is_file())
    print(f"TOPOS files ({len(produced)}): {', '.join(produced[:8])}{' ...' if len(produced) > 8 else ''}")
    print(f"TOPOS_EXPORT_OK {len(produced)} files in {time.time() - t_start:.1f}s")


try:
    main()
except SystemExit:
    raise
except Exception as exc:  # noqa: BLE001
    traceback.print_exc()
    print("TOPOS_EXPORT_FAILED:", exc)
    sys.exit(1)
