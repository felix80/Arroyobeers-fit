from datetime import date
from django.test import SimpleTestCase
from .season_week import roadmap, interval_slot
from .structured import options,structure


class SeasonTests(SimpleTestCase):
    today=date(2026,12,22)
    race=dict(priority="B",discipline="mtb",date="2027-01-24",distance_km=60,elevation_m=1000)

    def test_calendar(self):
        plan=roadmap(self.today,[self.race])
        self.assertEqual([w["tag"] for w in plan],["specific","specific","before","race","return","base"])
        self.assertIn("MTB en subida",plan[0]["label"])
        self.assertIn("prioridad B",plan[0]["label"])
        self.assertEqual(plan[0]["start"],"2026-12-28")
        self.assertIn("Fondo",roadmap(self.today,[dict(self.race,discipline="road",distance_km=150)])[0]["label"])

    def test_week(self):
        rows=[dict(date=d,minutes=m) for d,m in zip(["2026-12-28","2026-12-30","2027-01-02","2027-01-03"],[55,55,93,90])]
        self.assertEqual(interval_slot(rows),rows[0])
        snap=dict(profile=dict(has_power=True,has_trainer=True,ftp=238,weekly_hours=7),
                  ftp_history=[],hr_history=[],competitions=[self.race])
        basis=dict(focus="aerobic_foundation_review",budget=dict(cap_minutes=293,baseline_minutes=293))
        result=structure(snap,self.today,dict(structure=dict(mode="power",kind="easy",confirmed=True)),basis,rows)
        self.assertEqual([w["minutes"] for w in result],[55,55,93,45])
        self.assertEqual([w["steps"][1]["high"] for w in result],[143,155,155,131])
        self.assertIn("tracción",result[2]["description"])
        self.assertIn("45 min",basis["explanation"])
        for w in result:self.assertEqual(sum(s["seconds"] for s in w["steps"]),60*w["minutes"])

    def test_beginner(self):
        snap=dict(profile=dict(has_power=True,experience="beginner"),ftp_history=[dict(date=str(self.today),watts=238)],hr_history=[])
        self.assertEqual(set(options(snap,self.today)["choices"]),{"easy","deload"})
