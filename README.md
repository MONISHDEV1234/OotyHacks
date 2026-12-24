# Beyond the Canopy — Multimodal Biodiversity Discovery

Ooty Hacks 2026 · Mission 02, with the bonus challenge Ghost Population

Forest recorders and camera traps collect far more than people can go through. Most tools give every clip the name of the nearest species they know, even when the animal is one they have never seen. This one can say **"I don't know this animal"**, and puts those finds in order for a person to check.

Every recording or photo gets one of four answers:

| Answer | Meaning |
|---|---|
| **Known** | One species, named only when the evidence is strong |
| **Ambiguous** | Two or more candidates, or the sound and the photo disagree |
| **Unfamiliar** | An animal, but not one the models know. Similar ones are grouped and ranked for a person to check |
| **Noise** | Wind, rain, or an empty frame |

## Results

All on held-out data: no recordist and no camera in these tests was used in training. "Unknown" animals are species the models were never taught.

| Test | Best guess right | Right when it gives a name | Unknown animals wrongly named | Noise or empty frames caught |
|---|---|---|---|---|
| Sound, 20 species (484 recordings, 240 unknown, 304 noise) | 89.5% | 98.9% | 7.1% | 92.1% |
| Camera-trap photos, 25 species (579 photos, 137 unknown, 135 empty) | 84.3% | 98.4% | 2.2% | 80.0% |
| Photos from the Nilgiri region (428 photos, 69 unknown) | 96.5% | 99.5% | 0% | not tested |

The models hold back when unsure: they give a name to 56% of the known sounds, 53% of the known camera-trap photos and 90% of the known Nilgiri photos. The rest go to "ambiguous" or "unfamiliar".

The photo model was trained a second time with about 5,600 more photos, none from a camera or photographer in these tests. Camera-trap animals named correctly rose from 46.6% to 52.5% of all known photos. Both versions were scored on the same test photos, so read the gain as approximate.

**Sound and photo together.** We have no real recording and photo of the same moment, so these are **simulated pairs**: a held-out recording and a held-out photo of the same species, joined by the fusion rules with nothing tuned on them.

| Named correctly | Photo alone | Sound + photo |
|---|---|---|
| All pairs | 63.9% | **76.5%** (gain 7 to 20 points, 95% interval) |
| Muntjac (30 recordings) | 67.9% | 87.5% |
| Wild boar (14 recordings) | 56.5% | 57.8% |
| Sambar (3 recordings) | 58.9% | 57.3% |

The gain comes from muntjac. The sound model named none of the wild boar or sambar recordings, so sound does not help there. When the two show different animals, the answer is "ambiguous" in 44% of pairs and a wrong name in 0.3%.

**Location check.** When an upload comes with a location and no wild record of the named species lies within 500 km, the name is withdrawn and the answer becomes "ambiguous". On held-out recordings with a location, other animals wrongly given a name fell from 3.7% to 2.5%, and correct names from 55.5% to 54.9%. It made no difference on held-out photos: none of the unknown animals there was given a name to begin with.

**Ghost Population.** Is the species really gone from a site, or was it only missed? Scored on labelled sites left out of the fit:

| | Our model | Seen at least once | Best cut on the number of detections |
|---|---|---|---|
| Presence called correctly | **92.0%** | 74.2% | 82.5% |

With a whole region left out it is 91.8%. The average error of a population trend falls from 0.147 (as seen) to 0.053 (corrected).

## How it works

```
recording ─ Perch 2 (frozen) ───────── sound model ─┐
                                                    ├─ fusion ─ answer ─ place and season check ─ explanation
photo ─ MegaDetector ─ BioCLIP 2 ───── photo model ─┘              └─ unfamiliar finds ─ groups ─ ranked list
```

- **Fusion** weighs each side by how sure and how clear it is, and measures how much the two disagree.
- **Place and season** raise a flag, such as "outside its known height range". They change an answer in one case only: the location check above, on uploads that come with a location.
- **Likely family.** For a photo the model will not name, it can still suggest a family, such as "Bovidae". On held-out photos of new animals it suggested one for 33%, and 86% of those were right.
- **Kind of noise.** A recording filed as noise also gets a guess at what it is: rain, wind, a chainsaw or an engine. On held-out clips, 31 of 38 chainsaw and engine guesses were right, so the text says "possibly".
- **Ghost Population** estimates true presence from repeated surveys, noise, obstruction and habitat.

### Explanations written with Adaption

The short explanations are written with [Adaption](https://adaptionlabs.ai) Adaptive Data. It receives only the stored facts of an observation: species, scores, reason and warnings. Our checker then reads every text and refuses it if it holds a number, species, place or claim that is not in those facts. A refused text is never shown; a plain template takes its place. Texts that pass are marked "Written with Adaption, checked against the data". Adaption is not used to train or score any model.

We sent 487 different sets of facts, and 460 texts (94%) passed the checker. They cover 533 of the 549 observations. On the main run of 330 texts, Adaption's own quality score rose from 5.0 to 8.6 out of 10. That score is theirs, not a test of our models.

Code: `backend/ooty_data/sources/adaption.py` and `backend/ooty_data/gold/explain.py`.

## Run it

**With Docker, nothing else to install:** `docker compose up --build`, then open <http://localhost:8000>. It downloads the trained models by itself and runs on any computer; for an NVIDIA card, and how to use the model, see the [model guide](docs/MODEL_GUIDE.md).

**Without Docker:**

Model files are not in the repository, but one command gets them: `make models` downloads the ready-made networks from their publishers and our trained files from this repository's releases (about 2.4 GB the first time, checksums verified). **Run it again after every `git pull`:** it only downloads what changed. Without `make`: `python backend/get_models.py`.

Data: [docs/DATA_FETCH.md](docs/DATA_FETCH.md) and [the runbook](backend/backendDocs/10-runbook.md) say how to get it.

```bash
python3.12 -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.lock   # dashboard and API
pip install -r requirements.lock           # also needed for the real models (CUDA 12.8)
(cd frontend/web && corepack pnpm install && corepack pnpm run build:api)

make models         # the trained models; again after every git pull
make writer         # optional: a small language model in Ollama (https://ollama.com) that words the results of new uploads
make api-real       # real models, made-up sample data on the other pages: enough to analyse your own files
make demo           # with data and models: http://127.0.0.1:8000
make api-fixtures   # without them: made-up sample data and a stand-in for the models
make test           # backend, data and model tests
```

On the **Live analysis** page, drop a recording, a photo, or one of each from the same moment. The **Trust** page shows the test results, and **Ghost Population** the bonus challenge.

## Works offline

New uploads are explained by a small language model on the same computer (Qwen 3.5 4B in Ollama). It only words what our models decided, and its text is checked against the facts; without it the page shows a plain template.

Once it is installed and the data and weights are in place, nothing here needs the internet: not the live analysis of new recordings and photos, not the location check, not Ghost Population, not the dashboard. We checked this by running it with every connection to the outside blocked. The internet is used only beforehand, to download data and weights and to write the Adaption texts, which are then stored with the results.

`make snapshot` also builds a copy of the dashboard from the saved results. It needs only a browser and Python, without the models or a graphics card, and cannot analyse new files.

## Limits

- The simulated pairs show that the fusion rules work, not how often the two sides would meet in a real forest.
- The location check has no records for ferret-badgers, so it never withdraws that name.
- Rare species have few test items. Sambar has 3 sound recordings in the pair test.
- Close relatives of known species are harder: 12.2% of those unknown sounds were wrongly named, against 0% for distant ones.
- "Unfamiliar" means "not one of the species these models know". It is a reason to look, not a new species. The ready-made networks underneath (Perch 2, BioCLIP 2) may have met some of these species in their own training.

## Documentation

| Doc | What it covers |
|---|---|
| [docs/MODEL_GUIDE.md](docs/MODEL_GUIDE.md) | Run and use the model, with or without Docker; field test and limits |
| [docs/DATASET_PLAN_v5_Wildlife.md](docs/DATASET_PLAN_v5_Wildlife.md) | Species, sources and splits |
| [docs/DATA_FETCH.md](docs/DATA_FETCH.md) | How to get the data |
| [docs/dataExtraction/](docs/dataExtraction/README.md) | Every data source in detail |
| [backend/backendDocs/](backend/backendDocs/README.md) | Pipeline, API, live analysis, runbook |
| [frontend/frontendDocs/04-data-contract.md](frontend/frontendDocs/04-data-contract.md) | What the API returns |
| [frontend/frontendDocs/05-fusion-and-buckets.md](frontend/frontendDocs/05-fusion-and-buckets.md) | Fusion rules and the four answers |

## Models and where the numbers come from
The dashboard serves the models in `backend/`: `ooty_photo` (camera traps and photos), `ooty_audio` (sounds) and `ooty_ghost` (Ghost Population), joined by `ooty_models` (live analysis, fusion, discovery, export). Their numbers come only from `make eval`, which writes `data/gold/ml/metrics.json` with the git commit, config, split and seed, and they are what the Trust page shows. The root `ooty_ml/` folder is a separate research pipeline; its results in `reports/` are not the served models' and are not quoted as the product's (RULES § 7.8).

Checks: `make lint`, `make test` (backend, then the data/ML tests; those that need PyTorch run only where it is installed) and `pnpm verify` in `frontend/web`. CI runs the same on every push and pull request (`.github/workflows/ci.yml`).
