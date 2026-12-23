# 06 — Story script (the 3-minute demo)

Story mode (`?story=1`) walks judges through one discovery from raw signal to scientist's decision. Steps live in `frontend/web/src/features/story/script.json` (example: `story-script.example.json` in this folder), so the team can rewrite the narrative without touching code. **Hero items are chosen from real results at H17** — until then the script points at fixture IDs.

## The narrative: "A strange call at dawn"
| # | Route (deep link) | Spotlight | Caption (≤ 25 words, read aloud) | Requirement shown |
|---|---|---|---|---|
| 1 | `/observations` | KPI row + bucket split | "Every night the Nilgiris record thousands of sounds and frames. Most are wind, rain or empty frames — the system sorts them first." | A, E, §5 |
| 2 | `/feed?bucket=unfamiliar` | Top row of the feed | "These are signals that are clearly biological, but match no species we know. We refuse to force a label on them." | E |
| 3 | `/obs/{HERO_OBS}` | Decision card + `ClosestKnown` | "Closest known is the Malabar Whistling-Thrush at 0.41 similarity — far below our 0.62 threshold. So: unfamiliar, not misclassified." | E, F |
| 4 | `/obs/{HERO_OBS}` (isolated audio playing) | Spectrogram + Raw↔Isolated toggle | "Here is what the model actually heard, with rain removed. The highlighted band drove the decision." | B, F |
| 5 | `/discover/{HERO_CLUSTER}` | Cluster card + recurrence sparkline | "It is not a one-off: the same call recurs on three nights at two sites above 2,200 metres." | D |
| 6 | `/obs/{HERO_OBS}?whatif=image_off` | What-if panel | "Take away the camera, or blur it, and the evidence fuses differently — live, in the browser. Missing data never breaks it." | C |
| 7 | `/inbox` | Rank #1 + `ScoreBreakdown` | "That makes it the top investigation priority: novel, recurring, in a range where it was never recorded, near threatened relatives." | F |
| 8 | `/obs/{HERO_OBS}?lang=ta` | Explanation panel in Tamil | "Explanations are written with Adaption — in English and Tamil, for the forest staff who will go and look." | F, sponsor |
| 9 | `/trust` | Metric tiles + threshold slider | "And we measured it honestly: species we hid from the model are caught as unknown at this rate, on data it never saw." | evaluation |

Nine steps, about 20 s each ≈ 3 minutes. Keep step 6 only if the what-if feature shipped; otherwise skip to 7.

## Choosing hero items (H17, whole team, 15 minutes)
- `HERO_OBS`: an Unfamiliar observation from a **test-unknown** species with a clean spectrogram (SNR ≥ 10 dB), an image if possible, and an ecology flag.
- `HERO_CLUSTER`: its cluster, ≥ 3 nights and ≥ 2 sites, high purity, low artefact probability.
- Check that the caption numbers match the real data on screen. **Never** use mock items in the demo.
- Pick a backup hero in case the first one looks worse on the projector.

## Rules
- Each step sets the app state through the URL only (deep link) — no hidden clicks.
- `→`/`Space` next, `←` back, `Esc` exit; a step counter "3 / 9" bottom-right.
- Works in the snapshot build (no backend).
- The presenter can leave story mode at any step and click around freely, then press `S` to resume.
