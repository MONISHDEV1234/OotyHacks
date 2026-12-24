"""What a written explanation may say, and the check that it says nothing else (RULES § 1).

`facts` turns one observation into the only things a writer gets to see. `check` reads a finished text and lists what
is wrong with it: a number, a species, a place or a claim that is not in those facts. The words can come from any
language model; the bucket, the species and the numbers always come from our own models.
"""

from __future__ import annotations

import json
import re

HELP = {
    "second_modality": "a photo and a recording together",
    "longer_recording": "a longer recording",
    "clearer_photo": "a clearer photo",
}
REASON = {
    "conflict": "the photo and the sound point to different animals",
    "high_uncertainty": "the evidence is too weak to decide",
    "low_margin": "the best two candidates are too close",
    "low_quality": "the recording or photo quality is too low",
}
BUCKET = {
    "known": "known species",
    "unfamiliar": "unfamiliar biological",
    "ambiguous": "ambiguous",
    "noise": "noise or false trigger",
}
# Words that name an animal. One of these in a text is an identification, so it must be in the facts.
ANIMALS = (
    "frog toad treefrog bushfrog caecilian snake viper cobra krait python lizard gecko skink agama chameleon turtle "
    "tortoise crocodile bird owl eagle hawk warbler thrush babbler barbet myna cricket cicada katydid grasshopper bee "
    "wasp beetle butterfly moth ant mantis dragonfly bat squirrel rat mouse shrew hare rabbit porcupine pangolin "
    "monkey macaque langur loris tiger leopard cat civet mongoose marten otter dog dhole wolf jackal fox hyena bear "
    "elephant gaur buffalo cattle cow goat sheep tahr deer sambar chital muntjac chevrotain boar pig human person"
).split()
ANIMALS = {w for a in ANIMALS for w in (a, a + "s", a + "es")} | {"mice", "wolves", "butterflies", "people", "humans"}
# The only words a text may use besides those in its facts. Without this list a fluent but made-up claim ("typical for
# this species", "the photo suggests a boar") has no wrong number or name in it and would pass.
PLAIN = (
    "a an the this that these it its is are was be been has have there here and or but because so as of in on at to "
    "for from with by between not no none does do did any one two both either which what who if than then too also "
    "animal animals species signal recording sound call photo picture image evidence model models trained "
    "match matches closest known similarity likely family chance confidence low medium high identified named called "
    "unfamiliar unknown ambiguous uncertain unsure unclear sure decide decided tell noise false trigger biological "
    "outcome result candidate candidates best close reason weak quality boxed box heard seen found seconds khz "
    "sounds like rain wind ecology flag flags hint check checked place worth look looks second again would could "
    "should may might can help helps need needs needed more another longer someone staff visible marked "
    "only due shows having being making additional better information frequency "
    "recorded never before must cannot them they"
).split()
COUNTS = r"\b(three|four|five|six|seven|eight|nine|ten|eleven|twelve|dozens?|hundreds?|thousands?|half|twice)\b"
OVERSTATED = (
    r"\b(definite(ly)?|certain(ly)?|undoubtedly|proves?|proven|guaranteed|confirmed|new species|new to science|"
    r"undiscovered|undescribed|discovery|discovered)\b"
)
UNSURE = r"\b(ambiguous|uncertain|unsure|not sure|unclear|undecided|cannot (be )?(tell|decide|sure))\b"
STRANGE = r"\b(unfamiliar|unknown|does not match|matches no|not match any)\b"
NOT_A_MATCH = r"\b(not a match|no match|does not match|not match)\b"
NOISE = r"\b(noise|false trigger)\b"
LONGEST, SHORTEST, SENTENCES = 520, 40, 5
_NUMBER = re.compile(r"\d+(?:\.\d+)?")


def _pct(p: float) -> str:
    return f"{p:.0%}"


def facts(obs: dict) -> dict:
    """The only input of the writer: short strings, already rounded the way they may be written."""
    from ooty_data.gold.assemble import band_for

    f = obs["fusion"]
    out: dict = {"outcome": BUCKET[f["bucket"]]}
    if f["bucket"] == "known" and f["top"]:
        t = f["top"][0]
        out |= {"species": t["species"]["common"], "chance": _pct(t["p"]), "confidence": band_for(t["p"])}
    elif f["bucket"] == "unfamiliar":
        out["meaning"] = "does not match any species the models were trained on"
        if f.get("closest_known"):
            ck = f["closest_known"]
            out["closest_known"] = ck["species"]["common"]
            out["similarity"] = f"{ck['similarity']:.2f}"
            out["closest_known_is"] = "not a match"
        tp = obs.get("taxonomy_placement")
        if tp:
            out |= {"likely_family": tp["family"], "family_chance": _pct(tp["family_p"])}
    elif f["bucket"] == "ambiguous":
        out["reason"] = REASON.get(f["reason"], f["reason"].replace("_", " "))
        keys = f.get("prediction_set") or []
        names = [t["species"]["common"] for t in f["top"][:3] if t["species"]["key"] in keys]
        if len(names) > 1:  # one name alone would read as an identification
            out["candidates"] = names
        if f.get("would_resolve"):
            out["would_help"] = [HELP.get(x, x.replace("_", " ")) for x in f["would_resolve"]]
    else:
        out["noise_chance"] = _pct(max((obs[m]["p_noise"] for m in ("audio", "image") if m in obs), default=0))
        a = obs.get("audio")
        heard = [k for k in ("rain", "wind") if a and a[f"{k}_energy"] > 0.4]
        if heard:
            out["sounds_like"] = heard
    if f["bucket"] != "noise":
        if "audio" in obs and obs["audio"]["regions"]:
            g = obs["audio"]["regions"][0]
            out["sound_evidence"] = (
                f"{g['t0']:.1f} to {g['t1']:.1f} seconds, {g['f0'] / 1000:.1f} to {g['f1'] / 1000:.1f} kHz"
            )
        if "image" in obs and obs["image"]["boxes"]:
            out["photo_evidence"] = "an animal is boxed in the photo"
        if obs["ecology"]["flags"]:
            out["ecology_flags"] = [x.replace("_", " ") for x in obs["ecology"]["flags"]]
    return out


def _numbers(text: str) -> set[float]:
    return {float(n) for n in _NUMBER.findall(text)}


def check(text: str, fact: dict, species: list[str]) -> list[str]:
    """Everything wrong with `text`; an empty list means it may be shown. `species`: every name the project knows."""
    bad: list[str] = []
    allowed = json.dumps(list(fact.values()), ensure_ascii=False)
    low, ok = text.lower(), allowed.lower()
    if not SHORTEST <= len(text) <= LONGEST:
        bad.append(f"length {len(text)}")
    if len(re.findall(r"[.!?](?:\s|$)", text)) > SENTENCES:
        bad.append("too many sentences")
    if re.search(r"[\n*#`<>{}\[\]|]", text) or not re.fullmatch(r"[\x20-\x7e‘’“”–—°]*", text):
        bad.append("formatting or other script")
    if extra := _numbers(text) - _numbers(allowed):
        bad.append(f"numbers not in the facts: {sorted(extra)}")
    if m := re.search(COUNTS, low):
        bad.append(f"count not in the facts: {m[0]}")
    if (m := re.search(OVERSTATED, low)) and m[0] not in ok:
        bad.append(f"overstated: {m[0]}")
    named = [n for n in species if re.search(rf"\b{re.escape(n.lower())}\b", low)]
    if other := [n for n in named if n.lower() not in ok]:
        bad.append(f"species not in the facts: {other}")
    words = set(re.findall(r"[a-z]+", low))
    if other := sorted((words & ANIMALS) - set(re.findall(r"[a-z]+", ok))):
        bad.append(f"animals not in the facts: {other}")
    known_words = set(PLAIN) | ANIMALS | set(re.findall(r"[a-z]+", ok))  # animals have their own line above
    if other := sorted(words - known_words - {"s", "t"}):
        bad.append(f"claims beyond the facts, leave out: {other}")
    # a capital inside a sentence is a name: of a species, a family or a place
    inside = re.findall(r"(?<![.!?] )(?<!^)\b[A-Z][a-z]+\b", text)
    if other := sorted({w for w in inside if w.lower() not in ok}):
        bad.append(f"names not in the facts: {other}")

    outcome = fact["outcome"]
    if outcome == BUCKET["known"]:
        if fact.get("species", "").lower() not in low:
            bad.append("does not name the species")
        if fact.get("chance", "") not in text or fact.get("confidence", "") not in low:
            bad.append("leaves out the chance or the confidence band")
        if re.search(STRANGE, low) or re.search(UNSURE, low) or re.search(NOISE, low):
            bad.append("contradicts the outcome")
    elif outcome == BUCKET["unfamiliar"]:
        if not re.search(STRANGE, low):
            bad.append("does not say it is unfamiliar")
        ck = fact.get("closest_known", "").lower()
        if ck and ck in low and (not re.search(NOT_A_MATCH, low) or fact["similarity"] not in text):
            bad.append("names the closest known species without saying it is not a match")
    elif outcome == BUCKET["ambiguous"]:
        if not re.search(UNSURE, low):
            bad.append("does not say it is ambiguous")
        names = fact.get("candidates", [])
        source = r"(photo|picture|image|sound|recording|call)"
        for n in (re.escape(n.lower()) for n in names):  # the facts do not say which of the two said what
            if re.search(
                rf"\b{source} (is |of |for |a |an |the |to |shows )*{n}\b|\b{n} (from|in|on|by) (the |a )?{source}\b",
                low,
            ):
                bad.append("says which species the photo or the sound alone points to")
                break
        if 0 < sum(n.lower() in low for n in names) < len(names):
            bad.append("names only some of the candidates")
    elif not re.search(NOISE, low):
        bad.append("does not say it is noise")
    return bad


def stored(obs: dict, saved: dict | None, template: dict, species: list[str]) -> dict:
    """A saved text, if it was written for exactly these facts and still passes the check; otherwise the template."""
    if not saved or saved.get("facts") != (now := facts(obs)) or check(saved.get("en", ""), now, species):
        return template
    return {**template, "en": saved["en"], "source": saved["source"]}


def names_of(species: list[dict]) -> list[str]:
    return [n for s in species for n in (s.get("common"), s.get("scientific")) if n]
