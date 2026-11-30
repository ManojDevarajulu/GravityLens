"""Unit tests for Phase 2 candidate feature assembly."""

import os
import sys
import unittest

import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.crossmatch.feature_assembler import assemble_candidate_features


class TestFeatureAssembler(unittest.TestCase):
    def test_assemble_candidate_features(self):
        df = pd.DataFrame(
            {
                "galaxy_id": [1, 2, 3],
                "ra": [10.0, 10.1, 80.0],
                "dec": [20.0, 20.0, -30.0],
                "luminosity_distance_mpc": [100.0, 100.0, 150.0],
                "b_band_luminosity_solar": [3e10, 1e10, 2e10],
                "healpix_nside64": [100, 100, 500],
                "gw_pixel_probability": [0.01, 0.01, 0.005],
                "distance_likelihood_score": [0.02, 0.02, 0.01],
            }
        )
        out = assemble_candidate_features(df, distance_mode_mpc=100.0)
        self.assertAlmostEqual(out.iloc[0]["joint_localization_score"], 0.0002)
        self.assertAlmostEqual(out.iloc[0]["luminosity_dominance"], 0.75)
        self.assertAlmostEqual(out.iloc[1]["luminosity_dominance"], 0.25)
        self.assertAlmostEqual(out.iloc[2]["luminosity_dominance"], 1.0)
        self.assertAlmostEqual(out.iloc[0]["distance_ratio"], 1.0)
        self.assertAlmostEqual(out.iloc[2]["distance_ratio"], 1.5)
        # Galaxies 1 & 2 are ~0.094 deg apart (< 0.57 deg = 1 Mpc at 100 Mpc); galaxy 3 is isolated
        self.assertGreater(out.iloc[0]["local_galaxy_number_density"], 0.0)
        self.assertAlmostEqual(out.iloc[2]["local_galaxy_number_density"], 0.0)


if __name__ == "__main__":
    unittest.main()
