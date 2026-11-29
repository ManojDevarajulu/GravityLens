"""Unit tests for Stage 1 batched spatial candidate filtering."""

import os
import sys
import unittest
from unittest.mock import patch

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.crossmatch.spatial_filter import query_spatial_candidates


class TestSpatialFilter(unittest.TestCase):
    def test_falls_back_to_90_percent_region_when_99_exceeds_limit(self):
        pixels_df = pd.DataFrame(
            {
                "healpix_nside512": [10, 20, 30],
                "gw_pixel_probability": [0.6, 0.3, 0.09],
                "prob_density_sr": [100.0, 50.0, 15.0],
                "dist_mu": [120.0, 120.0, 120.0],
                "dist_sigma": [20.0, 20.0, 20.0],
                "dist_norm": [1e-4, 1e-4, 1e-4],
                "in_90_region": [True, True, False],
            }
        )

        def fake_fetch(conn, pixel_ids):
            if 30 in pixel_ids:
                # Exceed limit -> force 90% fallback
                return pd.DataFrame(
                    {
                        "galaxy_id": list(range(1, 6)),
                        "healpix_nside512": [10, 10, 20, 30, 30],
                    }
                )
            return pd.DataFrame(
                {
                    "galaxy_id": [1, 2, 3],
                    "healpix_nside512": [10, 10, 20],
                }
            )

        with patch("src.crossmatch.spatial_filter._fetch_pixel_batches", side_effect=fake_fetch):
            merged, level = query_spatial_candidates(None, pixels_df, max_spatial_candidates=4)

        self.assertEqual(level, 0.90)
        self.assertEqual(len(merged), 3)
        self.assertTrue(set(merged["healpix_nside512"]).issubset({10, 20}))


if __name__ == "__main__":
    unittest.main()
