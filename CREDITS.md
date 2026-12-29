# Credits, data provenance and licences

Topos VI's own code is MIT licensed (see `LICENSE`). It builds on data and tools with their own terms:

## Map data

The Heraklion geometry is derived from the **tarifas-heraklion** fork of the browser taxi game *Tarifas*:

- Repository: <https://github.com/RealDCLN/tarifas-heraklion> (fork © DCLN; upstream *Tarifas* © Christos Porios, <https://github.com/christosporios/tarifas>).
- **Only the built map data files** under `public/heraklion/map/` (chunk binaries, `height.bin`, `index.json`) and the coordinate/anchor constants are used. DCLN's fork contributions are MIT licensed.
- Two small helpers in `src/topos_vi/build.py` follow the Tarifas map tools (`tools/grid.mjs` / `tools/geo.mjs`): the deterministic hash used for tint selection and the 30-colour facade palette with its tint index rule. They are small, non-substantial fragments, credited here to the Tarifas project. Everything else in Topos VI is original code.
- The fork's README and CREDITS note that upstream Tarifas has no licence file, so nothing else from upstream is reused.

The Tarifas Heraklion map was itself built from:

- **OpenStreetMap** contributors — roads, buildings, quays, shops, street names. © OpenStreetMap contributors, available under the **Open Database License (ODbL) 1.0**. Any redistribution of derived data or a public map must keep attribution ("© OpenStreetMap contributors") and share alike as ODbL requires.
- **Copernicus DEM** (GLO-30 surface model) — terrain heights, processed into the 25 m ground grid.
- **Overture Maps / Microsoft** building footprints — outer-house fill where OpenStreetMap has no footprints.
- **ESA WorldCover** — built-up mask used while smoothing the ground.
- Other sources listed in the fork's `CREDITS.md` (e.g. free satellite-derived data) apply to visuals not used by Topos VI.

## Tools and formats

- **vicerpf** by 0x000NULL (<https://github.com/0x000NULL/vicerpf>, MIT) — GTA VI RPF9 archive tool and `gta5 addon-map` converter. Not bundled; used at export/install time.
- **ViceHook** by 0x000NULL (<https://github.com/0x000NULL/vicehook>, MIT) — GTA VI script hook / `.asi` loader for offline story mode.
- **VISE** (<https://github.com/letilav0/VISE>) — VI Script Extender.
- **Sollumz** (<https://github.com/Sollumz/Sollumz>, GPL-3.0) and **szio** — Blender add-on / RAGE asset format library used (as an external tool, not linked) to write GTA V Legacy `.ydr` / `.ybn` / `.ymap` / `.ytyp` / `.ytd` files.
- **trimesh**, **Shapely**, **NumPy**, **matplotlib**, **Pillow** — Python geometry and rendering.

## Game

*Grand Theft Auto VI* and related marks belong to Rockstar Games / Take-Two Interactive. Topos VI is a fan project, not affiliated with or endorsed by them. No game files are hosted or linked here; building and using the mod requires your own copy of the game (Xbox Series build 1.0.2.1) running offline in single-player. The in-game screenshots under `docs/images/` are ordinary gameplay captures of our add-on map and contain game imagery; the preview renders (`top.jpg`, `oblique.jpg`) are produced by this project's own renderer.
