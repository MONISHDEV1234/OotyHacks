# D8 — Adaption trains the field writer (sponsor)

| Owner | Step | Size | Licence | Key needed |
|---|---|---|---|---|
| D | E11 (once, online) | MB | Rows: ours, all synthetic. Base model `Qwen/Qwen3.5-4B`: Apache-2.0 | `ADAPTION_API_KEY` |

## Why we use it
Adaption is a cloud service for text, so it cannot run in the forest. It trains a small writer **once, online**; the result runs in Ollama on the laptop **with no internet**. The writer only words what our own models decided; it never decides (`backend/ooty_data/explain.py` checks every text).

## What is sent
1,500 made-up rows: facts drawn at random from the *known* species of our two models, with a true sentence for them. All four outcomes, with and without sound, photo and ecology flags. **Never sent:** organiser data (RULES § 5.4), real observations, the species kept unknown for the thresholds or the test (§ 1.6). Another 100 rows stay on the laptop to compare the models.

## Steps (from the repo root, `PYTHONPATH=backend`)
Install the client once: `pip install adaption` (written against 0.21.0; needed only here, never by the app).

| Command `python -m ooty_data adaption …` | Does | Credits |
|---|---|---|
| `prepare` | Writes `rows.jsonl` (1,500) and `heldout.jsonl` (100) | none |
| `estimate` | Uploads the rows and prints the quote | none |
| `adapt --max-credits N` | Adaption rewords the texts. Refused if the quote is above N | **yes** |
| `collect` | Downloads them; a rewording that fails our check is replaced by our own sentence → `train.jsonl` | none |
| `train --confirm-training` | Trains a LoRA on `train.jsonl` (on `rows.jsonl` if `adapt` was skipped) | **yes** |
| `status` | Rounds done, best win rate | none |
| `fetch` | Adapter → `models/vana-writer/` | none |

A person says yes to each of the two spending steps. The API gives **no quote for training**: look up the price in the dashboard first. Run, dataset and quote are kept in `state.json`, so a step is not paid for twice.

## Into Ollama (not tried yet: needs the trained adapter)
`Modelfile` = the output of `ollama show --modelfile qwen3.5:4b`, so the chat format stays the same, changed as below; then `ollama create vana-writer -f Modelfile`.
1. **Quick try:** `python llama.cpp/convert_lora_to_gguf.py models/vana-writer --base <Qwen3.5-4B folder>`, and add `ADAPTER ./<file>.gguf`. If Ollama refuses the adapter, go to 2.
2. **Merge:** load the base and the adapter with `peft`, `merge_and_unload()`, save; `convert_hf_to_gguf.py`; `llama-quantize … Q4_K_M` (Ollama does not quantise on import); replace the `FROM` line with that file.

## Use it only if it is better
```
python -m api.writer try --rows data/bronze/adaption/heldout.jsonl --model qwen3.5:4b
python -m api.writer try --rows data/bronze/adaption/heldout.jsonl --model vana-writer --trained
```
It must be right on the first answer at least as often as the stock model, and a person must prefer 10 of its texts. Then set `writer.model: vana-writer` and `trained_with_adaption: true` in `backend/config/api.yaml`, and run `make explain`. If it is not in Ollama 3 hours before the deadline, the stock model stays and nobody says "trained by Adaption".

## Outputs (`data/bronze/adaption/`, not in git)
`rows.jsonl` · `heldout.jsonl` · `adapted_raw.jsonl` · `train.jsonl` · `state.json`

## Not built
Preference pairs, the before/after quality report on raw GBIF, and Tamil translation were planned here and are not in the code. Do not present them.
