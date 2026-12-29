"""Command line entry point: python -m topos_vi ..."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from . import __version__
from .places import DISTRICTS, get_district

REPO_ROOT = Path(__file__).resolve().parents[2]


def _cmd_places(_args) -> int:
    for slug, d in DISTRICTS.items():
        i0, i1, j0, j1 = d.chunk_range()
        w, h = d.size_m
        print(f"{slug:22s} {d.name}  ({w:.0f} x {h:.0f} m, chunks i{i0}-{i1} j{j0}-{j1})")
    return 0


def _cmd_build(args) -> int:
    from .export_glb import export_glb
    from .preview import render_oblique, render_top
    from .tarifas import TarifasSource

    district = get_district(args.place)
    out_dir = Path(args.out) if args.out else Path("out") / district.slug
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.time()
    source = TarifasSource(Path(args.cache))
    model = build_city_safe(district, source)
    (out_dir / "stats.json").write_text(json.dumps(model.stats, indent=2), encoding="utf-8")
    print(
        f"built {model.stats['triangles']:,} triangles in {time.time() - t0:.1f}s "
        f"({model.stats['buildings']:,} buildings, {model.stats['surface_tris']:,} surface tris, "
        f"{model.stats['terrain_tris']:,} terrain tris, {model.stats['sea_tris']:,} sea tris)"
    )
    if not args.no_glb:
        t1 = time.time()
        glb = export_glb(model, out_dir / f"{district.slug}.glb")
        print(f"glb   -> {glb} ({glb.stat().st_size / 1e6:.1f} MB, {time.time() - t1:.1f}s)")
    if not args.no_previews:
        t1 = time.time()
        top = render_top(model, out_dir / "top.png", title=district.name)
        print(f"top   -> {top} ({time.time() - t1:.1f}s)")
        if not args.no_oblique:
            t1 = time.time()
            obl = render_oblique(model, out_dir / "oblique.png")
            print(f"oblique -> {obl} ({time.time() - t1:.1f}s)")
    return 0


def build_city_safe(district, source):
    from .build import build_city

    return build_city(district, source)


def _cmd_gta5_src(args) -> int:
    from .gta5 import write_gta5_source
    from .tarifas import TarifasSource

    district = get_district(args.place)
    out_dir = Path(args.out) if args.out else Path("out") / district.slug / "gta5_src"
    t0 = time.time()
    manifest = write_gta5_source(
        district,
        TarifasSource(Path(args.cache)),
        out_dir,
        ytyp_name=args.name,
        ymap_name=args.name,
        lod_dist=args.lod_dist,
    )
    (out_dir / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    t = manifest["totals"]
    print(
        f"gta5 source ready in {out_dir} ({time.time() - t0:.1f}s): "
        f"{t['tiles']} tiles, {t['triangles']:,} tris, {t['collision_triangles']:,} collision tris"
    )
    return 0


def _find_blender(explicit: str | None) -> Path | None:
    cand = explicit or os.environ.get("TOPOS_BLENDER") or shutil.which("blender")
    if cand and Path(cand).exists():
        return Path(cand)
    return None


def _write_dist_readme(dist_dir: Path, manifest: dict) -> None:
    text = f"""Topos VI - {manifest['place_name']} (GTA V Legacy add-on map for GTA VI)

Files (load with vicerpf gta5 addon-map):
  {manifest['ytyp_name']}.ytyp       archetype list ({len(manifest['tiles'])} tiles)
  {manifest['ymap_name']}.ymap       map: one entity per tile
  {manifest.get('ytd_name', 'hv_harbour')}.ytd            shared texture dictionary ({len(manifest['materials'])} textures)
  hv_<i>_<j>.ydr                     tile model, names its textures in the .ytd ({manifest['totals']['triangles']:,} triangles total)
  hv_col_<i>_<j>[_k].ybn             tile collision pieces ({manifest['totals']['collision_triangles']:,} triangles total)
  README.txt

The tiles share one .ytd: the models only name their textures, so vicerpf creates one picture per
texture (~40) instead of one per tile and texture. Keep the .ytd next to the tiles.

Requirements:
  - Your own copy of GTA VI, Xbox Series build 1.0.2.1, offline story mode, running in VIctory, Darner, LarpCity or VODKA.
  - vicerpf 0.11.0 or newer and its mod loader (vicerpf mod loader --mods "<mods folder>").
  - Only one converted map (pack "v") can be installed at a time in vicerpf 0.17.x.

Install (use your own game folder, mods folder and coordinates):
  vicerpf gta5 addon-map "<this folder>" --game "<game folder>" --name herak --at=<x,y,z> -o herak --whole-ground

Then start the game, load your story save and teleport to <x,y,z> (for example with ViceMenu:
Teleport > Places > Go to coordinates).

Credits / licences:
  Geometry derived from the Tarifas Heraklion map (https://github.com/RealDCLN/tarifas-heraklion).
  Map data (c) OpenStreetMap contributors, ODbL 1.0; terrain from Copernicus DEM; footprints from Overture/Microsoft; ESA WorldCover.
  Not affiliated with or endorsed by Rockstar Games or Take-Two Interactive. No game files are included.
  The generated assets are for personal, non-commercial use; keep this README and attribution with any copy.
"""
    (dist_dir / "README.txt").write_text(text, encoding="utf-8")


def _cmd_gta5_export(args) -> int:
    district = get_district(args.place)
    src_dir = Path(args.src) if args.src else Path("out") / district.slug / "gta5_src"
    manifest_path = src_dir / "manifest.json"
    if not manifest_path.exists():
        print(f"error: {manifest_path} not found - run `topos-vi gta5-src` first", file=sys.stderr)
        return 2
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    export_dir = Path(args.out) if args.out else Path("out") / district.slug / "gta5_export"
    export_dir.mkdir(parents=True, exist_ok=True)
    blender = _find_blender(args.blender)
    if blender is None:
        print(
            "error: Blender not found. Pass --blender <blender.exe> or set TOPOS_BLENDER.",
            file=sys.stderr,
        )
        return 2
    script = REPO_ROOT / "tools" / "sollumz_export.py"
    cmd = [
        str(blender),
        "-b",
        "--factory-startup",
        "--online-mode",
        "--python",
        str(script),
        "--",
        str(manifest_path.resolve()),
        str(export_dir.resolve()),
        args.addon,
        str(args.limit or 0),
    ]
    print("running:", " ".join(cmd[:6]), "...")
    t0 = time.time()
    proc = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    for line in proc.stdout.splitlines():
        if line.startswith("TOPOS") or "Error" in line or "Traceback" in line:
            print(" ", line)
    ok = proc.returncode == 0 and "TOPOS_EXPORT_OK" in proc.stdout
    if not ok:
        tail = "\n".join(proc.stdout.splitlines()[-25:])
        print(f"error: Blender export failed (exit {proc.returncode})\n{tail}", file=sys.stderr)
        return 1
    print(f"exported in {time.time() - t0:.1f}s to {export_dir}")

    # check expected files
    expected = [f"{manifest['ytyp_name']}.ytyp", f"{manifest['ymap_name']}.ymap"]
    if manifest.get("ytd_name"):
        expected.append(f"{manifest['ytd_name']}.ytd")
    tiles = manifest["tiles"][: args.limit] if args.limit else manifest["tiles"]
    for t in tiles:
        if t["tris"] > 0:
            expected.append(f"{t['name']}.ydr")
        for c in t.get("cols", []):
            expected.append(f"{c['name']}.ybn")
    missing = [e for e in expected if not (export_dir / e).exists()]
    if missing:
        print(f"error: missing outputs: {', '.join(missing[:8])}", file=sys.stderr)
        return 1
    print(f"verified {len(expected)} files")

    if args.dist:
        dist = Path(args.dist)
        if dist.exists():
            shutil.rmtree(dist)
        dist.mkdir(parents=True)
        for name in expected:
            shutil.copy2(export_dir / name, dist / name)
        _write_dist_readme(dist, manifest)
        print(f"dist  -> {dist} ({sum(p.stat().st_size for p in dist.iterdir()) / 1e6:.1f} MB)")

    if args.vicerpf:
        vp = Path(args.vicerpf)
        res = subprocess.run([str(vp), "gta5", "ls", str(export_dir)], capture_output=True, text=True)
        print(res.stdout.strip() or res.stderr.strip())
        if res.returncode != 0:
            return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="topos-vi", description="Turn a real place into a GTA VI add-on map.")
    ap.add_argument("--version", action="version", version=f"topos-vi {__version__}")
    sub = ap.add_subparsers(dest="command", required=True)

    p_places = sub.add_parser("places", help="list available places/districts")
    p_places.set_defaults(func=_cmd_places)

    p_build = sub.add_parser("build", help="build the stylised city model + previews for a place")
    p_build.add_argument("--place", default="heraklion-harbour")
    p_build.add_argument("--cache", default="data/tarifas", help="where Tarifas map chunks are cached")
    p_build.add_argument("--out", default=None, help="output folder (default: out/<place>)")
    p_build.add_argument("--no-glb", action="store_true")
    p_build.add_argument("--no-previews", action="store_true")
    p_build.add_argument("--no-oblique", action="store_true")
    p_build.set_defaults(func=_cmd_build)

    p_src = sub.add_parser("gta5-src", help="write textures + tile meshes + manifest for the GTA V export")
    p_src.add_argument("--place", default="heraklion-harbour")
    p_src.add_argument("--cache", default="data/tarifas")
    p_src.add_argument("--out", default=None, help="default: out/<place>/gta5_src")
    p_src.add_argument("--name", default="hv_harbour", help="YMAP/YTYP asset name (lowercase letters, digits, _)")
    p_src.add_argument("--lod-dist", type=float, default=650.0)
    p_src.set_defaults(func=_cmd_gta5_src)

    p_exp = sub.add_parser("gta5-export", help="run Blender/Sollumz to export .ydr/.ybn/.ymap/.ytyp")
    p_exp.add_argument("--place", default="heraklion-harbour")
    p_exp.add_argument("--src", default=None, help="manifest folder (default: out/<place>/gta5_src)")
    p_exp.add_argument("--out", default=None, help="export folder (default: out/<place>/gta5_export)")
    p_exp.add_argument("--dist", default=None, help="copy verified files (+README) to this folder")
    p_exp.add_argument("--blender", default=None, help="path to blender.exe (or TOPOS_BLENDER)")
    p_exp.add_argument("--addon", default="bl_ext.user_default.sollumz")
    p_exp.add_argument("--limit", type=int, default=0, help="only export the first N tiles (testing)")
    p_exp.add_argument("--vicerpf", default=None, help="path to vicerpf.exe to verify the output")
    p_exp.set_defaults(func=_cmd_gta5_export)

    args = ap.parse_args(argv)
    try:
        return args.func(args)
    except KeyError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
