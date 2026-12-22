"""Taxonomy for known species whose source rows lack it (iNat image rows carry no class/order/family).

GBIF backbone style, as in the rest of the data: lizards and snakes use class "Squamata" with no order.
Checked by hand against GBIF; one row per known species_key that the silver manifests leave empty.
"""

from __future__ import annotations

import math

import pandas as pd

TAX_COLS = ("kingdom", "phylum", "class", "order", "family", "genus", "species")

_A = ("Animalia", "Chordata")
CURATED: dict[str, tuple[str, str, str, str, str]] = {
    # species_key: (class, order, family, genus, species)
    "gaur": ("Mammalia", "Artiodactyla", "Bovidae", "Bos", "Bos gaurus"),
    "nilgiri_tahr": ("Mammalia", "Artiodactyla", "Bovidae", "Nilgiritragus", "Nilgiritragus hylocrius"),
    "palm_squirrel": ("Mammalia", "Rodentia", "Sciuridae", "Funambulus", "Funambulus palmarum"),
    "indian_giant_squirrel": ("Mammalia", "Rodentia", "Sciuridae", "Ratufa", "Ratufa indica"),
    "bonnet_macaque": ("Mammalia", "Primates", "Cercopithecidae", "Macaca", "Macaca radiata"),
    "nilgiri_langur": ("Mammalia", "Primates", "Cercopithecidae", "Semnopithecus", "Semnopithecus johnii"),
    "garden_lizard": ("Squamata", "", "Agamidae", "Calotes", "Calotes versicolor"),
    "keeled_grass_skink": ("Squamata", "", "Scincidae", "Eutropis", "Eutropis carinata"),
    "bengal_monitor": ("Squamata", "", "Varanidae", "Varanus", "Varanus bengalensis"),
    "russells_viper": ("Squamata", "", "Viperidae", "Daboia", "Daboia russelii"),
    "spectacled_cobra": ("Squamata", "", "Elapidae", "Naja", "Naja naja"),
    "rat_snake": ("Squamata", "", "Colubridae", "Ptyas", "Ptyas mucosa"),
    "asian_common_toad": ("Amphibia", "Anura", "Bufonidae", "Duttaphrynus", "Duttaphrynus melanostictus"),
    "skipper_frog": ("Amphibia", "Anura", "Dicroglossidae", "Euphlyctis", "Euphlyctis cyanophlyctis"),
    "indian_bullfrog": ("Amphibia", "Anura", "Dicroglossidae", "Hoplobatrachus", "Hoplobatrachus tigerinus"),
    "common_tree_frog": ("Amphibia", "Anura", "Rhacophoridae", "Polypedates", "Polypedates maculatus"),
}


def clean(v) -> str:
    """'' for missing values (None, NaN, the strings 'nan'/'None')."""
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return ""
    s = str(v).strip()
    return "" if s.lower() in ("nan", "none", "<na>") else s


def curated_row(sk: str) -> dict[str, str] | None:
    if sk not in CURATED:
        return None
    c, o, f, g, sp = CURATED[sk]
    return dict(zip(TAX_COLS, (*_A, c, o, f, g, sp)))


def family_lookup(frames: list[pd.DataFrame]) -> dict[str, dict[str, str]]:
    """family -> {kingdom, phylum, class, order}, majority over rows that have a class."""
    out: dict[str, dict[str, str]] = {}
    rows = pd.concat([f[[c for c in ("kingdom", "phylum", "class", "order", "family") if c in f.columns]] for f in frames])
    rows = rows.map(clean)
    rows = rows[(rows["family"] != "") & (rows["class"] != "")]
    for fam, g in rows.groupby("family"):
        out[str(fam)] = {c: g[c].mode().iat[0] if (g[c] != "").any() else "" for c in ("kingdom", "phylum", "class", "order")}
    for sk in CURATED:
        r = curated_row(sk)
        out.setdefault(r["family"], {c: r[c] for c in ("kingdom", "phylum", "class", "order")})
    return out
