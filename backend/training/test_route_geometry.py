"""Pure geometry and calculation tests independent of Django."""
import unittest
from cycling_competition.route import describe,RouteError
from cycling_competition.scenario import calculate

def pt(lat,lon=0,h=None):
    return f'<trkpt lat="{lat}" lon="{lon}">'+(f'<ele>{h}</ele>' if h is not None else '')+'</trkpt>'

def track(*segments):
    return ("<gpx><trk>"+"".join("<trkseg>"+s+"</trkseg>" for s in segments)+"</trk></gpx>").encode()

class RouteTests(unittest.TestCase):
    def test_no_bridge_between_segments(self):
        r=describe(track(pt(42,h=100)+pt(42.001,h=120),pt(43,h=200)+pt(43.001,h=190)))
        self.assertAlmostEqual(r["horizontal_distance_km"],.222,places=3)
        self.assertEqual(r["grade_assessed_m"],200)
        self.assertEqual(len(r["profile_runs"]),2)
        self.assertEqual(len(r["sections"]),2)
        self.assertEqual(r["raw_elevation_gain_m"],20)
        self.assertEqual(r["raw_elevation_loss_m"],10)
    def test_grade_coverage_and_sparse_points(self):
        r=describe(track(pt(42,h=100)+pt(42.001,h=120)+pt(42.002,h=140)+pt(42.006,h=180)))
        self.assertEqual(r["grade_assessed_m"],200)
        self.assertEqual(r["grade_distance_m"]["steep_up"],200)
        self.assertEqual(r["sparse_legs"],1)
        self.assertGreater(r["grade_unknown_m"],400)
    def test_missing_and_duplicate_elevation(self):
        r=describe(track(pt(42,h=100)+pt(42,h=150)+pt(42.001,h=120)+pt(42.002,h=None)))
        self.assertEqual(r["grade_assessed_m"],0)
        self.assertEqual(r["duplicate_location_legs"],1)
        self.assertIsNone(r["raw_elevation_gain_m"])
    def test_reject_unsafe_xml_and_bad_geometry(self):
        for raw in (b'<!DOCTYPE gpx [<!ENTITY x "x">]><gpx/>',track(pt("nan")+pt(42)),
                    track(pt(42)+pt(42)),b"<gpx><trk/><trk/></gpx>",
                    track(pt(0)+pt(60))):
            with self.assertRaises(RouteError):describe(raw)
    def test_terrain_calculation_uses_unknown_distance(self):
        r=describe(track(pt(42,h=100)+pt(42.001,h=120)+pt(42.002,h=140)+pt(42.006,h=180)))
        values={"speed_kmh":15,"stop_minutes":0,"food_items":None,"start_bottles":None,"refill_stops":None,
                "terrain_speeds":{"up":10,"level":20,"down":25}}
        out=calculate(r["horizontal_distance_km"],values,route=r)
        self.assertEqual(out["terrain_components"]["up"]["distance_km"],.2)
        self.assertGreater(out["terrain_components"]["unknown"]["distance_km"],.4)
        self.assertEqual(out["terrain_components"]["unknown"]["assumed_speed_kmh"],15)
        with self.assertRaises(RouteError):calculate(70,values)
    def test_arithmetic_and_invalid(self):
        values={"speed_kmh":20,"stop_minutes":10,"food_items":None,"start_bottles":None,"refill_stops":0}
        r=calculate(70,values)
        self.assertEqual(r["calendar_minutes"],220)
        self.assertFalse(r["fueling_prescribed"])
        for bad in (0,float("nan"),True,101):
            with self.assertRaises(RouteError):calculate(70,{**values,"speed_kmh":bad})
        with self.assertRaises(RouteError):calculate(1000,{**values,"speed_kmh":1})
