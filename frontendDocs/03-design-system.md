# 03 — Design system (owner: FE-1)

Calm, scientific, field-ready. It reads well on a projector in a bright room, and colour-blind judges can tell every state apart.

## 1. Colour

### 1.1 Bucket colours (validated)
Validated with the dataviz skill's `validate_palette.js` on 19 Dec 2026, **all pairs** (needed because the Discovery map is a scatter plot):

| Bucket | Light | Dark | Icon (lucide) | Label key |
|---|---|---|---|---|
| Known species | `#00b894` (aqua) | `#00a888` | `CircleCheck` | `bucket.known` |
| Unfamiliar biological | `#6a4ce2` (violet) | `#9887ef` | `Compass` | `bucket.unfamiliar` |
| Ambiguous | `#f2a600` (amber) | `#d28e05` | `CircleHelp` | `bucket.ambiguous` |
| Noise | neutral `#9c9c9c` | neutral `#5c5c5c` | `Wind` | `bucket.noise` |

Results:
- **Light, on `#ffffff`:** lightness, chroma, colour-blind separation (worst ΔE 11.8) and the normal-vision floor (ΔE 23.8) all **PASS**. Contrast **WARN**: aqua 2.54:1 and amber 2.05:1 are below 3:1. So the relief rule applies: bucket colour never carries meaning alone, and badges and charts always show the label or icon.
- **Dark, on `#191919`:** **all checks pass** (worst colour-blind ΔE 11.1; normal 21.1; contrast ≥ 3:1).

Noise is deliberately a neutral grey, not a hue. It is "the background" of the data and recedes. In scatter plots, noise points are drawn first, smaller, at 50% opacity.

**Badge style:**
- a tinted background (bucket colour at 12% over the surface)
- a 1px bucket-colour border
- a bucket-colour icon
- the **label in primary ink** (text never wears a bucket colour)

### 1.2 Status colours (Data health only, reserved)
| Role | Hex | Icon |
|---|---|---|
| good | `#0aac23` | `CircleCheck` |
| warning | `#fbb315` | `TriangleAlert` |
| serious | `#f18a59` | `OctagonAlert` |
| critical | `#dc3c3d` | `CircleX` |

Status colours are never used for buckets or series. Warning `#fbb315` is close to the Ambiguous amber, so the two never appear without their own icon and label.

### 1.3 Brand and chrome
| Token | Light | Dark | Use |
|---|---|---|---|
| `--brand-900` | `#173f33` | `#0f2a22` | Sidebar, headings accent |
| `--brand-700` | `#2f6b55` | `#5fa287` | Primary buttons, links, focus ring |
| `--plane` | `#f6f8f7` | `#0b0b0b` | Page background (shola mist) |
| `--surface-1` | `#ffffff` | `#191919` | Cards, chart surface |
| `--ink-1` | `#191919` | `#efefef` | Primary text |
| `--ink-2` | `#666666` | `#9c9c9c` | Secondary text, axis ticks, legends |
| `--hairline` | `#e7e7e7` | `#303030` | Gridlines, dividers |
| `--axis` | `#c2c2c2` | `#474747` | Baselines |
| `--border` | `rgba(11,11,11,.10)` | `rgba(255,255,255,.10)` | Card rings |

Light theme is the default (it reads better on projectors). Dark is optional (P2) and uses the dark column above. It is a deliberate set of colours, not an automatic inversion.

### 1.4 Ramps
- **Sequential (heatmaps, densities):** the dataviz blue ramp, light→dark: `#cce3fd #9dc8f7 #6aabf1 #338ced #2370cd #1757ac #0e3d7e`. One hue only; never a rainbow.
- **Spectrograms:** `magma`, rendered by the backend into the image. The frontend never recolours spectrograms.
- **Diverging (e.g. "more or fewer detections than usual"):** blue `#257de0` ↔ red `#ec4647`, with a grey midpoint `#efefef`.

### 1.5 Tailwind v4 tokens (`web/src/styles/tokens.css`)
```css
@theme {
  --color-brand-900: #173f33;  --color-brand-700: #2f6b55;
  --color-plane: #f6f8f7;      --color-surface-1: #ffffff;
  --color-ink-1: #191919;      --color-ink-2: #666666;
  --color-hairline: #e7e7e7;   --color-axis: #c2c2c2;
  --color-bucket-known: #00b894;      --color-bucket-unfamiliar: #6a4ce2;
  --color-bucket-ambiguous: #f2a600;  --color-bucket-noise: #9c9c9c;
  --color-status-good: #0aac23; --color-status-warning: #fbb315;
  --color-status-serious: #f18a59; --color-status-critical: #dc3c3d;
  --font-sans: "Inter", "Noto Sans Tamil", system-ui, sans-serif;
  --font-mono: "JetBrains Mono", ui-monospace, monospace;
  --radius-card: 10px; --radius-control: 6px;
}
[data-theme="dark"] { /* dark values from the tables above */ }
```
`web/src/lib/buckets.ts` exports the same values for ECharts (which can't read CSS variables directly), plus icon and label key. **That file is the only place chart code gets bucket colours from.**

## 2. Typography
- **Typefaces:**
  - **Inter** for all UI.
  - **JetBrains Mono** for IDs, coordinates and table numbers.
  - **Noto Sans Tamil** for Tamil.

  All three are bundled via `@fontsource/*`; no Google Fonts.
- **Scale (px):** 12 caption · 14 body · 16 emphasis · 20 section title · 24 page title · 32 hero number. Presentation mode scales the root to 18px.
- **Numerals:** use `tabular-nums` only in table columns and axis ticks. Hero numbers keep proportional figures.

## 3. Layout
- 4px spacing grid. Content max width 1600px.
- **Shell:** 240px left nav (collapsible to 64px) + a 56px top bar.
- **Evidence board:** a 12-column grid. Media spans 8 columns; the reasoning column spans 4.
- **Breakpoints:** designed for 1920×1080 and 1366×768 (the projector worst case). Usable at 1280. Mobile is not a goal.

## 4. Core components (FE-1 builds these in wave 0; every screen reuses them)
| Component | Props | Notes |
|---|---|---|
| `BucketBadge` | `bucket`, `size: 'sm'\|'md'\|'lg'`, `showLabel=true` | Icon + label always; tinted background |
| `Confidence` | `p` (0–1, calibrated), `band?`, `set?: string[]` | Renders "86% · High"; set as chips "{A, B}"; if `p` is missing, shows "n/a" |
| `ClosestKnown` | `name`, `similarity`, `threshold` | "Closest known: Malabar Whistling-Thrush · 0.41 (threshold 0.62) — not a match" |
| `ModalityIcon` | `modality: 'audio'\|'image'\|'tabular'`, `present`, `weight?` | Dimmed with a strike-through when absent |
| `WeightBar` | `value` 0–1, `label` | Thin bar + number; used for fusion weights |
| `ConflictMeter` | `value` 0–1, `threshold` | Bar with a threshold tick and a plain-language line |
| `ScoreBreakdown` | `priority: PriorityBreakdown` | **Six small bars in one hue (brand-700), always in the same order**, plus the total. No categorical colours (avoids clashing with bucket colours) |
| `PriorityPill` | `score` 0–100 | Total only, for headers and lists |
| `EvidenceLink` | `kind`, `href`, `label` | Links a claim to its raw evidence (clip, frame, record) |
| `MissingModality` | `modality`, `reason?` | "No image for this observation — fusion weight 0" |
| `SpectrogramView` | `src`, `meta`, `regions`, `playhead`, `attributionSrc?`, `onSeek` | Region boxes are SVG over the image; coordinates from `04` § Media |
| `AudioPlayer` | global (Zustand) | One player in the app; any clip plays through it |
| `ImageWithBoxes` | `src`, `boxes`, `quality`, `heatmapSrc?` | Zoom/pan; box labels in primary ink on a surface chip |
| `Skeleton`, `EmptyState`, `PanelError` | — | Every panel uses them |
| `MockRibbon` | — | Fixed "MOCK DATA" ribbon whenever MSW is active |

## 5. Copy rules
1. **Headlines by bucket:**
   - Known → "{Common name}" + *Scientific name* + `Confidence`.
   - Unfamiliar → "Unfamiliar biological signal" + `ClosestKnown`.
   - Ambiguous → "Ambiguous — needs review" + "Candidates: A or B" + "Would resolve: {longer recording | clearer photo | second modality}".
   - Noise → "Environmental noise: {rain | wind | stream | engine | empty frame}".
2. **Never write** "unknown species X", "probably", or a species name as the headline of an Unfamiliar or Ambiguous item.
3. **Number formats:**
   - percent: 0 decimals ("86%")
   - similarity: 2 decimals ("0.41")
   - elevation: "2,236 m"
   - time: local IST, 24 h ("05:42")
   - date: "19 Dec 2026"
   - durations: "4 min 12 s"
4. **Model-written text is always labelled:** explanations show "Written with Adaption, checked against the data".
5. **Tamil** uses the same keys. If a Tamil string is missing, show English. Never show a raw key.

## 6. Charts (rules from the dataviz skill, applied to this app)
- **Pick the form first:**
  - trends → lines
  - parts of a whole per modality → stacked bar (2px gaps)
  - elevation × month → heatmap (sequential blue)
  - per-item score → small multiples
- **One y-axis per chart.** Two measures → two charts.
- **Scatter / map:** at most 3 hues. The bucket map uses Known / Unfamiliar / Ambiguous with Noise in grey. **Colour by cluster** = the selected cluster in violet, everything else grey, and known anchors labelled. **Colour by hour**: use the time filter instead, never a rainbow.
- **Marks:** 2px lines, markers ≥ 8px, 4px rounded bar ends at the baseline, 2px surface gap between stacked segments, recessive grid.
- **Labels:** a legend for ≥ 2 series, plus direct labels for ≤ 4. Every chart has hover tooltips and a "Table" toggle.
- **Colour follows the entity:** filtering never repaints the remaining series.
- **Before calling a chart done:** render it and look at the screenshot (label collisions, overflow).

## 7. Motion and feedback
- **Transitions:** 150–200 ms ease-out, no bouncing.
- **Live analysis:** stages tick in as they complete; the spinner shows only on the active stage.
- **Reduced motion:** respect `prefers-reduced-motion` (no animated transitions; the story mode spotlight jumps instead of gliding).

## 8. Accessibility
- **Contrast:** AA for text (≥ 4.5:1 body, ≥ 3:1 large).
- **Focus:** a visible focus ring (2px brand-700 + 2px offset).
- **Keyboard:**
  - feed: `j`/`k`/`Enter`/`Space`
  - story: `←`/`→`/`Esc`
  - inbox: `j`/`k`/`s` (status)
- **Screen readers:** icon buttons have `aria-label`; charts have a table view; live analysis stages announce through `aria-live="polite"`.
- **Target:** Lighthouse accessibility ≥ 90 on every P0 route.
