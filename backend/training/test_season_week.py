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
        self.assertEqual(set(options(snap,self.today)["choices"]),{"easy","deload","cadence","durability","simulation","evaluation"})

    def test_projection(self):
        from .season_week import season_projection
        event=dict(self.race,id="1",discipline="mtb_other",priority="A",date="2027-03-14")
        planning=dict(events=[event],availability=dict(weekly_minutes=420,daily_minutes=dict(mon=60,thu=0,sat=180,sun=240)))
        observations=[dict(date=f"2026-12-{day:02d}",duration_s=3600) for day in (7,8,14,15)]
        plan=season_projection(self.today,[event],planning,observations,{date(2027,1,5)})
        self.assertEqual(len(plan),12)
        self.assertIn("120 min",plan[0]["detail"])
        self.assertNotIn("Ju",plan[0]["detail"])
        self.assertIn("calendario",plan[1]["detail"])
        self.assertEqual([r["tag"] for r in plan[-4:]],["taper","before","race","return"])
        self.assertNotIn("en total",plan[-1]["detail"])
        self.assertIn("disponibilidad",season_projection(self.today,[event],planning,[],set())[0]["detail"])

    def test_specific_templates_change_interval_shape_not_dose(self):
        rows=[dict(date=d,minutes=m) for d,m in zip(
            ["2026-12-28","2026-12-30","2027-01-02","2027-01-03"],[55,55,93,90])]
        profile=dict(has_power=True,has_hr=True,has_trainer=True,experience="advanced",
                     weekly_hours=7,training_venues={"2":"indoor","5":"outdoor"})
        wb={k:4 for k in ("sleep","legs","motivation","stress")}
        snap=dict(profile=profile,wellbeing=wb,ftp_history=[dict(date=str(self.today),watts=238)],
                  hr_history=[dict(date=str(self.today),vt1_bpm=139,vt2_bpm=153)],competitions=[])
        review=dict(action="preview_draft",structure=dict(mode="power",kind="tempo",confirmed=True))
        results={}
        for disc in ("mtb_xco","mtb_marathon","road","gran_fondo"):
            snap["competitions"]=[dict(self.race,discipline=disc)]
            basis=dict(focus="specificity_review",budget=dict(cap_minutes=293,existing_minutes=0))
            out=structure(snap,self.today,review,basis,rows)
            self.assertEqual(basis["modality"]["discipline"],disc)
            self.assertEqual(sum(r["minutes"] for r in out),248)
            self.assertEqual([r["date"] for r in out if r["title"]=="Tempo"],["2026-12-30"])
            dose=basis["interval_dose"]
            self.assertIn("Rodillo declarado",out[1]["description"])
            self.assertEqual(sum(s["seconds"] for s in out[1]["steps"]),55*60)
            results[disc]=dose
        self.assertLess(results["mtb_xco"]["work_seconds"],results["mtb_marathon"]["work_seconds"])
        self.assertEqual(results["mtb_xco"]["interval_seconds"],results["mtb_marathon"]["interval_seconds"])
        for mode in ("hr","open"):
            basis=dict(focus="specificity_review",budget=dict(cap_minutes=293,existing_minutes=0))
            out=structure(snap,self.today,dict(action="preview_draft",structure=dict(mode=mode,kind="easy",confirmed=True)),basis,rows)
            for item in out:
                self.assertIn("techo" if mode=="hr" else "Sensaciones",item["description"])
                self.assertEqual(item["steps"][1]["target"],"heart_rate" if mode=="hr" else "open")
                if mode=="hr":self.assertEqual(item["steps"][1]["high"],138)
