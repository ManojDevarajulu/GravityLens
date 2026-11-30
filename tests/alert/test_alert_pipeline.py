"""Alert processing state tests against a real PostgreSQL server (temp tables only)."""

import base64
import io
import json
import os
import sys
import unittest

from astropy.io import fits
from astropy_healpix import HEALPix
import numpy as np

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.alert.kafka_consumer import process_alert_payload
from tests.database.support import add_galaxy, connect_with_temp_schema


def skymap_bytes():
    npix = 12 * 4 ** 2
    prob = np.full(npix, 1e-9)
    prob[0] = 1.0
    cols = [
        fits.Column(name="PROB", format="D", array=prob / prob.sum()),
        fits.Column(name="DISTMU", format="D", array=np.full(npix, 120.0)),
        fits.Column(name="DISTSIGMA", format="D", array=np.full(npix, 20.0)),
        fits.Column(name="DISTNORM", format="D", array=np.full(npix, 1e-4)),
    ]
    hdu = fits.BinTableHDU.from_columns(cols)
    hdu.header["ORDERING"] = "NESTED"
    hdu.header["NSIDE"] = 4
    buf = io.BytesIO()
    fits.HDUList([fits.PrimaryHDU(), hdu]).writeto(buf)
    return buf.getvalue()


def payload(alert_type="INITIAL"):
    event = {
        "significant": True,
        "classification": {"BNS": 0.99},
        "skymap": base64.b64encode(skymap_bytes()).decode(),
    }
    return json.dumps({"superevent_id": "S1", "alert_type": alert_type, "event": event})


class TestAlertPipeline(unittest.TestCase):
    def setUp(self):
        self.conn = connect_with_temp_schema()
        self.addCleanup(self.conn.close)

    def scalar(self, sql):
        with self.conn.cursor() as cur:
            cur.execute(sql)
            return cur.fetchone()[0]

    def add_matching_galaxy(self):
        # First NSIDE=512 child of the high-probability NSIDE=4 pixel.
        pixel = int(HEALPix(nside=512, order="ring").nested_to_ring(np.array([0]))[0])
        add_galaxy(self.conn, 1, pixel, 120.0, 1e10)

    def test_event_records_credible_level_and_matched_count(self):
        self.add_matching_galaxy()
        process_alert_payload(self.conn, payload())
        self.assertEqual(self.scalar("SELECT pipeline_status FROM event"), "complete")
        self.assertEqual(self.scalar("SELECT candidates_matched FROM event"), 1)
        self.assertAlmostEqual(self.scalar("SELECT credible_level_used FROM event"), 0.99)

    def test_replayed_alert_does_not_revive_retracted_event(self):
        self.add_matching_galaxy()
        process_alert_payload(self.conn, payload())
        process_alert_payload(self.conn, payload("RETRACTION"))
        result = process_alert_payload(self.conn, payload("UPDATE"))
        self.assertEqual(result["status"], "retracted")
        self.assertEqual(self.scalar("SELECT pipeline_status FROM event"), "retracted")

    def test_processing_error_marks_event_failed_and_leaves_connection_usable(self):
        # A galaxy table without an expected column forces the crossmatch query to fail.
        with self.conn.cursor() as cur:
            cur.execute("ALTER TABLE pg_temp.galaxy DROP COLUMN completeness_fraction;")
        self.conn.commit()
        with self.assertRaises(Exception):
            process_alert_payload(self.conn, payload())
        self.assertEqual(self.scalar("SELECT pipeline_status FROM event"), "failed")


if __name__ == "__main__":
    unittest.main()
