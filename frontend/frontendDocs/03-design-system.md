# 03 — Design system (owner: FE-1)

"Mist over the shola": a hologram of a forested Nilgiri hill, lit by a low sun and wrapped in mist, fills the landing page's first screen and shows as a band behind every page title. It scrolls away; content sits on a calm, flat, pine-dark page. **Strong colour means one of the four answers. Everything else is pine, mist and light.**

## 1. Colour

### 1.1 Bucket colours (validated)
Checked in OKLab for normal, protan, deutan and tritan vision, all pairs: the closest pair is 9 apart (unfamiliar / noise, protan), and every use also carries an icon or a label.

| Bucket | Colour | Icon (lucide) | Label key |
|---|---|---|---|
| Known species | `#27bea5` (teal) | `CircleCheck` | `bucket.known` |
| Unfamiliar biological | `#f7693b` (rhododendron) | `Compass` | `bucket.unfamiliar` |
| Ambiguous | `#a18cf0` (kurinji) | `CircleHelp` | `bucket.ambiguous` |
| Noise | `#74817c` (grey, deliberately not a hue) | `Wind` | `bucket.noise` |

Badges: 14% tint, bucket-colour border at 45%, bucket-colour icon, **label in primary ink**. Colour never carries meaning alone.

### 1.2 Status colours (reserved)
good `#5ccb74` · warning `#e0ae3f` · serious `#f0883e` · critical `#ff6b61`, always with an icon and label.

### 1.3 Surfaces and ink
| Token | Value | Use |
|---|---|---|
| `--plane` | `#080e0b` | the page |
| `--surface-1` / `-2` / `-3` | `#101a15` / `#17231d` / `#21302a` | panels / hover and floating panels / chips, tracks, pressed controls |
| `--ink-1` / `-2` / `-3` | `#f0f5f1` / `#a9b8ae` / `#819288` | text / secondary text / hints (all at least 4.5:1 where used) |
| `--brand-900` / `-700` / `-300` | `#c2f0ae` / `#a6e492` / `#dcfacf` | new leaf, the one accent: primary button / single-series marks, icons, focus / hover |
| `--hairline` / `--axis` | `#22302a` / `#40534a` | borders, baselines |
| `--media` / `--light` | `#050807` / `#f5f8f5` | behind, and drawn over, images and spectrograms |

A panel (`.card`) is one flat step lighter than the page; something that floats (`.pop`: menus, tooltips, dialogs) is one more, with a shadow. No glows and no gradients on controls. The evidence board tints the area behind its title with the colour of its answer.

### 1.4 Ramps
- Sequential: one leaf green, dark (low) to light (high), `#1c2b22 → #a6e492` (`lib/buckets.ts`).
- Spectrograms: `magma`, rendered by the backend.

### 1.5 The 3D stage
- Code-built hologram animals (`src/three/animals.ts`), one body per group: frog, toad, bullfrog, cricket, katydid, cicada, deer, muntjac, gaur, tahr, boar, elephant, tiger, leopard, cat, civet, wild dog, macaque, langur, squirrel, giant squirrel, lizard, monitor, skink, snake, cobra. Mammals are side views in points (`BEASTS`: top line, belly line and width, shoulder height = 1). Species map to a body by genus, then family, then common name (`src/three/bodyplan.ts`). "Not to scale" is always shown.
- While the observation's audio plays, the body moves with the live loudness (Web Audio analyser on the shared player): vocal sacs inflate, cricket and katydid wings vibrate, cicada abdomens buzz, mammals lift the head and open the jaw, the elephant raises its trunk; rings leave the mouth in the bucket colour.
- **Bucket rule, as decided by the team lead:** Known shows the species' body and name. Unfamiliar and Ambiguous show a grey see-through body of the closest group (taxonomy placement first, then the closest known species), captioned "Grey shape: the closest group (…), not an identification"; the headline stays the bucket label. Noise shows no body.
- Used on every evidence board and on Soundscapes (the body follows whichever detection is under the playhead; before playing, it shows who calls first).
- A new animal is drawn from the ground up in under two seconds, as if by the projector below it. The forest runs at about 30 fps on the landing page, half that behind a title, and stops once it has scrolled away.
- three.js loads in its own chunk only when a 3D view is on screen. Under reduced motion the stage is drawn once in its final pose and the forest is still.

## 2. Typography
- **Arima** (`--font-display`) for headings and large figures: soft strokes that swell like leaves, and drawn for Latin and Tamil together, so both languages look alike. Medium weight only.
- **Figtree** (`--font-sans`) for everything that is read or pressed. It has a true italic, used for every Latin species name, also inside headings.
- **Noto Sans Tamil** for Tamil running text. All bundled via `@fontsource`; no monospace face.
- Sizes come from six classes in `app.css`, never from single values: `type-hero` (landing headline, at most 66px), `type-page` (page names), `type-title`, `type-panel` (panel titles), `type-figure`, `type-figure-sm`. Body 15px, hints 13px.

### 2.1 Motion
Controls respond in 150–200ms, ease-out, no bounce. One signature interaction: on Observations every observation is one dot; switching "Group by" (bucket / time / site) moves each dot to its new place. A block with more records is wider, not taller, so any archive size fits. The decision ring on the evidence board draws to its value. Pages cross-fade; the underline in the header slides; the 3D stage is described in §1.5. A line that draws itself uses `.draw-line`, which is complete under reduced motion.

Motion shows something the system does, and plays once:
- **Evidence being read** (`components/evidence/Scan.tsx`): a dark cover slides off a photo or spectrogram behind a bright line, then corner brackets close in on the detected animal. Used on the landing page's four example answers, on photo evidence, and in a loop on the chosen files while live analysis runs.
- **Ghost Population:** each mark starts at the change as detected and slides to the corrected change; changing the region slides every mark and re-orders the rows.
- **Re-ordering** (sites, inbox): items glide to their new place (`useFlip`).
- Entrance motion waits until its panel is on screen (`useSeen` with `data-wait`), so nothing plays unseen below the fold.
- New motion should move and fade only (`transform`, `opacity`): the 3D scene already takes most of the graphics card.

Everything stops under `prefers-reduced-motion`.

## 3. Layout
- 4px spacing grid. Every page sits in `.wrap`: at most 1560px wide, 3.6% gutters.
- **Shell:** a 64px header, see-through until the page scrolls (wordmark, four menus, search, language). No sidebar.
- **Page title** (`PageTitle`): the page's name in one line with the other pages of its section, so the title is also the way to the next page. One plain sentence under it.
- **Panel** (`Card`): title, one line on how to read it (`sub`), controls on the right (`aside`). `flush` for tables.
- **Evidence board:** a 12-column grid. Media spans 8 columns; the reasoning column spans 4.
- **Breakpoints:** designed for 1920×1080 and 1366×768 (the projector worst case). Works from 390px up: rows of chips slide sideways (`.chips`), tables scroll inside their panel.

## 4. Core components (FE-1 builds these in wave 0; every screen reuses them)
| Component | Props | Notes |
|---|---|---|
| `BucketBadge` | `bucket`, `size: 'sm'\|'md'\|'lg'`, `showLabel=true` | Icon + label always; tinted background |
| `Confidence` | `p` (0–1, calibrated), `band?`, `set?: string[]` | Renders "86% · High"; set as chips "{A, B}"; if `p` is missing, shows "n/a" |
| `ClosestKnown` | `name`, `similarity`, `threshold` | "Closest known: Malabar Whistling-Thrush · 0.41 (threshold 0.62) — not a match" |
| `ModalityIcon` | `modality: 'audio'\|'image'\|'tabular'`, `present`, `weight?` | Dimmed with a strike-through when absent |
| `WeightBar` | `value` 0–1, `label` | Thin bar + number; used for fusion weights |
| `ConflictMeter` | `value` 0–1, `threshold` | A plain-language line, a bar with a threshold tick, and what both ends mean |
| `ScoreBreakdown` | `priority: PriorityBreakdown` | **Six small bars in one hue (brand-700), always in the same order**, plus the total. No categorical colours (avoids clashing with bucket colours) |
| `PriorityPill`, `PriorityMeter` | `score` 0–100 | Total only: with its name for headers, with a short bar for lists |
| `Slider`, `RangeSlider` | `value`, `onChange`, `label(s)` | Every range input; the pair has two thumbs on one track |
| `Popover` | `button`, `children` | A small panel under a button (feed filters); Escape or a click elsewhere closes it |
| `EvidenceLink` | `kind`, `href`, `label` | Links a claim to its raw evidence (clip, frame, record) |
| `MissingModality` | `modality` | One quiet line below the evidence that exists: "No image for this observation. Its fusion weight is 0." |
| `SpectrogramView` | `src`, `meta`, `regions`, `playhead`, `attributionSrc?`, `onSeek` | Region boxes are SVG over the image; coordinates from `04` § Media |
| `AudioPlayer` | global (Zustand) | One player in the app; any clip plays through it |
| `ImageWithBoxes` | `image`, `heatmap`, `highlight?` | Zoom/pan; corner brackets with a label that keeps its size; an attention map only when the model saved one |
| `ReadPhoto`, `ReadSound`, `Brackets` | `image` / `audio`, `at` / `box` | Evidence filling a tile, read by a scan line; a playing sound runs past under the playhead |
| `Skeleton`, `EmptyState`, `PanelError` | — | Every panel uses them |
| mock label | — | "Mock data" in the header whenever the data is mocked or sample data. Never remove it |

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
