"""Experimental work-time model for explicitly reviewed independent tests.

All limits are engineering acceptance guards. Outputs never change athlete
references, training load, or prescriptions.
"""
from datetime import date
from math import fsum, isfinite


def _fit(points, *, work):
    x = [t if work else 1/t for t,p in points]
    y = [t*p if work else p for t,p in points]
    mx,my = fsum(x)/len(x),fsum(y)/len(y)
    denominator = fsum((v-mx)**2 for v in x)
    if denominator <= 0:
        raise ValueError("identical durations")
    slope=fsum((a-mx)*(b-my) for a,b in zip(x,y))/denominator
    intercept=my-slope*mx
    return (slope,intercept) if work else (intercept,slope)


def critical_power(tests, *, protocol_reviewed=False):
    """Tests have already passed archive retrieval and owner-scoping checks."""
    result={"status":"insufficient_reviewed_evidence","cp_w":None,"w_prime_j":None,
            "sensitivity":None,"test_count":len(tests),"automatic_decision":False,
            "ftp_inferred":False,"physiological_validation":False,
            "sample_source_confirmed":False,"historical_calibration_confirmed":False}
    def blocked(reason):
        return dict(result,reason=reason)
    if protocol_reviewed is not True:
        return blocked("protocol_not_reviewed")
    if not 3<=len(tests)<=5:
        return blocked("requires_three_to_five_independent_tests")
    dates=set(); groups=set(); points=[]
    for test in tests:
        if test.get("maximal_protocol_completed") is not True or test.get("sensor_and_conditions_reviewed") is not True:
            return blocked("test_not_reviewed")
        day=test.get("date"); t=test.get("duration_s"); p=test.get("mean_w")
        candidate=test.get("candidate"); discipline=test.get("discipline")
        if (type(day) is not date or type(t) is not int or not 120<=t<=900
                or type(p) not in (int,float) or not isfinite(p) or not 0<p<=2500
                or not isinstance(candidate,str) or not candidate
                or discipline not in ("indoor","road","mtb_other","gravel","other")):
            return blocked("invalid_test")
        dates.add(day); groups.add((candidate,discipline)); points.append((t,p))
    if len(dates)!=len(tests):
        return blocked("different_test_days_required")
    if (max(dates)-min(dates)).days>30:
        return blocked("test_dates_too_far_apart")
    if len(groups)!=1:
        return blocked("mixed_candidate_or_discipline")
    durations={t for t,p in points}
    if len(durations)!=len(tests) or max(durations)-min(durations)<300:
        return blocked("duration_spread_insufficient")
    points.sort()
    if any(b[1]>=a[1] for a,b in zip(points,points[1:])):
        return blocked("nondecreasing_power_with_duration")
    cp,wp=_fit(points,work=True)
    alt=_fit(points,work=False)
    variants=[(cp,wp),alt]+[_fit(points[:i]+points[i+1:],work=True) for i in range(len(points))]
    if any(not (0<c<min(p for t,p in points) and w>0 and isfinite(c) and isfinite(w)) for c,w in variants):
        return blocked("nonphysical_or_unstable_fit")
    error=max(abs(cp+wp/t-p)/p for t,p in points)
    cp_sensitivity=max(abs(c-cp)/cp for c,w in variants)
    wp_sensitivity=max(abs(w-wp)/wp for c,w in variants)
    if error>.05 or cp_sensitivity>.05 or wp_sensitivity>.20:
        return blocked("fit_sensitivity_or_error_exceeds_guard")
    return dict(result,status="experimental_reviewed_fit",cp_w=round(cp,2),w_prime_j=round(wp,2),
                sensitivity={"cp_range_w":[round(min(c for c,w in variants),2),round(max(c for c,w in variants),2)],
                             "w_prime_range_j":[round(min(w for c,w in variants),2),round(max(w for c,w in variants),2)],
                             "max_relative_residual_pct":round(error*100,2),
                             "not_confidence_interval":True},
                model="linear_work_time",reason=None)


def durability_pair(early_w,late_w,early_prior_kj,late_prior_kj,*,conditions_reviewed=False):
    if conditions_reviewed is not True:
        raise ValueError("conditions not reviewed")
    values=(early_w,late_w,early_prior_kj,late_prior_kj)
    if any(type(x) not in (int,float) or not isfinite(x) for x in values):
        raise ValueError("invalid values")
    if min(early_w,late_w)<=0 or not 0<=early_prior_kj<late_prior_kj:
        raise ValueError("invalid windows")
    return {"early_w":round(early_w,2),"late_w":round(late_w,2),
            "early_prior_core_kj":round(early_prior_kj,2),"late_prior_core_kj":round(late_prior_kj,2),
            "ratio_loss_pct":round(100*(1-late_w/early_w),2),
            "prior_work_is_observed_core_only":True,"physiological_validation":False,
            "automatic_decision":False}
