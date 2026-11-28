"""Unit tests for GLADE+ ingestion transformations."""

import os
import sys
import unittest

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.ingestion.ingest_glade import (
    clean_chunk,
    compute_redshift_type,
    glade_columns,
    transform_chunk,
)
from scripts.download_glade import format_vizier_row_to_glade_line


def _make_sample_df(rows):
    base = {col: np.nan for col in glade_columns}
    records = []
    for row in rows:
        rec = dict(base)
        rec.update(row)
        records.append(rec)
    return pd.DataFrame(records)


class TestIngestGlade(unittest.TestCase):
    def test_clean_chunk_filters_quasars(self):
        df = _make_sample_df(
            [
                {"object_type": "G", "RA": 10.0, "dec": 20.0},
                {"object_type": "Q", "RA": 15.0, "dec": -10.0},
                {"object_type": "G", "RA": 30.0, "dec": 5.0},
            ]
        )
        cleaned = clean_chunk(df)
        self.assertEqual(len(cleaned), 2)
        self.assertTrue((cleaned["object_type"] == "G").all())

    def test_transform_chunk_computes_properties_and_filters_distance(self):
        df = _make_sample_df(
            [
                # Galaxy with missing d_L but valid positive z_helio, inside 1000 Mpc
                {
                    "object_type": "G",
                    "RA": 197.45,
                    "dec": -23.38,
                    "m_B": 12.5,
                    "M_B": np.nan,
                    "z_helio": 0.02,
                    "d_L": np.nan,
                    "dist_flag": 3,
                    "PGC_no": 46957,
                },
                # Local Group blueshifted galaxy (Andromeda) missing d_L
                {
                    "object_type": "G",
                    "RA": 10.6847,
                    "dec": 41.2687,
                    "m_B": 4.36,
                    "M_B": -21.5,
                    "z_helio": -0.001,
                    "d_L": np.nan,
                    "dist_flag": 2,
                    "GWGC_name": "M31",
                },
                # Distant galaxy (> 1000 Mpc) that must be filtered out
                {
                    "object_type": "G",
                    "RA": 50.0,
                    "dec": 10.0,
                    "m_B": 21.0,
                    "M_B": -20.0,
                    "z_helio": 0.4,
                    "d_L": 2200.0,
                    "dist_flag": 1,
                },
            ]
        )
        out = transform_chunk(clean_chunk(df))
        self.assertEqual(len(out), 2)
        self.assertTrue((out["d_L"] <= 1000.0).all())

        # First galaxy should have computed d_L, reconstructed M_B, luminosity, and redshift_type 's'
        g0 = out.iloc[0]
        self.assertGreater(g0["d_L"], 50.0)
        self.assertLess(g0["d_L"], 150.0)
        self.assertTrue(pd.notna(g0["M_B"]))
        self.assertEqual(g0["b_band_luminosity_missing"], 0)
        self.assertAlmostEqual(
            g0["stellar_mass_proxy_solar"], g0["b_band_luminosity_solar"] * 1.4
        )
        self.assertEqual(g0["redshift_type"], "s")
        self.assertEqual(g0["source_survey"], "HyperLEDA")
        self.assertGreaterEqual(int(g0["healpix_nside64"]), 0)
        self.assertGreaterEqual(int(g0["healpix_nside512"]), 0)

        # Second galaxy should be imputed as M31
        g1 = out.iloc[1]
        self.assertAlmostEqual(g1["d_L"], 0.773)
        self.assertEqual(g1["local_group_imputed"], 1)
        self.assertEqual(g1["imputation_confidence"], "high")
        self.assertTrue(pd.isna(g1["redshift_type"]))

    def test_compute_redshift_type_mapping(self):
        df = pd.DataFrame({"dist_flag": [1, 2, 3, np.nan]})
        res = compute_redshift_type(df)
        self.assertEqual(res["redshift_type"].iloc[0], "p")
        self.assertTrue(pd.isna(res["redshift_type"].iloc[1]))
        self.assertEqual(res["redshift_type"].iloc[2], "s")
        self.assertTrue(pd.isna(res["redshift_type"].iloc[3]))

    def test_format_vizier_row_to_glade_line(self):
        headers = ["GLADE+", "PGC", "GWGC", "Type", "RAJ2000", "DEJ2000", "dL", "f_dL"]
        row = [" 1151", " ", "-", "G", " 48.9754", " +9.1596", " 120.26", "3"]
        line = format_vizier_row_to_glade_line(headers, row)
        self.assertIsNotNone(line)
        parts = line.split(" ")
        self.assertEqual(len(parts), len(glade_columns))
        self.assertEqual(parts[0], "1151")
        self.assertEqual(parts[1], "null")
        self.assertEqual(parts[2], "null")
        self.assertEqual(parts[7], "G")
        self.assertEqual(parts[32], "120.26")
        self.assertEqual(parts[34], "3")


if __name__ == "__main__":
    unittest.main()
