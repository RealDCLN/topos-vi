# Topos VI

**Turn a real place into a GTA VI add-on map.** First target: **Heraklion, Crete** — the Venetian Harbour & Old Town.

> GTA VI has no official PC release. On PC it runs through community compatibility layers built from the Xbox Series version 1.0.2.1, in offline story mode only. Topos VI makes add-on maps for that setup and needs **your own copy** of the game. No game files live in this repo, and nothing here helps you obtain them.

| Stylised city mesh — top-down | Stylised city mesh — oblique |
|---|---|
| ![Heraklion top-down preview](docs/images/top.jpg) | ![Heraklion oblique preview](docs/images/oblique.jpg) |

| In-game — aerial | In-game — street level |
|---|---|
| ![In-game: textured old town from above](docs/images/ingame-fixed-aerial.jpg) | ![In-game: street level](docs/images/ingame-fixed-view.jpg) |

*In-game (GTA VI on PC via the Darner layer): textured old town, streamed by distance, with collision. (Screenshots from the textured district session; v1.0 adds windowed facades and street trees to the mesh.)*

## Status

Version **1.0.0** ships the full pipeline for one proof-of-concept district and verifies the result in game: the **Venetian Harbour & Old Town** of Heraklion — the breakwater and Koules fortress, the harbour basin, the coastal road, the dense old-town street grid and the port/warehouse area to the east. It covers 7 × 5 chunks of 250 m (≈ 1.75 km × 1.25 km, 29 non-empty tiles).

| Stage | What | State in v1.0.0 |
|---|---|---|
| 1 | Real place → stylised 3D city mesh → `.glb` + previews | **Shipped.** 29 tiles, 2,816 buildings, 441k triangles (134k window triangles, 701 street trees): terrain, sea and 17 surface layers; extruded buildings with windowed facades; terracotta and concrete roofs |
| 2 | Mesh → GTA V Legacy add-on-map assets (`.ydr`, `.ytd`, `.ybn`, `.ymap`, `.ytyp`) | **Shipped.** 29 `.ydr` (resource version 165), one shared `hv_harbour.ytd` with 54 textures, 50 `.ybn` collision pieces, 1 `.ymap` with 29 entities, 1 `.ytyp`; `dist/herak/` 14.0 MB; verified with vicerpf 0.17.1 |
| 3 | Convert with `vicerpf gta5 addon-map` and play | **Verified in-game.** Textured district played in-game (1,783 props, 40 pictures, 50 collision files; textures, distance streaming, collision, ~30 fps at 2560×1440). v1.0 final assets add windows, trees and 3 textures → 2,062 props, 43 pictures, re-exported and re-converted cleanly with vicerpf; placed at `2000,-5000,1` in open water south-east of the main landmass (viewpoint `2250 -4950 10`) |
| 4 | Whole Heraklion, any-place input, landmarks, gameplay hooks | Roadmap — see [docs/ROADMAP.md](docs/ROADMAP.md) |

## How it works

```
Tarifas Heraklion map chunks (OSM + DEM + footprints, pre-built)
        │  src/topos_vi/tarifas.py, geo.py
        ▼
stylised CityModel: terrain, sea, 17 surface layers, extruded buildings, street trees
        │  build.py, export_glb.py, preview.py  ──► .glb + top.png + oblique.png
        ▼
per-250 m tiles + 54 procedural 64×64 DDS textures + manifest  ──► out/<place>/gta5_src/
        │  tiles.py, textures.py, gta5.py
        ▼
headless Blender 4.5 + Sollumz 2.9 export (GTA V Legacy binaries)  ──► out/<place>/gta5_export/
        │  tools/sollumz_export.py
        ▼
dist/herak/ (.ydr, .ytd, .ybn, .ymap, .ytyp)  ──► vicerpf gta5 addon-map  ──► GTA VI add-on area
```

- **Geometry source:** the pre-built Heraklion map of [tarifas-heraklion](https://github.com/RealDCLN/tarifas-heraklion) (`public/heraklion/map/`: 250 m chunk binaries, 25 m height grid). Each chunk already contains ground surfaces as triangle meshes (`asphalt`, `walk`, `ped`, `grass`, `water`, …) and buildings with footprints, heights, levels, style and seed. Only the needed chunks are downloaded and cached under `data/tarifas/`.
- **Look:** flat-shaded stylised city. Facades take one of 30 Tarifas tint colours (same hash as the source data) and get geometric window quads (dark glass, rows every 3.1 m); roofs are terracotta or concrete, surfaces use a 17-layer palette, simple street trees (trunk + two-box canopy) stand on grass and forest areas, and all textures are 64×64 tileable DDS (plaster, paving, roof tiles, asphalt, sea, …).
- **Tiles:** one `.ydr` per 250 m chunk; its YMAP entity sits at the tile centre.
- **Conversion:** `vicerpf gta5 addon-map` (vicerpf 0.11+) turns a GTA V Legacy add-on map into one new place in GTA VI — streamed by distance, with collision, placed at `--at x,y,z`.

## Design notes

- **Shared texture dictionary.** Models only name their textures; all 54 live in one `hv_harbour.ytd`. Embedding textures in every `.ydr` makes vicerpf create one picture per tile and texture (666 for 29 tiles) and bloats the prop store to 44.8 MB. The shared dictionary brings that down to 43 pictures and ~34.3 MB, and keeps the whole `dist/herak/` folder at 14.0 MB.
- **Split collision.** Collision is the terrain grid (including the flat sea at z = 0, so nobody falls out) plus every building's walls and roofs. It is split into `.ybn` pieces of at most 1,500 triangles: PyMateria's collision encoder slows down sharply on large meshes, and vicerpf accepts up to 4,096 collision files.
- **GTA V Legacy formats.** `vicerpf gta5 addon-map` reads GTA V Legacy add-on maps; the `.ydr` files report resource version 165.
- **Placement.** The district is placed in open water picked from the game's own placement map, so nothing of Leonida is covered.

## Quickstart

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -e .

# 1) stylised city mesh + previews -> out/heraklion-harbour/
.\.venv\Scripts\python -m topos_vi build

# 2) textures + tile meshes + manifest -> out/heraklion-harbour/gta5_src/
.\.venv\Scripts\python -m topos_vi gta5-src

# 3) headless Blender + Sollumz export -> dist\herak\
.\.venv\Scripts\python -m topos_vi gta5-export `
    --blender  "C:\path\to\blender.exe" `
    --vicerpf  "C:\path\to\vicerpf.exe" `
    --dist     dist\herak
```

`build` writes `heraklion-harbour.glb`, `top.png`, `oblique.png` and `stats.json`; options are `--no-glb`, `--no-previews`, `--no-oblique`, `--place`, `--cache`, `--out`. `gta5-export` finds Blender from `--blender` or `TOPOS_BLENDER`; `--limit N` exports only the first N tiles; `--vicerpf` checks the result with `vicerpf gta5 ls`; `--dist` copies the verified files plus an install `README.txt`.

**Requirements**

- Python 3.11+.
- **Blender 4.2+** (tested with 4.5.18 LTS) with the [Sollumz](https://github.com/Sollumz/Sollumz) extension 2.9.x and its dependencies `szio` and `PyMateria`. Install `Sollumz.zip` from the Sollumz releases as an extension and enable it; it will offer to install its dependencies.
- Optional: `vicerpf` 0.11+ (tested with 0.17.1) to verify the output, convert it and install it.

## Install in GTA VI

Tested on the dev PC: GTA VI build 1.0.2.1 under the Darner layer. Any launcher supported by vicerpf's mod loader works the same way — substitute your own paths.

```bat
:: 1) one-time: prepare vicerpf's mod loader in your mods folder
vicerpf mod loader --mods "<mods folder>"

:: 2) convert the add-on map for your game (pick your own --at coordinates, or use these)
vicerpf gta5 addon-map "dist\herak" --game "<game folder>" --name herak --at=2000,-5000,1.0 -o herak --whole-ground

:: 3) install: copy the generated RPF, then register the package
copy herak\own\rpf "<mods folder>\rpf"
vicerpf mod install "<game folder>" "herak\package" --mods "<mods folder>"
```

Start the game, load your story save, and teleport to **`2250 -4950 10`** (with ViceHook + ViceMenu: `F4 > Teleport > Go to coordinates`). The converter prints the in-game bounds and a suggested viewpoint for whatever `--at` you choose.

- Only one converted map can be installed at a time (vicerpf 0.17.x stores it in `pack\v`).
- If the converter prints warnings, read them: they say exactly which floor/roof areas were left without collision.
- Full command log, asset counts, verification notes and uninstall steps: [docs/BUILD_NOTES.md](docs/BUILD_NOTES.md).

## Known limitations

- **Add-on area, not a world replacement.** The district sits in open water away from Leonida; the game's own world is untouched and stays visible on the horizon.
- **Purely visual.** No traffic or pedestrian AI, no interiors, water, glass or doors.
- **One converted map at a time.**
- **Stylised look.** Flat-shaded blocks, 25 m terrain grid coastline, no hand-modelled landmarks yet.
- **Prologue sequence.** Teleporting during the prologue's scripted sequence can pull the player back; teleport during a passive moment or from a normal save.

## Repo layout

```
src/topos_vi/
  geo.py        world coordinate system (Heraklion anchor, 250 m chunks, 25 m height grid)
  tarifas.py    download + decode Tarifas Heraklion chunks and height grid
  places.py     district definitions (lat/lon box -> chunk range)
  build.py      chunk data -> stylised triangle meshes per material (terrain, sea, surfaces, buildings)
  export_glb.py GLB export (trimesh)
  preview.py    top-down (matplotlib) and oblique (PIL software renderer) previews
  textures.py   procedural 64x64 tileable diffuse textures + uncompressed DDS writer
  tiles.py      district -> per-250 m tile models + collision pieces
  gta5.py       write manifest + DDS textures + npz tiles for the Blender export
  cli.py        `places`, `build`, `gta5-src`, `gta5-export`
tools/
  sollumz_export.py  headless Blender + Sollumz exporter (drawables, collision, archetypes, YMAP)
docs/
  BUILD_NOTES.md  build, conversion and in-game verification notes for v1.0.0
  ROADMAP.md      what shipped in v1.0 and what comes next
  images/         preview renders and in-game screenshots
CHANGELOG.md      release notes
CREDITS.md        data provenance and third-party licences
```

## Rules of the road

- Single-player / offline story mode only. Nothing that cheats in other people's sessions.
- The repo contains code, docs and preview images only — no game files. The preview renders are produced by this project; the in-game screenshots are ordinary gameplay captures showing the add-on map.
- Map data: © OpenStreetMap contributors (ODbL 1.0); attribution is kept in every preview, the manifest and the mod's README.
- Not affiliated with or endorsed by Rockstar Games, Take-Two, Microsoft, or the Tarifas authors.

## License

MIT (see [LICENSE](LICENSE)) for Topos VI's own code. Third-party data and tools keep their own terms — see [CREDITS.md](CREDITS.md).
