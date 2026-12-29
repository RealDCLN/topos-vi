# Build & test notes (v1.0.0)

Reference build of the Heraklion **Venetian Harbour & Old Town** district on the dev PC: Windows, GTA VI Xbox Series build 1.0.2.1 under the Darner layer, vicerpf 0.17.1, Blender 4.5.18 LTS + Sollumz 2.9.1, ViceHook 0.38.0 + ViceMenu for teleporting. Paths below use `<game folder>` / `<mods folder>` placeholders.

## Pipeline commands

```powershell
# 1. stylised city mesh + previews             -> out/heraklion-harbour/
python -m topos_vi build

# 2. DDS textures + 29 tile meshes + manifest  -> out/heraklion-harbour/gta5_src/
python -m topos_vi gta5-src

# 3. headless Blender + Sollumz export         -> out/heraklion-harbour/gta5_export/, dist/herak/
python -m topos_vi gta5-export --blender <blender.exe> --vicerpf <vicerpf.exe> --dist dist\herak

# 4. GTA V Legacy add-on map -> GTA VI pack + package
vicerpf gta5 addon-map dist\herak --game "<game folder>" --name herak `
    --at=2000,-5000,1.0 -o out\heraklion-harbour\vi\herak --layer darner --whole-ground
```

## Stage 2 output (`dist/herak/`, 14.0 MB)

| File | Count | Notes |
|---|---|---|
| `hv_<i>_<j>.ydr` | 29 | GTA V Legacy, resource version 165; 439,905 triangles in total (buildings incl. 134k window triangles, 701 street trees, terrain, surfaces, roofs). The models name their diffuse textures (`hv_asphalt`, `hv_facade_07`, …) rather than embedding them |
| `hv_harbour.ytd` | 1 | Shared texture dictionary with 54 textures (51 palette + window glass, tree leaves, tree trunk; 64×64 uncompressed DDS, vicerpf converts them into 128×128 BC7 pictures), 246 KB |
| `hv_col_<i>_<j>[_k].ybn` | 50 | Collision pieces of at most 1,500 triangles each; 44,382 triangles in total |
| `hv_harbour.ymap` | 1 | 29 entities, one HD entity per tile, `lod_dist` 650 |
| `hv_harbour.ytyp` | 1 | 29 archetypes, one per drawable |
| `README.txt` | 1 | Install notes and attribution, written by `--dist` |

`vicerpf gta5 ls` accepts every file and `vicerpf gta5 map` lists all 29 entities.

## Stage 3 conversion (vicerpf 0.17.1, real game folder)

```
read 29 .ydrs, 50 .ybns, 1 .ymap, 1 .ytyp, 1 .ytd
herak is in out\heraklion-harbour\vi\herak: 2062 new props, placed 2062 times, 43 pictures, 50 collision files
  in GTA VI it goes from 1110.5,-5634.2,1.0 to 2889.5,-4365.8,54.5
  the point -6.0700073,-9.179993,-0.87108 of the GTA V map is now at 2000,-5000,1, turned 0 degrees
  to see it, go to 1749 -5252 24
```

| Item | Value |
|---|---|
| Placement (`--at`) | `2000,-5000,1.0` |
| In-game bounds | x 1110.5 … 2889.5, y -5634.2 … -4365.8, z 1.0 … 54.5 |
| Tested viewpoint | `2250 -4950 10` (the converter's own suggestion is the middle of the bounds, `1749 -5252 24`) |
| New props | 2,062 |
| Pictures in `ttdb_props.ttpf` | 43 (rebuilt store ≈34.3 MB, original 33.65 MB) |
| Collision files | 50 |

- **Placement:** the `--at` point was chosen from the game's own placement map (`vicerpf map build` / `vicerpf map export`, ~2.6 M entities) as an empty 2.25 km × 1.75 km water window south-east of the main landmass, north of the small southern islands. Nothing of Leonida is covered.
- **Converter notices:** small floor/roof spots without collision directly beneath them — up to a few hundred m² per tile (the largest ≈380 m² of 121,000 m²; mostly tree canopies and roofs), plus the interior room-light scan is skipped because the map is too large. The district is an exterior map, so that is expected.

## Install

```powershell
vicerpf mod loader --mods "<mods folder>" --yes --layer darner
Copy-Item -Recurse -Force out\heraklion-harbour\vi\herak\own\rpf "<mods folder>"
vicerpf mod install "<game folder>" "out\heraklion-harbour\vi\herak\package" --mods "<mods folder>" --layer darner
vicerpf mod list --mods "<mods folder>" --layer darner
```

Mods folder contents for the map: `vicerpf_mods.dll`, `rpf\pack\v\v.rpf` (34 MB), `rpf\appdata0.rpf`, `rpf\pack\core_restofworld\data\ttdb\props\ttdb_props.ttpf` (34 MB) and `vicerpf\...`. ViceHook + ViceMenu (`ViceHook.dll`, `Vice*.asi`, `ViceMenu.ini`) were also present for teleporting (`F4`).

## In-game verification (Darner layer)

The map was checked in throwaway test saves: original saves were backed up, moved aside and restored byte-for-byte afterwards, and the test saves were deleted.

| Check | Result |
|---|---|
| Streaming | all 29 tile props stream in with distance (old-town blocks, streets, breakwater, harbour, sea plane) |
| Collision | holds the player on the map's ground; ViceMenu's ground probe under a z 10.19 teleport reads 8.24 m, matching the terrain height there |
| Textures | plaster facades, terracotta and concrete roofs, asphalt, paving slabs, grass, sand, sea plane — all render from the shared `.ytd` |
| Stability | no crash |
| Frame rate | ~30 fps at 2560×1440 |

Teleport with ViceMenu: `F4 > Teleport > Places (the map's regions) > Go to coordinates` → `2250 -4950 10`. With a fresh save the game first shows the account picker and onboarding, then the new-game intro (skippable with Space); the prologue's scripted sequence can pull the player back if the teleport happens mid-sequence.

The in-game session checked the textured district (1,783 props, 40 pictures, 50 collision files). The final v1.0 mesh adds the facade windows, street trees and three textures (2,062 props, 43 pictures); it was re-exported with Blender/Sollumz and re-converted with vicerpf 0.17.1 cleanly, without another in-game pass.

![In-game: textured old town from above](images/ingame-fixed-aerial.jpg)
![In-game: street level](images/ingame-fixed-view.jpg)
![In-game: looking across the district](images/ingame-fixed-street.jpg)
![In-game: old-town street](images/ingame-fixed-street2.jpg)

## Engine notes

- **Shared `.ytd` rather than embedded textures.** Textures are kept in one shared `hv_harbour.ytd`; each `.ydr` only names them. vicerpf resolves those names against the mod's `.ytd` and creates one picture per texture. Embedding textures in every tile model instead makes vicerpf create one picture per tile *and* texture — 666 pictures for 29 tiles — and bloats the prop store to 44.8 MB (878 textures). The shared dictionary keeps it at 43 pictures and ~34.3 MB (~255 textures).

  | | Embedded per tile | Shared `.ytd` (v1.0) |
  |---|---|---|
  | `.ytd` files | 0 | 1 (`hv_harbour.ytd`, 246 KB) |
  | `.ydr` total size | 12.1 MB | 12.5 MB (with windows/trees) |
  | Pictures added to `ttdb_props.ttpf` | 666 | 43 |
  | Rebuilt `ttdb_props.ttpf` | 44.78 MB (878 textures) | ~34.3 MB (~255 textures) |
  | `dist/herak` total | 12.7 MB | 14.0 MB |

- **Collision splitting.** Collision covers the terrain grid (including the flat sea at z = 0) and every building's walls and roofs, without the road detail layers. It is split into `.ybn` pieces of at most 1,500 triangles: PyMateria's native collision encoder (`szio.gta5.native.provider.save_asset`) takes about 2 s for a 4.5k-triangle bound but about 120 s for 18k triangles, roughly quadratic. With the split, 44k collision triangles export in 50 files in reasonable time. vicerpf accepts up to 4,096 collision files.
- **Drawable export.** `.ydr` export is fast (an 18k-triangle tile with 36 materials and textures takes about 0.2 s). Textures must be uncompressed 64×64 A8R8G8B8 DDS bytes; the texture name comes from the DDS file stem.
- **Map coordinates.** Blender/GTA V frame: X east, Y north, Z up. Tarifas uses x east, z south, y up, so Y = -z. Tile drawables are built local to their tile centre and positioned by their YMAP entity; collision `.ybn` pieces are written in the district frame shared by all tiles.
- **vicerpf limits** (from its docs): 100,000 placed props, 4,096 collision files, 512 MB collision; only solid textured parts become props; ground collision is kept only near the map's models unless `--whole-ground` is passed; only one converted map pack (`v`) can be installed at a time.

## Known limitations

- Purely visual add-on: no traffic or pedestrian AI, interiors, water, glass or doors; Leonida stays untouched.
- Stylised look: flat roofs, 25 m-grid coastline, no hand-modelled landmark set-pieces yet.
- Only one converted map (`pack\v`) can be installed at a time.
- The prologue's scripted sequence can pull the player back if a teleport is done during it; teleports during passive moments hold.
- The district sits in open water at `2000,-5000,1`; morning sun and fog at that spot wash the view out.

## Uninstall

```powershell
vicerpf mod uninstall "<game folder>" herak --mods "<mods folder>" --layer darner
```

Then delete `<mods folder>\rpf\pack\v` if it was left behind. If you added ViceHook for teleporting, delete `ViceHook.dll`, `Vice*.asi`, `ViceMenu.ini`, `ViceConsole.log` and `ViceHook.log` from the mods folder.
