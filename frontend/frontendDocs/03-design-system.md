# 03 — Design system (owner: FE-1)

"Night stage": a 3D night forest (stunted shola trees, far grassland hills, moon, stars, fireflies) sits behind every page; panels float over it, translucent and flat. No gradients used as decoration. One accent, firefly lime. A dark screen can wash out on a weak projector: test on the venue projector.

## 1. Colour

### 1.1 Bucket colours (validated)
Validated with `validate_palette.js`, dark mode on `#0b0f17` and `#121722` (panel colour here is `#0b1115` at 80% over the scene), all pairs: all checks pass.

| Bucket | Colour | Icon (lucide) | Label key |
|---|---|---|---|
| Known species | `#2bb39a` (teal) | `CircleCheck` | `bucket.known` |
| Unfamiliar biological | `#e4572e` (vermilion) | `Compass` | `bucket.unfamiliar` |
| Ambiguous | `#8c7be0` (iris) | `CircleHelp` | `bucket.ambiguous` |
| Noise | `#6b7280` (grey, deliberately not a hue) | `Wind` | `bucket.noise` |

Badges: 12% tint, 1px bucket-colour border, bucket-colour icon, **label in primary ink**. Colour never carries meaning alone.

### 1.2 Status colours (reserved)
good `#3fb950` · warning `#d29922` · serious `#f0883e` · critical `#f85149`, always with an icon and label.

### 1.3 Surfaces and ink
| Token | Value | Use |
|---|---|---|
| `--plane` | `#04070a` | behind the 3D scene |
| `--surface-1` | `#0b1115` | panels (`.card`: 80% opacity + blur) |
| `--mist` | `#142024` | chips, hover rows, inputs |
| `--ink-1` / `--ink-2` | `#e9efea` / `#92a39c` | text |
| `--brand-900` / `--brand-700` | `#c8e46a` | firefly lime: primary buttons (dark text), active tab, links, single-series bars |
| `--hairline` / `--axis` | `#1c272a` / `#2e3d3f` | borders, baselines |
| `--media` / `--light` | `#030507` / `#f2f6f1` | behind, and drawn over, images and spectrograms |

### 1.4 Ramps
- Sequential: one yellow-green hue, dark (low) to light (high), `#142019 → #c8e46a` (`lib/buckets.ts`).
- Spectrograms: `magma`, rendered by the backend.

### 1.5 The 3D stage
- Code-built low-poly animals (`src/three/animals.ts`), one body per group: frog, toad, bullfrog, cricket, katydid, cicada, deer, muntjac, gaur, tahr, boar, elephant, tiger, civet, wild dog, macaque, langur, squirrel, giant squirrel, lizard, monitor, skink, snake, cobra. Species map to a body by genus, then family, then common name (`src/three/bodyplan.ts`). "Not to scale" is always shown.
- While the observation's audio plays, the body moves with the live loudness (Web Audio analyser on the shared player): vocal sacs inflate, cricket and katydid wings vibrate, cicada abdomens buzz, mammals lift the head and open the jaw, the elephant raises its trunk; rings leave the mouth in the bucket colour.
- **Bucket rule, as decided by the team lead:** Known shows the species' body and name. Unfamiliar and Ambiguous show a grey see-through body of the closest group (taxonomy placement first, then the closest known species), captioned "Grey shape: the closest group (…), not an identification"; the headline stays the bucket label. Noise shows no body.
- Used on the overview hero (pick a known call and listen), every evidence board, and Soundscapes (the body follows whichever detection is under the playhead).
- A new animal is drawn from the ground up in under two seconds, as if by the projector below it. The forest runs at about 30 fps on the landing hero and half that where it is only a faint backdrop.
- three.js loads in its own chunk only when a 3D view is on screen. Under reduced motion the stage is drawn once in its final pose and the forest is still.

## 2. Typography
- **Schibsted Grotesk** for everything; headings are semibold with tight tracking (−0.03 to −0.045em).
- **IBM Plex Mono** only for IDs and coordinates.
- **Noto Sans Tamil** for Tamil. All bundled via `@fontsource`.

### 2.1 Motion
Controls respond in 150–200ms, ease-out, no bounce. One signature interaction: on the overview every observation is one dot; switching "Group by" (bucket / night / site) moves each dot to its new place, and hovering a legend entry fades the others. The decision ring on the evidence board draws to its value. Pages fade-rise in; the active tab underline slides; the 3D stage is described in §1.5.

Motion shows something the system does, and plays once:
- **Evidence being read** (`components/evidence/Scan.tsx`): a dark cover slides off a photo or spectrogram behind a bright line, then corner brackets close in on the detected animal. Used on the landing page's four example answers, on photo evidence, and in a loop on the chosen files while live analysis runs.
- **Ghost Population:** each mark starts at the change as detected and slides to the corrected change; changing the region slides every mark and re-orders the rows.
- **Re-ordering** (sites, inbox): items glide to their new place (`useFlip`).
- Entrance motion waits until its panel is on screen (`useSeen` with `data-wait`), so nothing plays unseen below the fold.
- New motion should move and fade only (`transform`, `opacity`): the 3D scene already takes most of the graphics card.

Everything stops under `prefers-reduced-motion`.

## 3. Layout
- 4px spacing grid. Content max width 1600px.
- **Shell:** one flat 64px top bar (wordmark, nine underlined tabs, search, mock and health status, language). No sidebar.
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
| `MissingModality` | `modality` | One quiet line below the evidence that exists: "No image for this observation. Its fusion weight is 0." |
| `SpectrogramView` | `src`, `meta`, `regions`, `playhead`, `attributionSrc?`, `onSeek` | Region boxes are SVG over the image; coordinates from `04` § Media |
| `AudioPlayer` | global (Zustand) | One player in the app; any clip plays through it |
| `ImageWithBoxes` | `image`, `heatmap`, `highlight?` | Zoom/pan; corner brackets with a label that keeps its size; an attention map only when the model saved one |
| `ReadPhoto`, `ReadSound`, `Brackets` | `image` / `audio`, `at` / `box` | Evidence filling a tile, read by a scan line; a playing sound runs past under the playhead |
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
- **Scatter / map:** at most 3 hues. The bucket map uses Known / Unfamiliar / Ambiguous with Noise in grey. **Colour by cluster** = the selected cluster in vermilion, everything else grey, and known anchors labelled. **Colour by hour**: use the time filter instead, never a rainbow.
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
