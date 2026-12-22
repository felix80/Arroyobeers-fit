from datetime import date,timedelta
from unittest import TestCase
from .reviewed_power import critical_power,durability_pair

class ReviewedPowerTests(TestCase):
    def sample_tests(self):
        return [{"date":date(2026,1,1)+timedelta(days=i*3),"duration_s":t,
                 "mean_w":220+18000/t,"candidate":"p","discipline":"indoor",
                 "maximal_protocol_completed":True,"sensor_and_conditions_reviewed":True}
                for i,t in enumerate((180,360,600,840))]
    def test_exact_model(self):
        r=critical_power(self.sample_tests(),protocol_reviewed=True)
        self.assertEqual((r["cp_w"],r["w_prime_j"]),(220,18000))
        self.assertEqual(r["status"],"experimental_reviewed_fit")
        self.assertFalse(r["automatic_decision"])
        self.assertFalse(r["ftp_inferred"])
    def test_unreviewed_and_observed_only(self):
        self.assertIsNone(critical_power(self.sample_tests())["cp_w"])
        tests=self.sample_tests(); tests[0]["maximal_protocol_completed"]=False
        self.assertIsNone(critical_power(tests,protocol_reviewed=True)["cp_w"])
    def test_independence(self):
        for field,value in (("date",date(2026,1,4)),("candidate","q"),("discipline","road"),
                            ("duration_s",360),("date",date(2025,1,1)),("mean_w",float("nan"))):
            tests=self.sample_tests();tests[0][field]=value
            with self.subTest(field=field,value=value):
                self.assertIsNone(critical_power(tests,protocol_reviewed=True)["cp_w"])
    def test_unstable(self):
        tests=self.sample_tests();tests[1]["mean_w"]+=25
        self.assertIsNone(critical_power(tests,protocol_reviewed=True)["cp_w"])
    def test_span_and_number(self):
        tests=self.sample_tests()
        self.assertIsNone(critical_power(tests[:2],protocol_reviewed=True)["cp_w"])
        for i,t in enumerate((180,240,300,390)):
            tests[i].update(duration_s=t,mean_w=220+18000/t)
        self.assertIsNone(critical_power(tests,protocol_reviewed=True)["cp_w"])
    def test_durability(self):
        self.assertEqual(durability_pair(300,270,100,1500,conditions_reviewed=True)["ratio_loss_pct"],10)
        self.assertRaises(ValueError,durability_pair,300,270,1500,100,conditions_reviewed=True)
        self.assertRaises(ValueError,durability_pair,300,270,100,1500)
