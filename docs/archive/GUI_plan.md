# GUI PLAN and TODO

Plan to extend the in-browser GUI for the rheology library so non-expert researchers can drive the full pipeline (sample management → MC import → CRS → fitting → data-driven analysis) from one page.

GUI files live in [src/GUI/](src/GUI/). Backend is Flask (singleton `RheologyAnalysis`); frontend is vanilla JS + Plotly. Current state (May 2026): roster + MC/CRS plots + single-specimen fitting work; everything below is the next pass.

---

## Recently shipped

- **Sample-average legend label** — the legend now shows the sample's `label` property (e.g. `WB100-40`) instead of the raw sample name. Per-specimen entries still use the specimen name (unique identifier). Helper: `sampleDisplayName()` in [app.js](src/GUI/static/app.js); used by the two `pushBand` callers in `renderMCPlot` / `renderCRSPlot`.

---

## TODO

Items grouped by area and ordered by ROI (cheap-and-noticeable first, big reworks later).

### 1. Samples pane: drop the overlay mode

**Why now**: the recently-added "pin / float" toggle lets the samples pane overlay plots and modeling. The user dislikes that — occluded content is worse than a wider plot.

**Plan**: collapse the state machine from `(open|closed) × (pinned|floating)` down to just `(open|closed)`:
- **Open** — pane occupies its grid column (default).
- **Closed** — pane hidden, plots/modeling expand into the freed column; the existing vertical `▶ Samples` tab on the left edge is the only handle to re-open.

"Stick out" is already served by that reopen handle; a separate floating mode isn't needed.

**Edits**: drop `.grid.samples-floating` rules in [style.css](src/GUI/static/style.css); drop `#samples-pin` from [index.html](src/GUI/static/index.html); simplify `wireSamplesPaneToggle` in [app.js](src/GUI/static/app.js) (no `pinned` variable, no resize for that path).

### 2. Properties pane: more vertical room

**Why now**: tiny CSS change, immediate quality-of-life win. Today the dock is `max-height: 30%` and clips when a sample has more than ~5 properties.

**Plan**:
- Replace `max-height: 30%` on `.properties-dock` with `flex: 1 1 0` and give `.samples-list` `flex: 2 1 0`. The dock then grows to fill leftover height, and the list keeps a 2:1 default split.
- Stretch goal: a draggable resize handle between list and dock (1-line vertical bar with `cursor: row-resize`).

**Edits**: [style.css](src/GUI/static/style.css) only.

### 3. File menu rework: paths editor + Save + Load

**Why now**: currently File shows read-only paths; Save is a separate top-level menu; there is no Load. Researchers should be able to open a decon dump and switch data folders without restarting.

**Plan**:
- Merge **Save** into **File**. Items under File: `Reload page` · `Edit folder paths…` · `Save decon dump…` · `Load decon dump…` · `Reload settings from file`.
- **Edit folder paths…** — modal with one text input per editable folder (`MC_folder`, `CRS_folder`, `raw_data_folder`, `deconvoluted_samples_folder`, `plot_folder`). On apply: persist to `analysis_parameters.dat`, rebuild the singleton via `_build_analysis()`, push a `roster_refreshed` SSE event so the frontend re-fetches `/api/samples` and clears `state.cache`.
- **Load decon dump…** — prompt for suffix (default `''`), backend calls `analysis.persistence.load(suffix=…)`, emits `roster_refreshed`.

**Backend**:
- `PATCH /api/config/paths` — body keyed by folder name. Validates each is a directory (or unchanged). Rewrites the matching keys in `analysis_parameters.dat`, rebuilds singleton.
- `POST /api/persistence/load` — body `{ "suffix": "" }`. Calls `RheologyPersistence.load`.

**Frontend**: extend `onMenuFile`, retire `onMenuSave` / `#menu-save`. Wire the `roster_refreshed` handler in `handleEvent`.

### 4. Settings menu: editable ReSpect knobs + recalculate CRS

**Why now**: currently the Settings popover is informational only. Tuning ReSpect parameters (`ns`, `FreqEnd`, `SmFacLam`, `lamC`, `lam_min`, `lam_max`) and recomputing the spectrum is a core workflow — doing it via the GUI would let people stop editing the .dat by hand.

**Plan**:
- Replace the read-only popover with an editable form (one numeric input per knob).
- Two action buttons: **Apply** (in-memory only) and **Apply + Save to file** (also writes through to `analysis_parameters.dat`).
- **Recalculate CRS** button — drops every specimen's `crs_data` and reruns `CRSPipeline.MC_to_CRS` with the new knobs. Defaults to "all samples"; offer a "selected samples only" option using the same selection rules as the bulk editor (see §5). Reuses the existing `crs_progress` / `crs_loaded` SSE events for live progress.

**Backend**:
- `PATCH /api/config/respect` — accepts a subset of the knob keys; optional `?persist=true` to also write the .dat.
- `POST /api/recalculate_crs` — body `{ "samples": [...] | null }`. Clears `sp.crs_data` for the targeted specimens, then re-runs `_compute_crs_for(sample)` per sample (same lock as warmup). After completion, push `crs_cache_invalidated` so the frontend purges its CRS cache entries.

**Frontend**: rebuild `onMenuSettings` around the form; add the recalc action; cache invalidation in `handleEvent`.

### 5. Properties spreadsheet (Excel-style bulk editor)

**Why now**: the side dock handles one sample at a time. Researchers routinely want to:
- set the same value on many samples at once (`series = "PEG"` across a batch),
- give *different* values per sample to the same key (e.g. a measurement `T = 30, 40, 50, …` °C column where every sample has its own value),
- scan the whole dataset to spot which samples are missing a label or a Tg.

None of those fit a single-cell modal — they need a tabular view with direct cell edits and block-apply gestures. Currently the only workable path is to hand-edit `sample_list.dat`, which is fragile.

**Shape**: a spreadsheet — rows = samples, columns = property keys — opened in a full-width overlay from a new top-bar **Properties…** button. The single-sample side dock is unchanged; this is the "see and edit everything at once" view.

**Table**:
- **Rows**: every sample in the roster. Filter box at top — substring-matches name, label, and property values, so you can isolate e.g. all samples in `series=PEG`.
- **Sticky left column**: sample name (read-only), with a row-checkbox for selection.
- **Property columns**: union of every key in the roster. `label` first, then alphabetical. Each column header has a `⋯` menu: `Rename column`, `Delete column (every sample)`, `Hide`.
- **`+` column header**: prompts for a new key; appears as an empty column. Editing any cell creates the property on that sample.
- **Cells**: `contenteditable`; commit on blur / Enter; Esc reverts. Empty cell ≡ property absent on that sample (not stored). Clearing an existing cell triggers a *delete*, not a set-to-empty, so the .dat stays clean.

**Excel-style block gestures** — what makes this faster than N modal trips:
- **Range selection** — click a cell, shift-click another to select a rectangular block. Standard cell-selection visuals (blue border, highlighted headers).
- **Fill down / fill up** — `Ctrl+D` / `Ctrl+U` copies the top (or bottom) value through the selection. Works for a single column or a multi-column block (copies row-wise).
- **Paste from clipboard** — TSV from Excel/Sheets pastes into the selected anchor cell; the incoming block expands across columns and down rows. Header row is autodetected if the first row matches existing column names.
- **Copy** — `Ctrl+C` on a range yields TSV for round-tripping back to Excel.
- **Per-column header action `Set on filtered rows…`** — type a value once, applied to every visible row in that column. The closest analogue to the original "modal" idea, but in-place.
- **Numeric series fill** — when the selected anchor is numeric, the fill-down menu offers `Linear (start → end)` and `Arithmetic step` (e.g. `30, 40, 50…` for a temperature column).

**Visual feedback**: dirty cells get a yellow left-border until the PATCH commits; cell briefly flashes green on success. Validation or write failures leave a red border + tooltip with the server message. A small badge in the overlay header tracks `N unsaved` / `N pending`.

**Backend** — one batched endpoint, `PATCH /api/samples/properties`:

```json
{ "ops": [ { "sample": "FF_137A_NP", "set": { "Tg": "215", "T_meas": "40" }, "delete": ["junk_key"] }, ... ] }
```

Single .dat rewrite per request, regardless of batch size. Reuses `parse_property_value` and `_sync_roster_to_disk()`. Returns the affected sample summaries so the frontend can merge them in without a full roster refetch. Cell edits are debounced (~300 ms) on the frontend and shipped in batches to keep block-paste operations to one round-trip.

**Frontend**: a new `bulk-editor.js` rendered into a full-pane overlay (z-index above the grid; dim backdrop). Reuses the existing `properties_updated` SSE event for cross-tab consistency.

**Out of scope for this pass** (good follow-ups, not blockers): column type inference (string / number / bool) with per-type editors; per-cell undo history; exporting the visible table as CSV; column reordering by drag.

### 6. Top-bar visual polish

**Why now**: small, deferrable, but the current bare text buttons read as plain `<button>` rather than as a top-level navigation. Once the menus actually do useful things (§3, §4), they deserve to look the part.

**Plan**:
- Give menu buttons a permanent 1px border and a subtle inset background gradient so they read as buttons at rest, not just on hover.
- Inline-SVG (or Unicode) icon next to each label: 📂 File · ⚙️ Settings · 👁 View. (Save and the per-icon set will compress once §3 merges Save into File.)
- "Active" state when a popover is open — accent border + soft background fill — so the user knows which menu they opened.
- Slight drop-shadow + 4px rounded corners on the topbar; tighten popover row padding.

**Edits**: [style.css](src/GUI/static/style.css) for the bulk of it; a small `data-active` toggle in [app.js](src/GUI/static/app.js)'s `openMenuPopover` for the active state.

---

## Cross-cutting follow-ups

Surface area shared by §3 and §4:

- **SSE roster refresh** — when the singleton is rebuilt (paths change) or a decon dump is loaded, the frontend must refetch `/api/samples`, clear `state.cache`, and re-render. Add a `roster_refreshed` event and a single handler that does all three.
- **Plot cache invalidation** — when ReSpect knobs change, every cached `*.crs` and `avg||*.crs` entry is stale. The `crs_cache_invalidated` handler should purge these, leaving MC entries intact.

---

## Out of scope (for now)

- Authentication / multi-user. Backend stays single-tenant on localhost.
- Cancel-fit / pause-fit. The fit loop in `MCCRSFitting` is synchronous; cancellation needs cooperative checkpoints — defer.
- Export to PNG/Origin via the GUI. The existing `RheologyExporter` flow is fine via CLI for now.
- DSC integration. Per CLAUDE.md, the DSC submodule is currently broken and excluded from refactors.
