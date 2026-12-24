# Model guide: run it, use it, how it was tested

The complete model: a recording, a photo, or one of each goes in; an answer with its evidence comes out. It runs on your own computer, and works offline once the models are downloaded.

## 1. Run it with Docker

You need Docker with Compose, about 15 GB of free disk (est.) and 8 GB of memory (the app used 4.6 GB on the processor). No Python, Node or graphics card.

```bash
git clone https://github.com/Poorna36/OotyHacks.git && cd OotyHacks
docker compose up --build
```

Open <http://localhost:8000> and go to **Live analysis** (<http://localhost:8000/analyze>). The first start builds the image and downloads the models (about 2.4 GB, checksums verified), so it takes a while. Later starts reuse both.

| To | Run |
|---|---|
| Stop | `Ctrl+C`, or `docker compose down` |
| Update after `git pull` | `docker compose up --build` (downloads only models that changed) |
| Use another port | `OOTY_PORT=9000 docker compose up` |
| Use an NVIDIA card | `docker compose -f compose.yaml -f compose.gpu.yaml up --build` (needs the NVIDIA Container Toolkit) |
| Remove the downloaded models and saved uploads too | `docker compose down -v` |

The page is reachable from this computer only, because it has no login. **Live analysis uses the real models; the other pages show made-up sample data**, because the site data is not in this public repository.

## 2. Run it without Docker

Python 3.12, Node 24 and `ffmpeg` are needed; see [Run it](../README.md#run-it) in the README. In short: install both lock files, build the pages with `pnpm run build:api`, then `make models` and `make api-real`.

## 3. The model files

| File | What it is | From | Licence |
|---|---|---|---|
| `models/MDV6-yolov9-e-1280.pt` (234 MB) | MegaDetector v6, finds the animal | Zenodo | CC-BY-4.0 |
| `models/bioclip2/` (1.7 GB) | BioCLIP 2, describes the animal | Hugging Face | MIT |
| `models/perch2/` (409 MB) | Perch 2, describes the sound | Hugging Face | Apache-2.0 |
| Our trained files (4.8 MB) | The photo and sound models, kind of noise, location check, likely family | [Release `models-54a39c99f2`](https://github.com/Poorna36/OotyHacks/releases/tag/models-54a39c99f2) | this repository |

The files are too large for git. `backend/config/models.lock.json` names every file with its size and SHA-256, so a clone always gets the models that belong to its code. Docker downloads them by itself; without Docker, use `make models`, and `make models-check` to verify them. The Ghost Population results are not included: they are made from organiser data.

## 4. Use it

**In the browser:** drop the file or files on **Live analysis**. Add a place if you know it: a name far from every wild record is then withdrawn.

**From a program:**

```bash
curl -F file=@photo.jpg http://localhost:8000/api/analyze
# {"job":"<job>", ...}
curl http://localhost:8000/api/jobs/<job>
# when "status" is "done", "result_ref" holds the observation
curl http://localhost:8000/api/observations/<result_ref>
```

For a sound and a photo of the same moment, send both: `-F file=@call.wav -F file=@photo.jpg`. Optional: `-F lat=11.4 -F lon=76.7` (always both) and `-F recorded_at=2026-12-24T06:30:00`.

| Input | Accepted |
|---|---|
| Sound | WAV, OGG, FLAC or MP3; 1 to 60 seconds; up to 25 MB |
| Photo | JPEG or PNG; up to 10 MB and 40 megapixels |

**Reading the answer** (`fusion.bucket`):

| Answer | Meaning |
|---|---|
| `known` | One species, named because the evidence is strong |
| `ambiguous` | Several candidates, or the sound and the photo disagree |
| `unfamiliar` | An animal, but not one the model knows. The closest known species is shown, and is not a match |
| `noise` | No animal: wind, rain, an engine, or an empty photo |

A photo that may show a person is not analysed.

**Species it can name**

- **Photos (25):** sambar, wild boar, muntjac, Asian elephant, tiger, Asian palm civet, pig-tailed macaque, stump-tailed macaque, masked palm civet, crab-eating mongoose, ferret-badger, hog badger, silver pheasant, red junglefowl, great argus, sun bear, brush-tailed porcupine, red-cheeked squirrel, Malayan tapir, Asiatic golden cat, Nilgiri tahr, Nilgiri langur, gaur, bonnet macaque, Indian giant squirrel
- **Sounds (20):** sambar, muntjac, wild boar, palm squirrel, golden jackal, Asian tree squirrel, Asian common toad, cricket frog, Asian bullfrog, whipping frog, green tree frog, Günther's frog, two-spotted cricket, field cricket, tree cricket, mole cricket, *Mecopoda* katydid, black cicada, min-min cicada, *Platypleura* cicada

## 5. How it was tested

The main held-out results are in the [README](../README.md#results) and come from `make eval`. This section is a **separate field test** (24 December 2026) on data not used to train or tune the model. Nothing was changed because of it. All numbers are from [`reports/field_test/summary.json`](../reports/field_test/summary.json), which also has the 95% intervals.

**Camera-trap photos:** 893 photos from 251 cameras not used in training.

| | All | Day | Night |
|---|---|---|---|
| Right when it gives a name | 287 of 293 (98.0%) | 204 of 207 | 83 of 86 |
| Known animals named correctly | 53.8% | 59.6% | 43.5% |
| Unknown animals wrongly named | 10 of 240 (4.2%) | 3 of 156 | 7 of 84 |
| Empty photos called empty | 90.8% | 92.5% | 87.5% |

**Animal calls mixed with real field noise:** 178 calls of known and 162 of unknown animals.

| Call against noise | Right when it gives a name | Known animals named correctly | Unknown animals wrongly named |
|---|---|---|---|
| No noise added | 95 of 98 | 53.4% | 2 of 162 |
| Call 10 dB louder | 71 of 72 | 39.9% | 1 of 162 |
| Call 5 dB louder | 58 of 59 | 32.6% | 0 of 162 |
| Equally loud | 50 of 51 | 28.1% | 0 of 162 |

**SmartWilds** (Ohio; no labelled animal there is a species the model knows, so any name is wrong): no species was named on 322 photos, 300 one-minute recordings and 286 photo and sound pairs. On a second set of 259 labelled photos there were 2 wrong names, both a milu deer called a sambar.

**What this means:** when the model gives a name, it is nearly always right. About half of the known animals are not named: it answers "ambiguous" or "unfamiliar" instead of guessing, and does so more often at night and in noise.

## 6. Known limits

- Small, distant animals are often called empty.
- Night photos are weaker than day photos.
- None of the 300 SmartWilds recordings was called noise. Their labels cannot say how many held no animal.
- In the field test, wild boar (10 calls) and Asian bullfrog (5 calls) were never named from sound.
- "Unfamiliar" means "not one of the species above". It is a reason to look, not a new species.
- The PDF dossier needs a Chromium browser, which is not in the Docker image.

## 7. If something goes wrong

| What you see | What to do |
|---|---|
| "permission denied" for `docker.sock` | Your user may not use Docker yet. Linux: `sudo usermod -aG docker $USER`, then log out and in (this gives your user full control of the computer), or put `sudo` before the command |
| The page does not open | Wait until the terminal shows "Uvicorn running". `docker compose ps -a` shows whether `models` ended with code 0 and `app` is up; `docker compose logs` says why not |
| The `models` step stops with a download error | Run `docker compose up` again: it goes on where it stopped |
| "port is already allocated" | Choose another port: `OOTY_PORT=9000 docker compose up` |
| Live analysis says the models are not ready | They are still loading. `curl http://localhost:8000/api/health` shows `"models_ready": true` when done |
| The `app` step stops without a message, or with code 137 | Not enough memory: give Docker at least 8 GB |
| "Unsupported file" for a phone recording (`.m4a`) | Convert it: `ffmpeg -i call.m4a call.wav` |
