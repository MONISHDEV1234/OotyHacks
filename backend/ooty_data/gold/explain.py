"""Explanations written with Adaption: the facts we send, the check on what comes back, and the stored texts.

No network here (that is ooty_data.sources.adaption). A text is shown only if every number, species and place
in it is in the facts of that observation (RULES § 1.9); otherwise the dashboard keeps its template text.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
from pathlib import Path

INSTRUCTIONS = """You write short notes for forest staff in the hills of southern India. They are not scientists.
Follow every rule:
1. Use only the FACTS in the request. Add nothing from your own knowledge about animals, places or seasons.
2. Write 2 to 4 short sentences of plain text, 60 words at most. No lists, headings, bold text or line breaks.
3. Copy numbers exactly, as digits, with their unit. Do not add any other number.
4. Copy species and place names exactly. Do not name any other animal, group of animals or place.
5. If the result is a known species, give its name and the confidence.
6. If the result is ambiguous, say that we are not sure. Never present one candidate as the answer.
7. If the result is unfamiliar, say that it does not match any species the system knows.
   If a closest known species is given, say in the same sentence that it is not a match.
8. If there is a warning, always mention it.
9. End with the next step, if one is given.
10. Never say that something is confirmed, proven, certain, rare, or a new species."""

TAMIL_INSTRUCTIONS = """You translate short notes for forest staff in Tamil Nadu into simple, everyday Tamil.
Follow every rule:
1. Translate only the REPORT in the request. Add nothing and leave nothing out.
2. Keep every number exactly as it is, in digits (0-9), with the % sign or the letter m if it has one.
3. Keep the names listed under NAMES exactly as they are, in English letters. Write everything else in Tamil.
4. "Not a match" must stay clear: use the word பொருந்தவில்லை.
5. Answer with the Tamil text only: no heading, notes, quotation marks or line breaks."""

RESULT = {
    "known": "Known species",
    "ambiguous": "Ambiguous: we are not sure which species this is",
    "unfamiliar": "Unfamiliar: it does not match any species the system knows",
    "noise": "Noise or false trigger: no animal was found",
}
WARNING = {
    "range_anomaly": "The height above sea level is outside the usual range for this species",
    "season_anomaly": "This month is unusual for this species",
    "never_recorded_here": "We have no earlier record of this species at this site",
}
WARNING_WORDS = {
    "range_anomaly": r"height|elevation|altitude",
    "season_anomaly": r"month|season|time of (the )?year",
    "never_recorded_here": r"record|seen|noted|reported",
}
RESOLVE = {
    "second_modality": {"audio": "a photo from the same place", "image": "a sound recording from the same place"},
    "clearer_photo": "a clearer photo",
    "longer_recording": "a longer recording",
}


def percent(p: float) -> str:
    """Rounded the way the pages round it (Math.round), so a text never disagrees with the number beside it."""
    return f"{math.floor(p * 100 + 0.5)}%"


def facts(obs: dict, place: str | None = None) -> dict:
    """Everything a text about this observation may say. No coordinates, ids, links or true labels."""
    f = obs["fusion"]
    bucket = f["bucket"]
    has = [m for m in ("audio", "image") if m in obs]
    out: dict = {
        "bucket": bucket,
        "result": RESULT[bucket],
        "evidence": " and ".join({"audio": "one sound recording", "image": "one photo"}[m] for m in has),
    }
    if bucket == "known" and f["top"]:
        p = f["top"][0]["p"]
        out["species"] = f["top"][0]["species"]["common"]
        out["confidence"] = percent(p)
        out["band"] = "high" if p >= 0.8 else "medium" if p >= 0.5 else "low"
    elif bucket == "ambiguous":
        allowed = set(f.get("prediction_set") or [])
        out["candidates"] = [t["species"]["common"] for t in f["top"][:3] if t["species"]["key"] in allowed]
    elif bucket == "unfamiliar" and f.get("closest_known"):
        out["closest_known"] = f["closest_known"]["species"]["common"]
    # a blurred position is hidden on purpose (threatened animals); an upload has no known place
    if place and not obs.get("location_blur_m") and obs.get("site_id") != "site_upload":
        out["place"] = place
        out["height"] = f"{math.floor(obs['elevation_m'] + 0.5)} m"
    # for an unfamiliar item the flags describe the closest known species, which is not a match: left out
    if bucket in ("known", "ambiguous"):
        out["warnings"] = [x for x in obs["ecology"]["flags"] if x in WARNING]
    if bucket == "ambiguous":
        need = []
        for x in f.get("would_resolve") or []:
            r = RESOLVE.get(x)
            need.append(r.get(has[0]) if isinstance(r, dict) and len(has) == 1 else r)
        need = [x for x in need if isinstance(x, str)]
        if need:
            out["next_step"] = "To decide, we need " + " or ".join(need)
    elif bucket == "unfamiliar":
        out["next_step"] = "Ask an expert to look at the evidence"
    elif out.get("warnings"):
        out["next_step"] = "Ask a person to check this result before it is used"
    return out


def facts_hash(f: dict) -> str:
    return hashlib.sha256(json.dumps(f, sort_keys=True, ensure_ascii=False).encode()).hexdigest()[:16]


def fact_lines(f: dict) -> str:
    rows = [("Result", f["result"]), ("Evidence", f["evidence"])]
    if f.get("species"):
        rows += [("Species", f["species"]), ("Confidence", f"{f['confidence']} ({f['band']})")]
    if f.get("candidates"):
        rows.append(("Candidates", " or ".join(f["candidates"])))
    if f.get("closest_known"):
        rows.append(("Closest known species", f"{f['closest_known']} (not a match)"))
    if f.get("place"):
        rows += [("Place", f["place"]), ("Height above sea level", f["height"])]
    rows += [("Warning", WARNING[x]) for x in f.get("warnings") or []]
    if f.get("next_step"):
        rows.append(("Next step", f["next_step"]))
    return "\n".join(f"- {k}: {v}" for k, v in rows)


def names(f: dict) -> list[str]:
    """Species and place names a text may use, longest first."""
    found = [f.get("species"), f.get("closest_known"), f.get("place"), *(f.get("candidates") or [])]
    return sorted({x for x in found if x}, key=lambda x: (-len(x), x))


def prompt_en(f: dict) -> str:
    return f"Write a short note about this observation for forest staff.\n\nFACTS\n{fact_lines(f)}"


def prompt_ta(f: dict, en: str) -> str:
    keep = ", ".join(names(f)) or "none"
    return f"Translate this report into simple Tamil.\n\nREPORT\n{en}\n\nNAMES\n{keep}"


# ------------------------------------------------------------------ the check
NUMBER = re.compile(r"\d+(?:[.,]\d+)*")
TAMIL_DIGITS = str.maketrans("௦௧௨௩௪௫௬௭௮௯", "0123456789")
NUMBER_WORDS = re.compile(
    r"\b(three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|sixteen|seventeen|eighteen"
    r"|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundreds?|thousands?|dozens?|half|third|quarter"
    r"|twice|several|many|few|most|majority)\b",
    re.I,
)
OVERCLAIM = re.compile(
    r"(?<!not )(?<!cannot be )(?<!not been )(?<!neither can be )"
    r"\bconfirmed\b|\b(definite(ly)?|certainly|undoubtedly|without doubt|no doubt"
    r"|guaranteed?|proof|proves?|proven|surely|new species|new to science|undiscovered|discover(y|ed)|breakthrough)\b",
    re.I,
)
OUTSIDE = re.compile(
    r"\b(endangered|threatened|vulnerable|protected|extinct|endemic|native|invasive|rare(ly)?|nocturnal|diurnal"
    r"|migrat\w+|habitats?|forests?|wetlands?|grasslands?|rivers?|streams?|breed\w*|mating|nest\w*|males?|females?"
    r"|juveniles?|adults?|young|cubs?|calf|calves|herds?|predators?|prey|venom\w*|poison\w*|dangerous|feeds?|feeding"
    r"|diet|monsoon|rainy|summer|winter|night|dawn|dusk|morning|evening|yesterday|today|poach\w*|hunt\w*)\b",
    re.I,
)
HEDGE = re.compile(
    r"\b(not (yet )?(sure|certain|clear|confirmed)|unsure|uncertain|unclear|cannot (tell|say|decide|be confirmed)"
    r"|could be|may be|might be|ambiguous|either)\b",
    re.I,
)
NO_MATCH = re.compile(r"\b(not a match|(does|do|did) not match|no match|not match)\b", re.I)
ANIMALS = frozenset(
    "animalia ant antelope argus babbler badger barbet bat bear bee beetle bird bison boar buffalo bulbul "
    "bull bullfrog butterfly buzzard cat cattle chevrotain chital cicada civet cobra cow cricket "
    "crocodile crow cuckoo deer dhole dog dove duck eagle elephant falcon fish flycatcher fowl fox frog "
    "gaur gecko goat grasshopper hare hawk hornbill horse hyena insect jackal junglefowl katydid "
    "kingfisher kite koel krait langur leopard lion lizard locust macaque magpie mammal mongoose monkey "
    "moth mouse muntjac myna nightjar nilgai otter owl owlet pangolin panther parakeet parrot partridge "
    "peacock peafowl pheasant pig pigeon porcupine primate python quail rabbit rat raptor reptile robin "
    "rodent sambar shrew skink sloth snake sparrow squirrel stork sunbird tahr tapir thrush tiger toad "
    "tortoise treefrog viper vulture warbler wasp wolf woodpecker amphibian human person people villager".split()
) - {"person", "people"}  # "ask a person to check" is one of our own next steps
PLACES = frozenset(
    "ooty udhagamandalam coonoor kotagiri gudalur mudumalai masinagudi bandipur nagarahole wayanad kabini "
    "mukurthi silent valley kerala karnataka tamil nadu goa maharashtra andhra telangana india asia ghats "
    "nilgiris nilgiri".split()
)
STARTERS = frozenset(
    "a an the this that these it its we our one no not there to please ask for because if and or but so "
    "however from in on at with based by as result evidence species confidence warning next until since "
    "although while both either only".split()
)
# Plain words for reporting a result. A text may use these and the words of its own facts, nothing else: a list of
# forbidden words can never be complete ("a shy animal with a loud call"); a list of allowed words is at worst strict.
PLAIN = frozenset(
    "a an the this that these those it its we our you your they there here one no not nor and or but so "
    "as if because since while although though however also only just still yet both either neither other "
    "another each all any some is are was were be been being has have had do does did can cannot could "
    "may might must should would will need in on at of to from for with by into about above below over "
    "under than then before after until between within near who which what when where how whether result "
    "observation report note evidence recording sound audio photo image picture clip file camera system "
    "model species animal match matching matched identify identified identification recognise recognised "
    "recognize recognized known unknown familiar unfamiliar name named call called suggest show showing "
    "indicate point likely possible possibly probably closest nearest similar candidate option choice "
    "possibility sure unsure certain uncertain uncertainty two unclear ambiguous clear clearer clearly "
    "long longer decide tell confirm say determine distinguish confidence confident level high medium low "
    "percent false trigger noise contain find found detect detected detection appear seem look listen "
    "hear come came taken captured recorded record made place location site area metre meter height "
    "elevation altitude sea usual unusual normal typical expected range outside month time year season "
    "earlier previous previously past first new warning caution careful noted please ask expert person "
    "people someone check checked checking review verify looked use used using next step further more "
    "additional information help get send provide collect same different again rely final treat treated "
    "consider considered therefore meaning mean means least currently now out up down very based".split()
)
TAMIL_ANIMALS = {  # animal words in Tamil → the English word that must be in the facts
    "யானை": "elephant", "புலி": "tiger", "சிறுத்தை": "leopard", "மான்": "deer", "தவளை": "frog", "தேரை": "toad",
    "பறவை": "bird", "குரங்கு": "monkey", "பாம்பு": "snake", "கரடி": "bear", "பன்றி": "boar", "அணில்": "squirrel",
    "நரி": "jackal", "காட்டெருமை": "gaur", "ஆந்தை": "owl", "மயில்": "peacock", "பூச்சி": "insect", "முயல்": "hare",
}  # fmt: skip


def _numbers(text: str) -> set[str]:
    t = re.sub(r"\s*(per ?cent|சதவீதம்|சதவிகிதம்|விழுக்காடு)", "%", text.translate(TAMIL_DIGITS))
    return {
        m.group().replace(",", "") + ("%" if t[m.end() :].lstrip().startswith("%") else "") for m in NUMBER.finditer(t)
    }


def _words(text: str) -> list[str]:
    return re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)?", text)


def _singular(w: str) -> str:
    w = re.sub(r"['’]s$", "", w.lower())
    if w.endswith("ies"):
        return w[:-3] + "y"
    return w[:-1] if w.endswith("s") and not w.endswith("ss") else w


def _stem(w: str) -> str:
    w = _singular(w)
    for end in ("ing", "ed", "es", "ly", "e"):
        if w.endswith(end) and len(w) - len(end) >= 3:
            return w[: -len(end)]
    return w


def check_en(text: str, f: dict, known_names: tuple[str, ...] | list[str] = ()) -> list[str]:
    """Reasons to refuse an English text; an empty list means every claim is covered by the facts."""
    bad = []
    t = text.strip()
    if not 40 <= len(t) <= 520:
        bad.append("length")
    if re.search(r"[\n*#`<>\[\]{}|]|https?:|www\.|FACTS", t):
        bad.append("format")
    sentences = [s for s in re.split(r"(?<=[.!?])\s+", t) if s]
    if len(sentences) > 5 or not t.endswith((".", "!")):
        bad.append("sentences")
    if re.search(r"[^\x00-\x7f\u00c0-\u024f\u2010-\u2019\u201c\u201d]", t):
        bad.append("wrong script")

    allowed = " ".join([f["evidence"], f["result"], *names(f)])
    own = {_singular(w) for w in _words(" ".join(names(f)))}
    ok_numbers = _numbers(" ".join([f.get("confidence", ""), f.get("height", "")]))
    counted = re.sub(r"\b1 (?=photo\b|sound recording\b)", "one ", t)  # "1 photo" is our "one photo"
    if extra := _numbers(counted) - ok_numbers:
        bad.append("number not in the facts: " + ", ".join(sorted(extra)))
    if m := NUMBER_WORDS.search(t):
        bad.append(f"number or amount in words: {m.group()}")

    low = t.lower()
    rest = low
    for n in names(f):
        rest = rest.replace(n.lower(), " ")
    for n in known_names:
        if n not in names(f) and re.search(rf"\b{re.escape(n.lower())}\b", rest):
            bad.append(f"species not in the facts: {n}")
    for w in {_singular(w) for w in _words(rest)}:
        if w in ANIMALS and w not in own:
            bad.append(f"animal not in the facts: {w}")
        if w in PLACES and w not in own:
            bad.append(f"place not in the facts: {w}")
    fine = {w.lower() for w in _words(allowed)} | own
    for s in sentences:
        for i, w in enumerate(re.findall(r"[^\W\d_][\w'’-]*", s)):
            if w[0].isupper() and w != "I" and not ({x.lower() for x in _words(w)} <= fine) and _singular(w) not in own:
                if i == 0 and (w.lower() in STARTERS or w.lower() not in ANIMALS | PLACES):
                    continue
                bad.append(f"name not in the facts: {w}")

    vocabulary = {_stem(w) for w in PLAIN | {w.lower() for w in _words(fact_lines(f))}}
    if odd := sorted({w for w in _words(rest) if len(w) > 1 and _stem(w) not in vocabulary}):
        bad.append("words outside the facts: " + ", ".join(odd))
    if re.search(r"\btwo\b", rest) and len(f.get("candidates") or []) != 2:
        bad.append("number or amount in words: two")

    if m := OVERCLAIM.search(t):
        bad.append(f"claims too much: {m.group()}")
    if m := OUTSIDE.search(rest):
        bad.append(f"outside knowledge: {m.group()}")
    if m := re.search(
        r"\b(very )?(high|medium|low)\b(?= confidence)|(?<=confidence is )(very )?(high|medium|low)\b", low
    ):
        if m.group() != f.get("band"):
            bad.append(f"wrong confidence word: {m.group()}")

    bucket = f["bucket"]
    if bucket == "known":
        if f["species"].lower() not in low:
            bad.append("species missing")
        if f["confidence"] not in t:
            bad.append("confidence missing")
        if NO_MATCH.search(t) or re.search(r"\bunfamiliar\b|\bambiguous\b", low):
            bad.append("wrong result")
    elif bucket == "ambiguous":
        if not HEDGE.search(t):
            bad.append("does not say we are unsure")
        if missing := [c for c in f.get("candidates") or [] if c.lower() not in low]:
            bad.append("candidate missing: " + ", ".join(missing))
    elif bucket == "unfamiliar":
        if not (NO_MATCH.search(t) or "unfamiliar" in low):
            bad.append("does not say it is unfamiliar")
        c = f.get("closest_known")
        if c and c.lower() in low:
            near = [s for s in sentences if c.lower() in s.lower()]
            if not all(NO_MATCH.search(s) for s in near):
                bad.append("closest known species without 'not a match'")
    elif not re.search(r"\bnoise\b|\bfalse trigger\b|\bno animal\b", low):
        bad.append("does not say it is noise")
    elif NO_MATCH.search(t):  # that is the unfamiliar result
        bad.append("wrong result")
    for w in f.get("warnings") or []:
        if not re.search(WARNING_WORDS[w], low):
            bad.append(f"warning left out: {w}")
    return bad


def check_ta(text: str, en: str, f: dict) -> list[str]:
    """Reasons to refuse a Tamil text: it must carry the names and numbers of the checked English text, no more."""
    bad = []
    t = text.strip()
    if not 30 <= len(t) <= 900:
        bad.append("length")
    if re.search(r"[\n*#`<>\[\]{}|]|https?:|www\.", t):
        bad.append("format")
    if _numbers(t) != _numbers(en):
        bad.append(f"numbers differ: {sorted(_numbers(t))} instead of {sorted(_numbers(en))}")
    rest = t
    for n in names(f):
        if (n.lower() in en.lower()) != (n.lower() in t.lower()):
            bad.append(f"name lost or added: {n}")
        rest = re.sub(re.escape(n), " ", rest, flags=re.I)
    if latin := [w for w in re.findall(r"[A-Za-z\u00c0-\u024f]+", rest) if w != "m"]:
        bad.append("English words left: " + ", ".join(latin[:4]))
    if re.search(r"[^\u0b80-\u0bff\sA-Za-z\u00c0-\u024f0-9.,;:!?%()'\"’‘“”\-–—\u200b-\u200d]", t):
        bad.append("wrong script")
    if len(re.findall(r"[\u0b80-\u0bff]", rest)) < 20:
        bad.append("not Tamil")
    own = " ".join(names(f)).lower()
    for ta, word in TAMIL_ANIMALS.items():
        if ta in rest and word not in own:
            bad.append(f"animal not in the facts: {word}")
    if NO_MATCH.search(en) and "பொருந்த" not in t:
        bad.append("'not a match' lost")
    return bad


# ------------------------------------------------------------------ stored texts
def load_explanations(folder: Path) -> dict[str, dict]:
    """Checked texts by observation id (backend/backendDocs/03 § 2: data/gold/ml/explanations/<obs_id>.json)."""
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("obs_*.json"))}


def stored_text(stored: dict | None, obs: dict, place: str | None) -> dict | None:
    """The stored text, if it was written for exactly these facts. After a model update an old text is dropped."""
    if not stored or stored.get("facts_hash") != facts_hash(facts(obs, place)):
        return None
    return {k: stored[k] for k in ("en", "ta") if stored.get(k)}
