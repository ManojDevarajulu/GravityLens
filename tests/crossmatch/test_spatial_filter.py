"""Stage 1 spatial query tests against a real PostgreSQL server (temp tables only)."""

import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.crossmatch.distance_filter import apply_distance_filter
from src.crossmatch.spatial_filter import query_spatial_candidates
from tests.database.support import add_galaxy, connect_with_temp_schema


def pixels(**overrides):
    data = {
        "healpix_nside512": [10, 20, 30],
        "gw_pixel_probability": [0.6, 0.3, 0.09],
        "prob_density_sr": [100.0, 50.0, 15.0],
        "dist_mu": [120.0, 120.0, 120.0],
        "dist_sigma": [20.0, 20.0, 20.0],
        "dist_norm": [1e-4, 1e-4, 1e-4],
        "in_90_region": [True, True, False],
    }
    data.update(overrides)
    return pd.DataFrame(data)


class TestSpatialFilter(unittest.TestCase):
    def setUp(self):
        self.conn = connect_with_temp_schema()
        self.addCleanup(self.conn.close)

    def test_cap_keeps_highest_volume_probability_times_luminosity(self):
        # Galaxy 1 is brighter but 2.9 sigma away; galaxy 2 sits at the distance peak.
        add_galaxy(self.conn, 1, 10, 178.0, 3e10)
        add_galaxy(self.conn, 2, 10, 120.0, 1e10)
        result = query_spatial_candidates(self.conn, pixels(), max_final_candidates=1)
        self.assertEqual(list(result.candidates["galaxy_id"]), [2])
        self.assertEqual(result.matched_count, 2)
        self.assertTrue(result.truncated)

    def test_cap_uses_distance_normalisation(self):
        add_galaxy(self.conn, 1, 10, 120.0, 1e10)
        add_galaxy(self.conn, 2, 20, 120.0, 1e10)
        sky = pixels(dist_norm=[1e-5, 1e-3, 1e-4])
        result = query_spatial_candidates(self.conn, sky, max_final_candidates=1)
        self.assertEqual(list(result.candidates["galaxy_id"]), [2])

    def test_galaxy_without_luminosity_ranks_last(self):
        add_galaxy(self.conn, 1, 10, 120.0, None)
        add_galaxy(self.conn, 2, 30, 150.0, 1e8)
        result = query_spatial_candidates(self.conn, pixels(), max_final_candidates=1)
        self.assertEqual(list(result.candidates["galaxy_id"]), [2])

    def test_untruncated_result_is_not_flagged(self):
        add_galaxy(self.conn, 1, 10, 120.0, 1e10)
        result = query_spatial_candidates(self.conn, pixels())
        self.assertEqual(result.matched_count, 1)
        self.assertEqual(result.credible_level_used, 0.99)
        self.assertFalse(result.truncated)

    def test_falls_back_to_90_percent_region_when_99_exceeds_limit(self):
        for galaxy_id, pixel in enumerate([10, 10, 20, 30, 30], start=1):
            add_galaxy(self.conn, galaxy_id, pixel, 120.0, 1e10)
        result = query_spatial_candidates(self.conn, pixels(), max_spatial_candidates=4)
        self.assertEqual(result.credible_level_used, 0.90)
        self.assertEqual(sorted(result.candidates["galaxy_id"]), [1, 2, 3])
        self.assertEqual(result.matched_count, 3)

    def test_invalid_distance_pixels_excluded_and_negative_mu_kept(self):
        add_galaxy(self.conn, 1, 10, 30.0, 1e10)  # invalid pixel: mu = inf, norm = 0
        add_galaxy(self.conn, 2, 20, 30.0, 1e10)  # valid pixel with negative mu
        add_galaxy(self.conn, 3, 30, 120.0, 1e10)  # NaN normalisation
        sky = pixels(
            dist_mu=[float("inf"), -50.0, 120.0],
            dist_sigma=[1.0, 60.0, 20.0],
            dist_norm=[0.0, 1e-3, float("nan")],
        )
        result = query_spatial_candidates(self.conn, sky)
        self.assertEqual(list(result.candidates["galaxy_id"]), [2])
        self.assertEqual(list(apply_distance_filter(result.candidates)["galaxy_id"]), [2])

    def test_sql_window_matches_python_filter(self):
        # sigma_eff = 20.02 (spec-z at 180 Mpc), so 3 sigma = 60.06: 180.0 is in, 180.5 is out.
        add_galaxy(self.conn, 1, 10, 180.0, 1e10)
        add_galaxy(self.conn, 2, 10, 180.5, 1e10)
        result = query_spatial_candidates(self.conn, pixels())
        self.assertEqual(result.matched_count, 1)
        self.assertEqual(len(apply_distance_filter(result.candidates)), 1)


if __name__ == "__main__":
    unittest.main()
