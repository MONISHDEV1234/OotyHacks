import numpy as np

from ooty_data.gold.pulse import aci, candidates, ndsi, site_pulse, soundscape_indices

SR = 32000
T = np.arange(SR * 10) / SR


def test_ndsi_bands_and_range():
    bio = np.sin(2 * np.pi * 4000 * T)
    anthro = np.sin(2 * np.pi * 1500 * T)
    assert ndsi(bio) > 0.95 and ndsi(anthro) < -0.95
    mix = ndsi(bio + 0.5 * anthro)
    assert -1 <= mix <= 1 and 0 < mix < ndsi(bio)
    assert soundscape_indices(np.zeros(SR)) == {"ndsi": None, "aci": None}


def test_aci_pulsed_beats_steady():
    steady = np.sin(2 * np.pi * 3000 * T)
    pulsed = steady * ((T % 0.5) < 0.1)
    assert aci(pulsed) > 10 * aci(steady)


def _obs(oid, site, ts, audio=True, image=False):
    o = {"id": oid, "site_id": site, "recorded_at": ts}
    if audio:
        o["audio"] = {}
    if image:
        o["image"] = {}
    return o


PR = {
    "score": 50.0,
    "novelty": 0.8,
    "recurrence": 0.6,
    "ecological_anomaly": 0.2,
    "iucn_weight": 0.7,
    "cross_modal_support": 0.5,
    "signal_clarity": 0.7,
}


def _cluster(cid, members, family):
    return {
        "member_ids": members,
        "priority": PR,
        "bio_purity": 0.9,
        "artefact_p": 0.0,
        "taxonomy_placement": {"family": family, "family_p": 0.7, "source": "bioclip2"},
    }


def test_candidates_link_co_occurring_clusters():
    obs, a_ids, i_ids, far = {}, [], [], []
    for n in range(4):  # 4 nights, same 2 sites, same hours
        for site in ("S1", "S2"):
            a, i = f"a{n}{site}", f"i{n}{site}"
            obs[a] = _obs(a, site, f"2026-12-0{n + 1}T21:10:00+05:30")
            obs[i] = _obs(i, site, f"2026-12-0{n + 1}T21:40:00+05:30", audio=False, image=True)
            a_ids.append(a)
            i_ids.append(i)
    for n in range(4):
        f = f"f{n}"
        obs[f] = _obs(f, "S9", f"2026-12-0{n + 1}T03:00:00+05:30", audio=False, image=True)
        far.append(f)
    clusters = {
        "ca": _cluster("ca", a_ids, "Viverridae"),
        "ci": _cluster("ci", i_ids, "Viverridae"),
        "cf": _cluster("cf", far, "Muridae"),
    }
    out = candidates(clusters, obs, [])
    assert [c["id"] for c in out] == ["cand_ca_ci"]
    c = out[0]
    assert c["shared_site_nights"] == 8 and c["jaccard"] == 1.0 and c["family_agreement"] == "Viverridae"
    assert out == candidates(clusters, obs, [])  # deterministic
    clusters["ci"]["taxonomy_placement"]["family"] = "Muridae"
    assert "family_agreement" not in candidates(clusters, obs, [])[0]


def test_pulse_rates_richness_and_alerts():
    sp = {"key": "k1", "common": "c", "scientific": "s"}
    obs = {f"o{i}": {"site_id": "S1", "recorded_at": f"2026-12-01T2{i}:00:00+05:30"} for i in range(4)}
    summ = {
        "o0": {"bucket": "known", "headline_species": sp},
        "o1": {"bucket": "known", "headline_species": sp},
        "o2": {"bucket": "unfamiliar"},
        "o3": {"bucket": "noise"},
    }
    res = [{"obs_id": "o3", "noise_class": "chainsaw"}, {"obs_id": "o2", "noise_class": None}]
    sites = [{"id": "S1", "name": "One"}, {"id": "S2", "name": "Two"}]
    scapes = [
        {"site_id": "S1", "indices": {"ndsi": 0.5, "aci": 100.0}},
        {"site_id": "S1", "indices": {"ndsi": 0.1, "aci": 50.0}},
    ]
    p1, p2 = site_pulse(obs, summ, sites, scapes, res)
    assert (p1["richness_known"], p1["unknown_rate"], p1["noise_rate"]) == (1, 0.25, 0.25)
    assert p1["ndsi"] == 0.3 and p1["aci"] == 75.0
    assert p1["anthrophony_alerts"] == [{"at": "2026-12-01T23:00:00+05:30", "kind": "chainsaw", "obs_id": "o3"}]
    assert p2["richness_known"] == 0 and "ndsi" not in p2
