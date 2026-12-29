"""Places Topos VI can build.  A place is a lat/lon box plus a name."""

from __future__ import annotations

from dataclasses import dataclass

from . import geo


@dataclass(frozen=True)
class District:
    slug: str
    name: str
    city: str
    south: float
    west: float
    north: float
    east: float

    def world_bounds(self) -> tuple[float, float, float, float]:
        """(x_min, z_min, x_max, z_max) in Tarifas world metres."""
        x_min, z_max = geo.to_world(self.south, self.west)
        x_max, z_min = geo.to_world(self.north, self.east)
        return x_min, z_min, x_max, z_max

    def chunk_range(self) -> tuple[int, int, int, int]:
        """Inclusive chunk range (i0, i1, j0, j1) covering the box."""
        x_min, z_min, x_max, z_max = self.world_bounds()
        i0 = int((x_min - geo.X0) // geo.CHUNK)
        i1 = int((x_max - geo.X0) // geo.CHUNK)
        j0 = int((z_min - geo.Z0) // geo.CHUNK)
        j1 = int((z_max - geo.Z0) // geo.CHUNK)
        i0, i1 = max(i0, 0), min(i1, geo.NCX - 1)
        j0, j1 = max(j0, 0), min(j1, geo.NCZ - 1)
        return i0, i1, j0, j1

    @property
    def size_m(self) -> tuple[float, float]:
        x_min, z_min, x_max, z_max = self.world_bounds()
        return x_max - x_min, z_max - z_min


DISTRICTS: dict[str, District] = {
    # Venetian Harbour, Koules fortress, old town and the strip west to the
    # Venetian walls / Dermatas bay.  Proof-of-concept district.
    "heraklion-harbour": District(
        slug="heraklion-harbour",
        name="Heraklion - Venetian Harbour & Old Town",
        city="Heraklion, Crete, Greece",
        south=35.3370,
        west=25.1270,
        north=35.3478,
        east=25.1435,
    ),
}


def get_district(slug: str) -> District:
    try:
        return DISTRICTS[slug]
    except KeyError:
        raise KeyError(f"unknown place '{slug}'; known: {', '.join(sorted(DISTRICTS))}") from None
