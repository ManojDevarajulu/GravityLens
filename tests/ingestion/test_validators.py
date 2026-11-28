"""Unit tests for Phase 1 DataFrame and completeness surface validators."""

import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.ingestion.compute_completeness import compute_completeness_surface_from_aggregates
from src.ingestion.validators import validate_completeness_surface, validate_galaxy_dataframe


class TestValidators(unittest.TestCase):
    def test_validate_galaxy_dataframe_passes_valid_data(self):
        df = pd.DataFrame(
            {
                "ra": [10.5, 210.2],
                "dec": [41.2, -23.4],
                "healpix_nside64": [123, 456],
                "healpix_nside512": [10000, 20000],
                "completeness_fraction": [0.85, 0.42],
                "b_band_luminosity_solar": [1e10, 2.5e9],
                "b_band_luminosity_missing": [0, 0],
                "local_group_imputed": [0, 1],
                "extinction_flag": [0, 1],
            }
        )
        res = validate_galaxy_dataframe(df)
        self.assertTrue(res["passed"], msg=res["errors"])
        self.assertEqual(res["row_count"], 2)

    def test_validate_galaxy_dataframe_catches_out_of_range(self):
        df = pd.DataFrame(
            {
                "ra": [400.0],
                "dec": [-95.0],
                "healpix_nside64": [999999],
                "healpix_nside512": [-1],
                "completeness_fraction": [1.5],
                "b_band_luminosity_solar": [-5.0],
                "extinction_flag": [2],
            }
        )
        res = validate_galaxy_dataframe(df)
        self.assertFalse(res["passed"])
        self.assertEqual(len(res["errors"]), 7)

    def test_validate_completeness_surface(self):
        surface = compute_completeness_surface_from_aggregates(
            pd.DataFrame(
                {
                    "healpix_nside64": [1],
                    "shell_index": [0],
                    "observed_lum_solar": [1e11],
                }
            ),
            max_distance_mpc=100.0,
            shell_step_mpc=50.0,
        )
        res = validate_completeness_surface(surface)
        self.assertTrue(res["passed"], msg=res["errors"])
        self.assertEqual(res["shell_count"], 2)


if __name__ == "__main__":
    unittest.main()
