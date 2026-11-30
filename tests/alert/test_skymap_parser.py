"""Unit tests for NUNIQ MOC and flat HEALPix FITS sky map parsing."""

import os
import sys
import unittest

from astropy.io import fits
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.alert.skymap_parser import decode_nuniq, parse_skymap_hdul


def _build_synthetic_moc_hdul() -> fits.HDUList:
    # Order 4 -> NSIDE=16 -> 3072 pixels
    order = 4
    npix = 12 * (16 ** 2)
    uniq = 4 * (4 ** order) + np.arange(npix, dtype=np.int64)
    pixel_area_sr = (4.0 * np.pi) / npix
    prob_density = np.full(npix, 1e-6, dtype=np.float64)
    # Concentrate 99.9% probability mass into 4 pixels
    prob_density[:4] = 0.249 / pixel_area_sr

    dist_mu = np.full(npix, 120.0, dtype=np.float64)
    dist_sigma = np.full(npix, 25.0, dtype=np.float64)
    dist_norm = np.full(npix, 1.0 / (120.0 ** 2), dtype=np.float64)

    cols = [
        fits.Column(name="UNIQ", format="K", array=uniq),
        fits.Column(name="PROBDENSITY", format="D", array=prob_density),
        fits.Column(name="DISTMU", format="D", array=dist_mu),
        fits.Column(name="DISTSIGMA", format="D", array=dist_sigma),
        fits.Column(name="DISTNORM", format="D", array=dist_norm),
    ]
    hdu = fits.BinTableHDU.from_columns(cols)
    hdu.header["ORDERING"] = "NUNIQ"
    return fits.HDUList([fits.PrimaryHDU(), hdu])


def _build_synthetic_flat_nested_hdul(nside: int = 64) -> fits.HDUList:
    npix = 12 * (nside ** 2)
    prob = np.full(npix, 1e-8, dtype=np.float64)
    prob[:10] = 0.099
    prob /= prob.sum()
    cols = [
        fits.Column(name="PROB", format="D", array=prob),
        fits.Column(name="DISTMU", format="D", array=np.full(npix, 180.0)),
        fits.Column(name="DISTSIGMA", format="D", array=np.full(npix, 35.0)),
        fits.Column(name="DISTNORM", format="D", array=np.full(npix, 1e-4)),
    ]
    hdu = fits.BinTableHDU.from_columns(cols)
    hdu.header["ORDERING"] = "NESTED"
    hdu.header["NSIDE"] = nside
    return fits.HDUList([fits.PrimaryHDU(), hdu])


class TestSkyMapParser(unittest.TestCase):
    def test_decode_nuniq(self):
        # order=4, ipix_nest=256 -> UNIQ = 4*(4^4) + 256 = 1280
        order, nside, ipix = decode_nuniq(np.array([1280]))
        self.assertEqual(int(order[0]), 4)
        self.assertEqual(int(nside[0]), 16)
        self.assertEqual(int(ipix[0]), 256)

    def test_parse_moc_nuniq_skymap(self):
        hdul = _build_synthetic_moc_hdul()
        parsed = parse_skymap_hdul(hdul)
        self.assertEqual(parsed.ordering, "NUNIQ")
        self.assertAlmostEqual(parsed.distance_mode_mpc, 120.0)
        self.assertAlmostEqual(parsed.distance_sigma_mpc, 25.0)
        self.assertGreater(parsed.localization_area_a95_deg2, 0.0)
        # 4 order-4 pixels -> 4 * (512/16)^2 = 4 * 1024 = 4096 NSIDE=512 pixels
        self.assertEqual(len(parsed.pixels_df), 4096)
        self.assertAlmostEqual(parsed.pixels_df["gw_pixel_probability"].sum(), 0.996, delta=0.01)

    def test_parse_flat_nested_skymap_upsamples_to_512(self):
        hdul = _build_synthetic_flat_nested_hdul(nside=64)
        parsed = parse_skymap_hdul(hdul)
        self.assertEqual(parsed.skymap_nside, 64)
        # 10 NSIDE=64 pixels -> 10 * 64 = 640 NSIDE=512 pixels
        self.assertEqual(len(parsed.pixels_df), 640)
        self.assertGreater(parsed.pixels_df["gw_pixel_probability"].sum(), 0.98)

    def test_skymap_without_distance_columns_is_rejected(self):
        full = _build_synthetic_flat_nested_hdul(nside=64)
        flat = fits.BinTableHDU.from_columns([full[1].columns["PROB"]])
        flat.header["ORDERING"] = "NESTED"
        flat.header["NSIDE"] = 64
        with self.assertRaisesRegex(ValueError, "DISTMU"):
            parse_skymap_hdul(fits.HDUList([fits.PrimaryHDU(), flat]))


if __name__ == "__main__":
    unittest.main()
