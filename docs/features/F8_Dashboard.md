# F8 — Interactive Biodiversity Intelligence Dashboard

**PS2 section:** 5

## Pages (each maps to a required PS2 view)
| Page | PS2 view | Content |
|---|---|---|
| Overview | Biodiversity trends | KPIs (observations, species, unknowns, noise %), richness per site, activity over time |
| Species results | Species recognition | Filterable table: decision, species/taxon, confidence, modalities |
| Audio explorer | Acoustic signals & spectrograms | Waveform + spectrogram + playback, event boxes, saliency overlay |
| Camera-trap gallery | Camera-trap observations | Frames with boxes, Grad-CAM toggle, quality badges |
| Unknown clusters | Unknown biological clusters | UMAP scatter coloured by cluster; click → play/view members; cluster profile; bio vs artefact tag |
| Ecology | Ecological correlations | Site map, species × hour heatmap, co-occurrence, weather correlation |
| Investigation queue | Confidence & priorities | Ranked unknown/unusual observations with priority-factor bars and evidence cards |
| Model report | Evaluation | Ablation table, leave-classes-out results, calibration diagram, conformal coverage |
| **Discovery Loop** | (differentiator) | Label 3–5 cluster examples → train → retro-scan → new detections on map/timeline |
| **Robustness Lab** | (differentiator) | Sliders: noise SNR, blur, drop modality, remove location → live change of sets, weights, decision |
| **Ecosystem Pulse** | (differentiator) | Per-site richness, unknown-rate, NDSI/ACI, anthropophony alerts |
| **Discovery Dossier** | (differentiator) | One-click HTML/PDF report for a candidate taxon |

## Tech choice
- **Backend:** FastAPI serving precomputed results (Parquet/SQLite) + on-demand inference for an uploaded file.
- **Frontend:** Streamlit for speed (MVP). React + Plotly only if time allows.
- **Live demo:** upload a new audio clip/image → it goes through the full pipeline → appears with its evidence card.

## MVP / stretch
- MVP: all 8 pages on precomputed results + upload demo.
- Stretch: scientist feedback (confirm/reject/label cluster) written back to the store.
