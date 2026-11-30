"""Unit tests for unified IGWN JSON and VOEvent XML alert parsing."""

import base64
import json
import os
import sys
import unittest

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..")))

from src.alert.voevent_parser import parse_alert


class TestVOEventParser(unittest.TestCase):
    def test_parse_igwn_json_with_embedded_skymap(self):
        fake_fits = b"SIMPLE  =                    T"
        payload = json.dumps(
            {
                "superevent_id": "S230529ay",
                "alert_type": "INITIAL",
                "time_created": "2023-05-29T18:15:00Z",
                "event": {
                    "significant": True,
                    "classification": {
                        "BNS": 0.62,
                        "NSBH": 0.31,
                        "BBH": 0.02,
                        "Terrestrial": 0.05,
                    },
                    "skymap": base64.b64encode(fake_fits).decode("ascii"),
                },
            }
        )
        alert = parse_alert(payload)
        self.assertEqual(alert.event_id, "S230529ay")
        self.assertEqual(alert.source_format, "igwn_json")
        self.assertAlmostEqual(alert.p_bns, 0.62)
        self.assertAlmostEqual(alert.p_nsbh, 0.31)
        self.assertEqual(alert.skymap_bytes, fake_fits)
        self.assertTrue(alert.should_process())
        self.assertFalse(alert.is_retraction)

    def test_parse_legacy_voevent_xml_and_retraction(self):
        xml = """<?xml version="1.0" encoding="UTF-8"?>
        <voe:VOEvent xmlns:voe="http://www.ivoa.net/xml/VOEvent/v2.0" ivorn="ivo://gwnet/LVC#S190425z-1-Initial">
          <Who><Date>2019-04-25T08:18:26</Date></Who>
          <What>
            <Param name="GraceID" value="S190425z"/>
            <Param name="AlertType" value="Initial"/>
            <Param name="Significant" value="1"/>
            <Param name="BNS" value="0.99"/>
            <Param name="NSBH" value="0.00"/>
            <Param name="BBH" value="0.00"/>
            <Param name="Terrestrial" value="0.01"/>
            <Param name="skymap_fits" value="https://gracedb.ligo.org/api/superevents/S190425z/files/bayestar.fits.gz"/>
          </What>
        </voe:VOEvent>
        """
        alert = parse_alert(xml)
        self.assertEqual(alert.event_id, "S190425z")
        self.assertEqual(alert.source_format, "voevent_xml")
        self.assertAlmostEqual(alert.p_bns, 0.99)
        self.assertTrue(alert.should_process())
        self.assertIn("bayestar.fits.gz", alert.skymap_url)

        retraction_payload = json.dumps(
            {
                "superevent_id": "S230529ay",
                "alert_type": "RETRACTION",
                "time_created": "2023-05-29T19:00:00Z",
            }
        )
        retracted = parse_alert(retraction_payload)
        self.assertTrue(retracted.is_retraction)
        self.assertFalse(retracted.should_process())

    def test_only_events_with_a_neutron_star_probability_are_processed(self):
        def processed(**classification):
            return parse_alert(
                {"superevent_id": "S1", "alert_type": "INITIAL", "event": {"classification": classification}}
            ).should_process()

        self.assertFalse(processed(BBH=0.99))
        self.assertFalse(processed(BBH=0.97, BNS=0.02, NSBH=0.01))
        self.assertTrue(processed(NSBH=0.62, Terrestrial=0.38))
        self.assertTrue(processed(BNS=0.05, BBH=0.95))


if __name__ == "__main__":
    unittest.main()
