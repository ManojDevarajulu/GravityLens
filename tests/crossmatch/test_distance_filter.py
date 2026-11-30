"""Unit tests for Stage 2 3D distance filtering and photo-z error propagation."""

import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.crossmatch.distance_filter import apply_distance_filter


class TestDistanceFilter(unittest.TestCase):
    def test_distance_window_and_photoz_uncertainty_propagation(self):
        df = pd.DataFrame(
            {
                "galaxy_id": [1, 2, 3, 4],
                "luminosity_distance_mpc": [120.0, 185.0, 185.0, 1150.0],
                "luminosity_distance_err_mpc": [np.nan, np.nan, np.nan, np.nan],
                "redshift_type": ["s", "s", "p", "s"],
                "dist_mu": [120.0, 120.0, 120.0, 120.0],
                "dist_sigma": [20.0, 20.0, 20.0, 20.0],
                "dist_norm": [1.0 / (120.0 ** 2)] * 4,
            }
        )
        # Galaxy 1 (120 Mpc, spec-z): |120 - 120| = 0 <= 3*20 -> KEEP
        # Galaxy 2 (185 Mpc, spec-z): |185 - 120| = 65 > 3*20.02 -> DROP
        # Galaxy 3 (185 Mpc, photo-z): sigma_gal = 0.05*185 = 9.25 -> sigma_eff = sqrt(400+85.56) = 22.04
        #                              3*22.04 = 66.1 > 65 -> KEEP!
        # Galaxy 4 (1150 Mpc): > 1000 Mpc catalog bound -> DROP
        filtered = apply_distance_filter(df, n_sigma=3.0)
        self.assertEqual(list(filtered["galaxy_id"]), [1, 3])
        self.assertGreater(filtered.iloc[0]["distance_likelihood_score"], filtered.iloc[1]["distance_likelihood_score"])

    def test_score_is_volume_density_without_distance_squared(self):
        # Equal offsets on either side of the peak must score equally.
        out = apply_distance_filter(frame([80.0, 160.0], mu=120.0, sigma=20.0, norm=1e-4))
        for d, score in zip([80.0, 160.0], out["distance_likelihood_score"]):
            sigma_eff = np.sqrt(20.0 ** 2 + (0.005 * d) ** 2)
            expected = 1e-4 * np.exp(-0.5 * (40.0 / sigma_eff) ** 2) / (np.sqrt(2 * np.pi) * sigma_eff)
            self.assertAlmostEqual(score / expected, 1.0, places=9)

    def test_invalid_normalisation_is_dropped_not_replaced(self):
        for norm in (0.0, np.nan, np.inf):
            self.assertEqual(len(apply_distance_filter(frame([120.0], 120.0, 20.0, norm))), 0, norm)

    def test_negative_mu_is_valid(self):
        self.assertEqual(len(apply_distance_filter(frame([30.0], -50.0, 60.0, 1e-3))), 1)

    def test_missing_normalisation_column_is_an_error(self):
        with self.assertRaises(KeyError):
            apply_distance_filter(frame([120.0], 120.0, 20.0, 1e-4).drop(columns="dist_norm"))


def frame(distances, mu, sigma, norm):
    n = len(distances)
    return pd.DataFrame(
        {
            "luminosity_distance_mpc": distances,
            "redshift_type": ["s"] * n,
            "dist_mu": [mu] * n,
            "dist_sigma": [sigma] * n,
            "dist_norm": [norm] * n,
        }
    )


if __name__ == "__main__":
    unittest.main()
