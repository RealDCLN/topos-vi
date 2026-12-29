# Roadmap

Topos VI turns a real place into a GTA VI add-on map. This is what v1.0.0 ships and where it goes next.

## Shipped in v1.0.0

- **Heraklion — Venetian Harbour & Old Town**, a 1.75 km × 1.25 km district (29 tiles of 250 m, 2,816 buildings): terrain, sea, 17 surface layers, extruded buildings with 30 facade tints and windowed facades, street trees, terracotta/concrete roofs.
- **Stylised city mesh export:** `.glb` plus top-down and oblique previews.
- **GTA V Legacy add-on-map export:** 29 `.ydr` (resource version 165), one shared 54-texture `hv_harbour.ytd`, 50 `.ybn` collision pieces, one `.ymap` (29 entities), one `.ytyp`.
- **Conversion and in-game verification:** 2,062 props, 43 pictures, 50 collision files, placed at `2000,-5000,1` in open water south-east of the main landmass; textures, streaming and collision verified in-game under the Darner layer.

Details: [BUILD_NOTES.md](BUILD_NOTES.md).

## Next

### Whole Heraklion

The full Tarifas Heraklion sheet is 12 × 12 km with 35,051 buildings (~2,090 chunks). The pipeline already works per 250 m tile; the work is larger export tiles (fewer `.ydr` / collision files per area), an object and file-size budget that fits the converter's limits, and checking streaming and frame rate at city scale.

### Any place

Replace the Tarifas source with a generic **OpenStreetMap + DEM** input (Overpass for roads, footprints and water; a DEM for terrain) behind the same `CityModel` / tile interface. Tarifas' pre-built chunks are a shortcut for Heraklion only; generic input is what makes "turn a real place into a GTA VI add-on map" true for any place.

### Landmark set-pieces

Hand-modelled meshes swapped in by OSM id or name: the Koules fortress, the Venetian walls, the Morosini fountain, Agios Minas cathedral, and the harbour front. Opened up by the generic input, first used for Heraklion.

### Mesh polish

- Pitched roofs instead of flat extrusions.
- Kerbs and quay walls along roads and the harbour edge.
- Boats in the harbour basin (Tarifas carries `boats.json`).
- Smoother coastline: interpolate the 25 m terrain grid at the shore instead of following its stair steps.
- Trees beyond the street trees: the source carries `trees` arrays per chunk.

### Minimap and gameplay hooks

- Minimap/radar tiles and place names from the same OSM data.
- Vehicle pathing on real streets using the real road graph.
- Pedestrian and traffic hooks via **VISE** / **ViceHook** plugins.

## Long-term research

A true world replacement — swapping Leonida for another place — is not possible with public tooling today. It would need loaders for the game's world streaming, terrain, navmesh and mission formats. Topos VI therefore delivers an add-on area placed in open water, and treats world replacement as a research question rather than a deliverable.
