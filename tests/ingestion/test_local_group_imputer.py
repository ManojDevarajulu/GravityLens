import unittest
import os
import sys

# Ensure the project root is in the path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..')))

from src.ingestion.local_group_imputer import impute_local_group, normalize_name, galaxy_registry

class TestLocalGroupImputer(unittest.TestCase):
    
    def test_exact_match(self):
        """
        Named galaxy with exact match returns correct distance and imputation_confidence of high.
        
        Logic Verified:
        - Exact matches against canonical names or registered aliases should bypass normalization and
          return the ground truth catalog distance.
        - The flag 'local_group_imputed' must equal 1 (indicating the distance was overwritten).
        - The 'imputation_confidence' must return 'high' because we found a direct named record.
        - The 'matched_galaxy_name' must return the correct canonical name of the parent system.
        """
        # Test Case A: Andromeda Galaxy via its common catalog abbreviation "m31"
        res_m31 = impute_local_group("m31")
        self.assertEqual(res_m31["distance_mpc"], 0.773)  # Ground truth M31 distance is 0.773 Mpc
        self.assertEqual(res_m31["imputation_confidence"], "high")
        self.assertEqual(res_m31["local_group_imputed"], 1)
        self.assertEqual(res_m31["matched_galaxy_name"], "M31")
        
        # Test Case B: Large Magellanic Cloud via its standard "lmc" abbreviation
        res_lmc = impute_local_group("lmc")
        self.assertEqual(res_lmc["distance_mpc"], 0.050)  # LMC is very close, at 50 kpc (0.05 Mpc)
        self.assertEqual(res_lmc["imputation_confidence"], "high")
        
        # Test Case C: Centaurus A via its NGC catalog designation "NGC5128"
        res_cena = impute_local_group("NGC5128")
        self.assertEqual(res_cena["distance_mpc"], 3.800)  # Cen A is located at 3.8 Mpc
        self.assertEqual(res_cena["imputation_confidence"], "high")

    def test_normalization(self):
        """
        Named galaxy with leading zero or whitespace variation returns correct distance after normalization.
        
        Logic Verified:
        - Raw catalogs often contain naming variations like 'NGC 224' (with spaces) or 'NGC0224' (with leading zeros).
        - The imputer must normalize these variations so that they successfully match the catalog registry.
        - Standard catalog prefixes like 'Messier' should be normalized to 'm'.
        - Success is defined as resolving the correct catalog object despite varying prefix casing and formatting.
        """
        # 1. Verify leading zero and case variation (NGC 0224 is NGC 224, which is M31)
        res_zero = impute_local_group("NGC0224")
        self.assertEqual(res_zero["distance_mpc"], 0.773)
        self.assertEqual(res_zero["imputation_confidence"], "high")
        
        # 2. Verify whitespace and hyphens normalization (e.g. "m - 31" -> "m31")
        res_space = impute_local_group("m - 31")
        self.assertEqual(res_space["distance_mpc"], 0.773)
        self.assertEqual(res_space["imputation_confidence"], "high")
        
        # 3. Verify prefix alias normalization (e.g. "Messier 31" -> "m31")
        res_messier = impute_local_group("Messier 31")
        self.assertEqual(res_messier["distance_mpc"], 0.773)
        self.assertEqual(res_messier["imputation_confidence"], "high")
        
        # 4. Verify stripping of multiple leading zeros on numeric catalog designations (e.g. "ngc0055" -> "ngc55")
        res_ngc55 = impute_local_group("ngc0055")
        self.assertEqual(res_ngc55["distance_mpc"], 2.11)
        self.assertEqual(res_ngc55["imputation_confidence"], "high")

    def test_fallback(self):
        """
        Unnamed or distant local volume galaxies trigger appropriate fallback logic.
        
        Logic Verified:
        - When a galaxy cannot be matched by name:
          a) If it is located within a 2.0-degree radius of a registered local galaxy,
             impute it to that parent system's distance (Medium Confidence proximity matching).
          b) If it is outside this threshold, assign a 1.0 Mpc boundary fallback distance
             (Low Confidence fallback matching for untracked local dwarf galaxies).
        """
        # 1. Verify unknown name fallback without coordinates:
        # Should return default distance of 1.0 Mpc with 'low' confidence
        res_fallback = impute_local_group("super_nova_galaxy_12345")
        self.assertEqual(res_fallback["distance_mpc"], 1.0)
        self.assertEqual(res_fallback["imputation_confidence"], "low")
        self.assertEqual(res_fallback["local_group_imputed"], 1)
        self.assertIsNone(res_fallback["matched_galaxy_name"])
        
        # 2. Verify coordinate proximity match:
        # Input name 'unknown_name' (no name match), but set coordinates close to M31 (RA 10.684708, Dec 41.268750).
        # Proximity point is (RA 10.6847, Dec 41.1687) which is 0.1 degrees away (well within the 2.0 degree threshold).
        res_proximity = impute_local_group("unknown_name", ra=10.6847, dec=41.1687)
        self.assertEqual(res_proximity["distance_mpc"], 0.773)
        self.assertEqual(res_proximity["imputation_confidence"], "medium")
        self.assertEqual(res_proximity["matched_galaxy_name"], "M31")


if __name__ == '__main__':
    unittest.main()
