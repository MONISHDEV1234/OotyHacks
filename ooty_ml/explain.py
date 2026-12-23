"""Plain-language "why" for every prediction (step 4 of the tree + loop design).

Two columns are added to predict's output:
  * decision_path — the steps the file went through, e.g. "noise filter: pass > group: Mammalia (0.91) >
                    open-set: pass > known".
  * why           — one or two sentences a field biologist can read.
Both are built only from values already in the row and the model's own thresholds, so they always describe
the decision that was actually taken (checked by `check_explanations`).
"""

from __future__ import annotations

import math
from typing import Any

import pandas as pd

from ooty_ml.taxonomy_table import clean

SPEAK = {"Amphibia": "frog or toad", "Aves": "bird", "Insecta": "insect", "Mammalia": "mammal", "Squamata": "reptile"}


def _num(v: Any) -> float | None:
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return None if math.isnan(f) else f


def _name(sp: str) -> str:
    return sp.replace("_", " ")


def explain_row(r: dict[str, Any], th: dict[str, dict[str, float]]) -> tuple[str, str]:
    mod = r.get("modality", "")
    t = th.get(mod, {})
    bucket, reason = r.get("bucket", ""), r.get("reason", "")
    sp, p = clean(r.get("closest_known")), _num(r.get("calibrated_prob"))
    pn, s = _num(r.get("p_noise")), _num(r.get("openset_score"))
    grp, pg = clean(r.get("group")), _num(r.get("group_prob"))
    gp = clean(r.get("group_perch"))
    perch_top = clean(r.get("perch_top"))
    md = _num(r.get("md_conf"))
    path: list[str] = []
    why: list[str] = []

    # step 1: noise filter
    if mod == "image":
        path.append("animal detector: " + (f"box {md:.2f}" if md and md > 0 else "no animal box"))
    if bucket == "noise" and r.get("reason") == "no_change_in_box":
        path.append(f"scene check: nothing changed in the box ({r.get('scene_change'):.2f} vs neighbouring frames)")
        why.append("Treated as noise: the animal detector's box is weak and nothing in it changed compared with "
                   "the camera's neighbouring frames, so it is scenery (stump, log, grass), not an animal.")
        return " > ".join(path + ["noise"]), " ".join(why)
    if bucket == "noise":
        path.append(f"noise filter: noise ({pn:.2f} >= {t.get('tau_noise', 0):.2f})")
        why.append(f"Treated as noise: the noise filter is {pn:.0%} sure this is not an animal"
                   + (" and the animal detector found no animal." if mod == "image" and not md else "."))
        return " > ".join(path + ["noise"]), " ".join(why)
    path.append(f"noise filter: pass ({pn:.2f})" if pn is not None else "noise filter: pass")

    # step 2: group
    if grp:
        path.append(f"group: {grp} ({pg:.2f})" if pg is not None else f"group: {grp}")
    # step 3: open-set + species checks
    if s is not None:
        tk, tu = t.get("tau_known"), t.get("tau_unknown")
        state = "pass" if tk is not None and s >= tk else ("between thresholds" if tu is not None and s >= tu else "fail")
        path.append(f"open-set: {state}")
    if reason == "confident" or reason == "confirmed_by_other_modality":
        perch_covers = sp not in t.get("perch_uncovered", ())
        if mod == "audio" and perch_top:
            path.append("Perch check: pass" if perch_covers else "Perch check: species not in Perch")
        path.append("known")
        why.append(f"Known species: {_name(sp)} ({p:.0%} probability).")
        if mod == "audio" and perch_covers:
            why.append("It matches our trained examples and Perch's own 15,000-species classifier also hears it.")
        elif mod == "audio":
            why.append("It matches our trained examples (Perch's classifier does not cover this species, so it was not double-checked).")
        else:
            why.append("It is close to our trained examples of this species" + (f"; the animal detector box is {md:.0%} sure." if md else "."))
        if reason == "confirmed_by_other_modality":
            why.append("Confirmed by the other sensor at the same event, which named the same species.")
    elif bucket == "unfamiliar_biological":
        path.append("unfamiliar")
        what = SPEAK.get(grp, "animal")
        if reason == "group_without_known_species":
            why.append(f"Unfamiliar {what}: the group model is {pg:.0%} sure this is a {what}, and no {what}s are in the known list.")
        elif reason == "perch_disagrees":
            why.append(f"Unfamiliar: our closest match is {_name(sp)}, but Perch's own classifier never hears {_name(sp)} here"
                       + (f"; it hears {perch_top} instead." if perch_top else "."))
        elif reason in ("low_classifier_confidence", "specialist_unsure"):
            why.append(f"Unfamiliar: the closest known species, {_name(sp)}, is only {p:.0%} likely, below the {t.get('min_prob', 0):.0%} needed to name it.")
        elif reason == "group_unsure":
            why.append(f"Unfamiliar: the model cannot tell which animal group this is (best guess {what}, {pg:.0%}).")
        elif reason == "looks_like_non_target_species":
            why.append(f"Unfamiliar: it is closer to photos of {clean(r.get('lookalike')) or 'a look-alike species'} (not in our list) than to our {_name(sp)} examples.")
        elif reason == "outside_known_range":
            why.append(f"Unfamiliar: it looks like {_name(sp)}, but {_name(sp)} has no wild record within {_num(r.get('range_km')) or 0:,.0f} km of this place.")
        elif reason == "unusual_habitat":
            why.append(f"Unfamiliar: it looks like {_name(sp)}, but only {_num(r.get('biome_p')) or 0:.1%} of its wild records are in this habitat ({clean(r.get('biome'))}).")
        elif reason == "out_of_season":
            why.append(f"Unfamiliar: {_name(sp)} is almost never recorded in this month ({_num(r.get('season_p')) or 0:.1%} of its records).")
        else:
            why.append(f"Unfamiliar {what}: it does not match any known species closely enough (closest: {_name(sp)}).")
        fam = clean(r.get("family"))
        if fam or clean(r.get("class")):
            why.append("Best placement: " + ", ".join(x for x in (clean(r.get("class")), clean(r.get("order")), fam) if x) + ".")
    elif bucket == "ambiguous":
        path.append("ambiguous")
        if reason == "sound_camera_conflict":
            why.append(f"Ambiguous: this file says {_name(sp)}, but the other sensor at the same event named a different species with more confidence.")
        else:
            why.append(f"Ambiguous: it is between 'known' and 'unfamiliar' (closest: {_name(sp)}, {p:.0%}); a person should check it.")
    else:
        path.append(bucket or "?")

    # notes from the cross-checks
    if mod == "audio" and grp and gp and gp != grp and bucket != "noise":
        why.append(f"Note: our group model says {SPEAK.get(grp, grp)}, Perch says {SPEAK.get(gp, gp)}; the group is uncertain.")
    if clean(r.get("cross_check")) == "sound_and_camera_agree":
        why.append("Sound and camera at this event agree on the species.")
    flags = clean(r.get("ecology_flag")).split(",")
    if "far_from_known_records" in flags:
        why.append(f"Note: {_num(r.get('range_km')) or 0:,.0f} km from the nearest wild record of {_name(sp)}; check the location.")
    if "unusual_habitat" in flags:
        why.append(f"Note: {_name(sp)} is rarely recorded in {clean(r.get('biome')) or 'this habitat'} ({_num(r.get('biome_p')) or 0:.1%} of records).")
    if "unusual_season" in flags:
        why.append(f"Note: {_name(sp)} is rarely recorded in this month here ({_num(r.get('season_p')) or 0:.1%} of records).")
    return " > ".join(path), " ".join(why)


def thresholds_of(m) -> dict[str, dict[str, float]]:
    gi = m.groups.get("image")
    return {
        "audio": {"tau_noise": m.tau_noise_a, "tau_known": m.tau_k_a, "tau_unknown": m.tau_u_a,
                  "min_prob": float(m.groups["audio"].params.get("tau_spec", 0.0)) if m.groups.get("audio") else 0.0,
                  "perch_uncovered": tuple(k for k, v in (m.perch_map or {}).items() if not v)},
        "image": {"tau_noise": m.tau_noise_i, "tau_known": m.tau_k_i, "tau_unknown": m.tau_u_i,
                  "min_prob": float(gi.params.get("tau_spec", 0.0)) if gi is not None and gi.enabled else m.min_prob_i},
    }


def add_explanations(df: pd.DataFrame, m) -> pd.DataFrame:
    if df.empty:
        return df
    th = thresholds_of(m)
    out = [explain_row(r, th) for r in df.to_dict("records")]
    df = df.copy()
    df["decision_path"] = [a for a, _ in out]
    df["why"] = [b for _, b in out]
    return df


def check_explanations(df: pd.DataFrame) -> dict[str, int]:
    """Faithfulness: the explanation's final step and wording must match the bucket of the row."""
    end = {"known": "known", "unfamiliar_biological": "unfamiliar", "noise": "noise", "ambiguous": "ambiguous"}
    lead = {"known": "Known", "unfamiliar_biological": "Unfamiliar", "noise": "Treated as noise", "ambiguous": "Ambiguous"}
    bad_path = int(sum(not p.endswith(end.get(b, "?")) for p, b in zip(df["decision_path"], df["bucket"])))
    bad_why = int(sum(not w.startswith(lead.get(b, "?")) for w, b in zip(df["why"], df["bucket"])))
    named = df[df["bucket"] == "known"]
    bad_sp = int(sum(_name(s) not in w for s, w in zip(named["closest_known"], named["why"])))
    return {"rows": int(len(df)), "path_mismatch": bad_path, "why_mismatch": bad_why, "known_species_missing": bad_sp,
            "empty_why": int((df["why"].str.len() == 0).sum())}
