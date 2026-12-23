from datetime import date
import unittest
from .periodization import progression_cap, event_cap_hint, observed_closed_weeks, distribution

TODAY=date(2026,12,28)

class PlanningPolicyTests(unittest.TestCase):
    def fixtures(self):
        base={"status":"draft_for_human_review","season":{"weeks":[{"focus":"aerobic_foundation_review"}]},
              "closed_calendar_weeks":[{"verified":True},{"verified":True}],"budget":{"cap_minutes":150}}
        adherence={"planned_sessions":2,"outcome_counts":{"completed":2},"unplanned_or_unlinked_activities":0,
                   "session_outcomes":[{"rescheduled":False,"linked_observed_seconds":4200,"planned_minutes":60}]*2}
        recovery={"symptoms":"none","wellbeing":{"sleep":4,"legs":4,"stress":4,"motivation":4}}
        planning={"events":[],"existing_sessions":[]}
        return base,adherence,recovery,planning

    def test_progression_bounded_by_real_duration_native_budget_and_prior(self):
        args=self.fixtures()
        self.assertEqual(progression_cap(120,140,*args,TODAY),132)
        self.assertEqual(progression_cap(120,122,*args,TODAY),122)
        args[0]["budget"]["cap_minutes"]=125
        self.assertEqual(progression_cap(120,140,*args,TODAY),125)
        self.assertIsNone(progression_cap(120,120,*args,TODAY))

    def test_progression_fails_closed(self):
        from copy import deepcopy
        for index,key,value in [(0,"status","blocked"),(0,"closed_calendar_weeks",[{"verified":True}]),
                                (1,"unplanned_or_unlinked_activities",1),(2,"symptoms","unknown"),
                                (2,"wellbeing",{"sleep":4,"legs":3,"stress":4,"motivation":4}),
                                (3,"existing_sessions",[{}]),(3,"events",[{"date":"2027-01-03"}])]:
            args=list(deepcopy(self.fixtures()));args[index][key]=value
            self.assertIsNone(progression_cap(120,140,*args,TODAY),(index,key))
        args=self.fixtures()
        args[1]["session_outcomes"][0]["linked_observed_seconds"]=3599
        self.assertIsNone(progression_cap(120,140,*args,TODAY))

    def test_closed_weeks_and_event_hint_exclude_open_week(self):
        observations=[{"date":"2026-12-14","duration_s":12000},{"date":"2026-12-21","duration_s":18000},
                      {"date":"2026-12-28","duration_s":36000}]
        self.assertEqual([w["minutes"] for w in observed_closed_weeks(TODAY,observations)],[200,300])
        context={"focus":"taper_review","races":[]}
        self.assertEqual(event_cap_hint(TODAY,observations,{"weekly_minutes":180},context),
                         {"observed_reference_minutes":180,"suggested_total_cap_minutes":135})
        context["races"]=[{}]
        self.assertIsNone(event_cap_hint(TODAY,observations,{"weekly_minutes":180},context)["suggested_total_cap_minutes"])

    def test_distribution_never_labels_existing_or_race_as_intensity(self):
        rows=[{"minutes":40,"steps":[{"intensity":"interval","seconds":300},{"intensity":"recovery","seconds":600},
                                     {"intensity":"active","seconds":1500}]}]
        out=distribution(rows,{"cap_minutes":150,"existing_minutes":30,"race_minutes":60})
        self.assertEqual(out["committed_seconds"],130*60)
        self.assertEqual(out["unused_minutes"],20)
        self.assertEqual(out["unclassified_committed_seconds"],90*60)
        self.assertFalse(out["physiological_zone_distribution"])
