"""Unit tests for anisotropic Schechter completeness masking."""

import os
from pathlib import Path
import sys
import tempfile
import unittest

from astropy.io import fits
import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.ingestion.compute_completeness import (
    DEFAULT_NSIDE,
    GEHRELS_2016_LF,
    NORBERG_2002_LF,
    compute_completeness_surface_from_aggregates,
    compute_completeness_surface_from_galaxies,
    export_completeness_fits,
    interpolate_galaxy_completeness,
    shell_pixel_volume_mpc3,
)


class TestComputeCompleteness(unittest.TestCase):
    def test_schechter_expected_density_positive(self):
        rho1 = GEHRELS_2016_LF.expected_luminosity_density()
        rho2 = NORBERG_2002_LF.expected_luminosity_density()
        self.assertGreater(rho1, 1e7)
        self.assertGreater(rho2, 1e7)

    def test_completeness_surface_clipping_and_uncertainty(self):
        nside = DEFAULT_NSIDE
        npix = 12 * (nside ** 2)
        vol0 = shell_pixel_volume_mpc3(0.0, 50.0, nside=nside)
        rho_primary = GEHRELS_2016_LF.expected_luminosity_density()

        # Pixel 100 at 50% of expected luminosity density; Pixel 200 oversaturated (200%)
        agg = pd.DataFrame(
            {
                "healpix_nside64": [100, 200],
                "shell_index": [0, 0],
                "observed_lum_solar": [0.5 * rho_primary * vol0, 2.0 * rho_primary * vol0],
                "galaxy_count": [12, 45],
                "extinction_galaxy_count": [0, 0],
            }
        )
        surface = compute_completeness_surface_from_aggregates(
            agg,
            nside=nside,
            max_distance_mpc=200.0,
            shell_step_mpc=50.0,
            coarse_pool_below_mpc=0.0,
        )
        self.assertEqual(len(surface), npix * 4)

        p100 = surface[(surface["healpix_nside64"] == 100) & (surface["shell_index"] == 0)].iloc[0]
        p200 = surface[(surface["healpix_nside64"] == 200) & (surface["shell_index"] == 0)].iloc[0]
        p300 = surface[(surface["healpix_nside64"] == 300) & (surface["shell_index"] == 0)].iloc[0]

        self.assertAlmostEqual(p100["completeness_fraction"], 0.5, places=4)
        self.assertAlmostEqual(p200["completeness_fraction"], 1.0, places=4)
        self.assertAlmostEqual(p300["completeness_fraction"], 0.0, places=4)
        self.assertGreaterEqual(p100["completeness_uncertainty"], 0.0)
        self.assertLessEqual(p100["completeness_uncertainty"], 1.0)

    def test_interpolation_across_shells_and_fits_export(self):
        nside = DEFAULT_NSIDE
        vol0 = shell_pixel_volume_mpc3(0.0, 50.0, nside=nside)
        vol1 = shell_pixel_volume_mpc3(50.0, 100.0, nside=nside)
        rho = GEHRELS_2016_LF.expected_luminosity_density()

        # Build galaxy rows inside pixel 100 in shells 0 (100% complete) and 1 (20% complete)
        galaxies = pd.DataFrame(
            {
                "healpix_nside64": [100, 100],
                "luminosity_distance_mpc": [25.0, 75.0],
                "b_band_luminosity_solar": [1.0 * rho * vol0, 0.2 * rho * vol1],
                "extinction_flag": [0, 0],
            }
        )
        surface = compute_completeness_surface_from_galaxies(
            galaxies,
            nside=nside,
            max_distance_mpc=150.0,
            shell_step_mpc=50.0,
            coarse_pool_below_mpc=0.0,
        )

        # Midpoint between 25 Mpc (c=1.0) and 75 Mpc (c=0.2) is 50 Mpc -> c=0.6
        comp, unc, flag = interpolate_galaxy_completeness(
            np.array([25.0, 50.0, 75.0]),
            np.array([100, 100, 100]),
            surface,
            nside=nside,
        )
        self.assertAlmostEqual(comp[0], 1.0, places=4)
        self.assertAlmostEqual(comp[1], 0.6, places=4)
        self.assertAlmostEqual(comp[2], 0.2, places=4)
        self.assertEqual(len(unc), 3)
        self.assertEqual(len(flag), 3)

        with tempfile.TemporaryDirectory() as tmpdir:
            fits_path = export_completeness_fits(surface, Path(tmpdir) / "mask.fits", nside=nside)
            self.assertTrue(fits_path.exists())
            with fits.open(fits_path) as hdul:
                self.assertEqual(hdul[0].header["NSIDE"], nside)
                self.assertEqual(hdul["COMPLETENESS"].data.shape, (3, 12 * nside ** 2))
                self.assertEqual(hdul["UNCERTAINTY"].data.shape, (3, 12 * nside ** 2))

    def test_coarse_nside16_pooling_below_100_mpc(self):
        nside = DEFAULT_NSIDE
        vol0 = shell_pixel_volume_mpc3(0.0, 50.0, nside=nside)
        rho = GEHRELS_2016_LF.expected_luminosity_density()
        # Put 16x expected density in one NSIDE=64 pixel (pixel 0); its 15 sibling pixels
        # inside the same NSIDE=16 parent should receive pooled completeness = 1.0.
        agg = pd.DataFrame(
            {
                "healpix_nside64": [0],
                "shell_index": [0],
                "observed_lum_solar": [16.0 * rho * vol0],
            }
        )
        surface = compute_completeness_surface_from_aggregates(
            agg, nside=nside, max_distance_mpc=150.0, shell_step_mpc=50.0
        )
        shell0 = surface[surface["shell_index"] == 0]
        self.assertGreaterEqual((shell0["completeness_fraction"] > 0.99).sum(), 15)


if __name__ == "__main__":
    unittest.main()
