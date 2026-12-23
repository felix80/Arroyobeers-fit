from datetime import date
import unittest
from cycling_engine import InputError
from cycling_library.modalities import (native_discipline,venue_map,venue,
    preferred_families,fragmented_intervals,course_focus,context_cues,declared_focus)

class ModalitiesTests(unittest.TestCase):
    def test_preserve_legacy_and_explicit_subtypes(self):
        for stored,native in (("mtb","mtb_other"),("mtb_xco","mtb_xco"),
                ("mtb_marathon","mtb_marathon"),("gran_fondo","road"),("indoor","indoor")):
            self.assertEqual(native_discipline(stored),native)
        for invalid in ("xco","unknown",None,[]):
            with self.assertRaises(InputError):native_discipline(invalid)

    def test_venues_are_declared_not_inferred(self):
        monday=date(2026,12,28)
        self.assertEqual(venue({"has_trainer":True},monday),"unknown")
        p={"has_trainer":True,"rest_days":[3],"training_venues":{"0":"indoor","5":"outdoor"}}
        self.assertEqual(venue(p,monday),"indoor")
        for invalid in (dict(p,has_trainer=False),dict(p,rest_days=[0]),
                        dict(p,training_venues={"7":"indoor"}),dict(p,training_venues={"0":[]}),
                        dict(p,training_venues=["indoor"])):
            with self.assertRaises(InputError):venue_map(invalid)
        self.assertEqual(venue_map({"training_venues":None}),{})
        self.assertEqual(declared_focus({"preferred_discipline":"gran_fondo"},None),("gran_fondo","profile"))
        self.assertEqual(declared_focus({"preferred_discipline":"gran_fondo"},{"discipline":"mtb_xco"}),("mtb_xco","competition"))

    def test_differentiated_policy_no_auto_load(self):
        self.assertEqual(preferred_families("mtb_xco","specificity_review")[0],"vo2")
        self.assertEqual(preferred_families("mtb_marathon","specificity_review")[0],"sweet_spot")
        self.assertEqual(preferred_families("gran_fondo","specificity_review")[0],"tempo")
        self.assertEqual(preferred_families("road","specificity_review")[0],"threshold")
        for disc in ("mtb_xco","mtb_marathon","road","gran_fondo"):
            self.assertEqual(fragmented_intervals(disc,"aerobic_foundation_review",True,"indoor","tempo"),disc=="mtb_xco")
        self.assertIn("XCO",course_focus({"discipline":"mtb_xco"})[0])
        self.assertIn("XCM",course_focus({"discipline":"mtb_marathon"})[0])
        self.assertIn("Gran fondo",course_focus({"discipline":"gran_fondo"})[0])

    def test_guidance_does_not_infer_calibration(self):
        self.assertIn("no sustituye",context_cues("mtb_xco","indoor","power",False,"easy",True))
        self.assertIn("techo",context_cues("road","outdoor","hr",False,"easy",False))
        self.assertIn("frases completas",context_cues(None,"unknown","open",False,"easy",False))
        self.assertIn("muy fácil",context_cues(None,"unknown","open",True,"easy",False))
