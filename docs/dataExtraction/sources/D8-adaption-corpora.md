# D8 — Adaption corpora (sponsor)

| Owner | Step | Size | Licence | Key needed |
|---|---|---|---|---|
| D | E11 | MB | Ours; every row labelled synthetic | `ADAPTION_API_KEY` |

## What we use it for
Adaption works on text and tables, so we use it where the system speaks, not for audio or images:
1. **Explanations** — Adaptive Data rewrites our template texts as short notes for forest staff. Each row holds the facts of one observation (result, species, confidence, place, height, warnings, next step) and the template text the dashboard shows today.
2. **Tamil** — a second run translates the checked English texts.
3. **Before / after** — Adaption's own quality score of our texts before and after the run, shown on the Data health page.

Planned earlier and not built: Invent (made-up observations), preference pairs, and Adaptive Data on the raw GBIF table.

## Steps
Code: `backend/ooty_data/sources/adaption.py` (the run) and `backend/ooty_data/gold/explain.py` (facts, instructions, check). Install the client once: `pip install adaption==0.21.0`.

```
python -m ooty_data adaption prepare  --run en-pilot --limit 24        # local: writes input.jsonl, read it before sending
python -m ooty_data adaption upload   --run en-pilot --approve         # sends the file; costs nothing
python -m ooty_data adaption estimate --run en-pilot                   # free: the exact price
python -m ooty_data adaption start    --run en-pilot --approve --max-credits N
python -m ooty_data adaption collect  --run en-pilot                   # repeat until the status is "succeeded"
python -m ooty_data adaption check                                     # local: keeps only the texts that pass
python -m ooty_data gold                                               # the dashboard shows them
```
`--lang ta` prepares the Tamil run from the checked English texts. `prepare` leaves out what already has a checked text, so the next run covers only the rest.

- Observations with the same facts share one text.
- `--approve` means a person agreed to this exact batch. `start` prices the run again and refuses above `--max-credits`; a repeated command never starts a second run.
- Switched off on purpose: near-duplicate removal (it deletes observations that look alike), prompt rewriting (it can lose a fact) and web search, called "hallucination mitigation" (it brings in facts we did not send).

## What is sent
Only the facts listed above. Never coordinates, ids, links, file names, licences, true labels or organiser data. A place is left out when the position is blurred to protect the animal, and for uploads.

## The check (automatic)
A text is refused, and the dashboard keeps its template text, if it:
- has a number, species, animal or place that is not in the facts, or facts about animals that we did not send;
- claims certainty ("confirmed", "new species"), or gives the wrong confidence;
- leaves out the result, a candidate or a warning, or names the closest known species without saying that it is not a match.

A Tamil text must carry the same names and numbers as its English text. The check cannot judge how good the Tamil is: a Tamil reader must read a sample.

A text is stored with a hash of its facts. When a model update changes the facts, the old text is no longer shown.

## Outputs (`data/bronze/adaption/`, git-ignored)
Per run: `input.jsonl` (exactly what is sent) · `facts.jsonl` · `output.jsonl` · `state.json` (dataset and run ids, price, times; no keys).
Together: `texts.jsonl` (accepted; every row `synthetic: true`) · `refused.jsonl` (with the reasons) · `adaptive_report.json` (counts, before/after).
For the dashboard: `data/gold/ml/explanations/<obs_id>.json`. Shown texts say "Written with Adaption, checked against the data".

## Optional: train the offline writer (written, not run yet)
The steps above write texts for the *stored* observations. New uploads are worded by a local model in Ollama (`backend/api/writer.py`). Adaption can train that model **once, online**; the result then runs with no internet. Code: `backend/ooty_data/sources/adaption_writer.py`. Base model `Qwen/Qwen3.5-4B`: Apache-2.0.

### What is sent
1,500 made-up rows: facts drawn at random from the *known* species of our two models, with a true sentence for them. All four outcomes, with and without sound, photo and ecology flags. **Never sent:** organiser data (RULES § 5.4), real observations, the species kept unknown for the thresholds or the test (§ 1.6). Another 100 rows stay on the laptop to compare the models.

### Steps (from the repo root, `PYTHONPATH=backend`)
Install the client once: `pip install adaption` (written against 0.21.0; needed only here, never by the app).

| Command `python -m ooty_data adaption-writer …` | Does | Credits |
|---|---|---|
| `prepare` | Writes `rows.jsonl` (1,500) and `heldout.jsonl` (100) | none |
| `estimate` | Uploads the rows and prints the quote | none |
| `adapt --max-credits N` | Adaption rewords the texts. Refused if the quote is above N | **yes** |
| `collect` | Downloads them; a rewording that fails our check is replaced by our own sentence → `train.jsonl` | none |
| `train --confirm-training` | Trains a LoRA on `train.jsonl` (on `rows.jsonl` if `adapt` was skipped) | **yes** |
| `status` | Rounds done, best win rate | none |
| `fetch` | Adapter → `models/vana-writer/` | none |

A person says yes to each of the two spending steps. The API gives **no quote for training**: look up the price in the dashboard first. Run, dataset and quote are kept in `state.json`, so a step is not paid for twice.

### Into Ollama (not tried yet: needs the trained adapter)
`Modelfile` = the output of `ollama show --modelfile qwen3.5:4b`, so the chat format stays the same, changed as below; then `ollama create vana-writer -f Modelfile`.
1. **Quick try:** `python llama.cpp/convert_lora_to_gguf.py models/vana-writer --base <Qwen3.5-4B folder>`, and add `ADAPTER ./<file>.gguf`. If Ollama refuses the adapter, go to 2.
2. **Merge:** load the base and the adapter with `peft`, `merge_and_unload()`, save; `convert_hf_to_gguf.py`; `llama-quantize … Q4_K_M` (Ollama does not quantise on import); replace the `FROM` line with that file.

### Use it only if it is better
```
python -m api.writer try --rows data/bronze/adaption_writer/heldout.jsonl --model qwen3.5:4b
python -m api.writer try --rows data/bronze/adaption_writer/heldout.jsonl --model vana-writer --trained
```
It must be right on the first answer at least as often as the stock model, and a person must prefer 10 of its texts. Then set `writer.model: vana-writer` and `trained_with_adaption: true` in `backend/config/api.yaml`. If it is not in Ollama 3 hours before the deadline, the stock model stays and nobody says "trained by Adaption".

### Outputs (`data/bronze/adaption_writer/`, not in git)
`rows.jsonl` · `heldout.jsonl` · `adapted_raw.jsonl` · `train.jsonl` · `state.json`
