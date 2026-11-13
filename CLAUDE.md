# Exoplanet Habitability Project

## Goal
Use real data from the NASA Exoplanet Archive (Planetary Systems Composite Parameters
table, `pscomppars`) to find exoplanets that could potentially have liquid water on their
surface: rocky planets inside the habitable zone. Then check the results against NASA-linked
research:
- the Kopparapu et al. (2014) habitable zone model (temperature-dependent boundaries),
- the NASA Habitable Worlds Observatory (HWO) ExEP Precursor Science Stars list,
- Bohl et al. (2026), "Probing the Limits of Habitability: A Catalogue of Rocky Exoplanets
  in the Habitable Zone" (arXiv 2501.14054).

## Folder layout
```
data/raw/          untouched archive downloads, dated filenames, COMMITTED for reproducibility
data/large/        files over 50 MB (git-ignored; none expected)
data/processed/    cleaned tables and candidate lists
notebooks/         exoplanet_habitability.ipynb (main work; must also open in Google Colab)
src/physics.py     reusable physics functions (insolation, luminosity, T_eq), tested
tests/             pytest tests for src/
figures/           every plot saved as PNG
outputs/           final CSV deliverables (candidate table, Phase 6 comparison table)
```

## Working rules
1. Start each phase in plan mode; show the plan and wait for approval before writing files.
2. Work one phase at a time. At the end of each phase: show key outputs, summarize what we
   learned in 3-5 bullets, make a git commit, then wait for the user to say "next".
3. After every filter, print how many planets remain so the funnel is visible.
4. When a scientific threshold is a judgment call, state the value chosen, its source, and
   one alternative.
5. Never invent column names, table names, or scientific constants. Check the archive's
   documentation or the source paper, and say so when unsure.
6. Before deleting or overwriting any existing file, show what will change and wait for
   confirmation.
7. Commit messages: a specific summary line (e.g. "Phase 3: compute stellar flux, habitable zones,
   and candidate table") plus a short body listing the main changes. Every phase summary shows the
   commit hash next to the full commit message. Reword only unpushed commits, and only after showing
   the plan. No attribution trailers (Co-Authored-By, Claude-Session) in commit messages.
   The repo is public at https://github.com/anshulsin15jn-boop/exoplanet-habitability (remote `origin`):
   everything up to 78d392b is pushed, so never rewrite or force-push that history.
8. Before any code that uses a new concept, explain the concept in 2-3 plain sentences, and avoid
   linear algebra in explanations. Prefer clear, readable code over clever code.
9. CI: `.github/workflows/tests.yml` runs pytest on Python 3.11 + pandas 2 and Python 3.14 + pandas 3 for every
   push and pull request. Push changes to a branch first; move `main` only after that run passes.
10. The notebook's first code cell (tag `colab-setup`) clones the repo and installs packages only inside Google
   Colab; `tests/test_colab_cell.py` checks it does nothing elsewhere. Keep it the first code cell.

## Data rules
- Download from the archive's TAP API once; save the raw CSV in `data/raw/` with the download
  date in the filename. Afterward, load from that file instead of calling the API again.
- Commit every raw snapshot (the archive updates over time). Never overwrite an existing
  snapshot; a new download gets a new date. Files over 50 MB go in `data/large/` instead.
- Downloads are written to a `*.part` file and renamed when complete (`*.part` is git-ignored).
- Code creates the folders it needs (`mkdir(parents=True, exist_ok=True)`).
- Drop rows only for the columns a given step actually needs (never a blanket `dropna()`).
- The pscomppars snapshot has the user's 16 columns plus 3 source columns (user approved):
  `pl_rade_reflink` and `pl_insol_reflink` contain "Calculated Value" when the archive computed
  the number (radius from mass via Chen & Kipping 2017; insolation from L/a^2), and
  `pl_bmassprov` is one of Mass / Msini / Msin(i)/sin(i) / M-R relationship.
- `src/archive.py` has `download_tap_csv`, `download_file` (non-TAP files, writes a `.source.txt`
  citation/licence note) and `latest_snapshot`; reuse them for every download.

## Rocky classification rules (Phase 2, user approved; code in `src/rocky.py`)
- Impossible values (<= 0 for sizes/masses/orbits/temps/distance/insolation; eccentricity outside
  [0, 1)) become NaN; rows are never dropped for them.
- `rocky_path`: microlensing -> `excluded` (user decision); measured radius (reflink not
  "Calculated Value") -> `measured radius`; else measured mass (Msini, Mass, Msin(i)/sin(i)) ->
  `mass only` (renamed from "minimum mass"; estimated radius ignored; `mass_type` = minimum/true); else `excluded`.
- `rocky_label`: radius path R <= 1.6 rocky (Rogers 2015), 1.6 < R <= 2.0 possibly rocky,
  > 2.0 not rocky (2.0 from Bohl et al. 2026 Sec. 1 and 3); mass path M <= 5 possibly rocky,
  > 5 not rocky (Bohl et al. Sec. 1 and 3). Mass-path planets are never "rocky".
- **Circularity rule:** a mass with `pl_bmassprov == "M-R relationship"` is never used to support,
  confirm, or change a rocky label (it equals the Chen & Kipping formula applied to the radius).
- Bohl et al. used NEA default values (2025-12-20) with Gaia DR3 stellar updates, not pscomppars.
- Figures use `src/plot_style.py` (`apply_style()`, fixed series color order, `teff_colormap()` diverging
  red-neutral-blue centered on 5772 K). Label points with `src/plot_labels.annotate_without_overlap` and
  assert `not text_boxes_overlap(...)` (it redraws first; Annotation extents include leader lines, so it
  measures text only).
- Figures so far: `radius_histogram.png`, `insolation_comparison.png`, `radius_vs_insolation.png`,
  `teff_vs_insolation_hz.png`. Mass-only candidates are drawn hollow at the archive's estimated radius.

## Energy and habitable zone rules (Phase 3, user approved; code in `src/physics.py`, `src/habitable_zone.py`)
- L = 10**st_lum, else R^2 (Teff/5772)^4. S = L/a^2; final `insol` = archive `pl_insol`, gaps filled by ours.
- Flux overrides (user approved): `data/processed/flux_overrides.csv` (planet, original_flux, corrected_flux,
  source, reason) replaces `insol` in Phase 3 after the gap fill; the original stays in `insol_original` and the
  source text in `flux_override`. The notebook asserts the archive value still equals original_flux and re-derives
  each corrected value from `data/raw/ps_solutions_check_*.csv`. Current: GJ 682 b 0.3125 -> 0.9284,
  Kepler-441 b 0.21 -> 0.2747 (self-consistent L and Kepler's-law orbit, not Bohl's values, to avoid circularity).
- T_eq uses T0 = (1361 / 4 sigma)^0.25 = 278.3 K (IAU 2015 B3 + CODATA), not the brief's 278.6 K (S0 = 1367).
- `flux_orbit_avg` = S / sqrt(1 - e^2) only when e is measured (`pl_orbeccenlim == 0`, has uncertainty,
  0 <= e < 1). `hz_flux` = orbit-averaged where available, else S (Bohl Sec. 2 treats upper limits as e = 0).
- HZ zones: simple windows (K14 solar values, ignore Teff); K14 conservative (Runaway Greenhouse 1 Me /
  Max Greenhouse) and optimistic (Recent Venus / Early Mars), K14 Table 1; Bohl empirical = Kopparapu 2013
  Table 3 RV/EM (reproduces Bohl Table 1); Bohl 3D = Ramirez & Kaltenegger 2018 Table 2 "Leconte" inner edge
  + K13 Early Mars (known: ~0.08-0.12 higher than Bohl's printed 3D values for M dwarfs).
- Strict Teff range 2600-7200 K (user decision): outside -> "outside model range", never extrapolated.
- Candidates (`data/processed/hz_candidates.csv`, 49): rocky or possibly rocky AND (`hz_k14_optimistic ==
  "inside"` OR star outside 2600-7200 K but inside K14 optimistic limits evaluated at the nearest valid Teff,
  `clamp_teff`). The clamped extras (TRAPPIST-1 d/e/f/g) are kept with a `model_range_caveat` (user decision).
- Second 3D zone `hz_bohl_3d_interp`: linear interpolation of Bohl's printed `3DinnerFluxLimit` and
  `outerFluxLimit` vs stellar Teff from their Zenodo Table 1 (`data/raw/bohl2026_table1_*.csv`, CC-BY-4.0);
  outside 2566-5599 K -> "outside model range". Recovers their 24 planets from their own fluxes.
  Their CSV cites the 3D limit as Leconte 2013 + Ramirez & Kaltenegger **2014** (not 2018).
- Candidate selection uses `hz_flux`; switching to circular flux changes 0 planets in every zone.
- Post-Bohl flags from `ps` table snapshot (`data/raw/ps_dates_*.csv`): `new_since_bohl` (earliest
  releasedate > 2025-12-20), `updated_since_bohl` (latest rowupdate > 2025-12-20), `after_bohl_cutoff` (either).
- **Phase 6 rule (user decision):** set aside ONLY `new_since_bohl` planets (157). Planets that were only
  `updated_since_bohl` stay in the comparison and are flagged as a possible reason for disagreement.
- Match planet names with Bohl et al. by lowercase + collapsed spaces (`normalize_name`).
- Default-solution check (done in Phase 6): GJ 682 b composite L (Tuomi 2014) is 3.4x below its own R/Teff ->
  Bohl's flux more trustworthy; Kepler-1649 c Vanderburg 2020 is self-consistent (0.75) -> ours more
  trustworthy (Bohl likely used the KOI-table a = 0.0649 AU; inference); Kepler-441 b Torres 2015 a = 0.64 AU
  contradicts Kepler's law (0.569 AU) -> Bohl's ~0.27 more trustworthy.

## Clustering rules (Phase 5, user approved; code in `src/clustering.py`)
- Cluster only measured-radius planets with all four features (4,622): log10 radius, log10 `hz_flux`,
  log10 period, raw Teff (brief); StandardScaler; KMeans `n_init=10`, `random_state=0`; stability checked
  with adjusted Rand index over seeds 0-4. Clusters renumbered by median flux (hottest = 0).
- Main `cluster` uses k = 4 (best silhouette tie, stable); `cluster_k6` kept for comparison. k >= 5 always
  isolates KOI-55 b/c (27,730 K star).
- Similarity to Earth: `similarity_4feat` = 1 / (1 + distance) in scaled space; `esi` = PHL simplified ESI
  (Dabhade et al. 2025, arXiv:2512.00899 eq. 7; user-supplied, verified). Ranks: `rank_4feat`, `rank_esi`.
  Output: `data/processed/planets_clustered.csv`.
- Cluster plots: 3 hues + dark neutral for the giants, plus marker shapes (4 hues fail the all-pairs check).
- Cluster overlap with Bohl et al. is 'consistent, not independent confirmation': flux and Teff define the HZ
  and are clustering features. Seed stability for k >= 5 is fragile (one flux fix moved k=5 from 0.54 to 0.95).

## Code rules
- Keep notebook code compatible with Google Colab's Python (about 3.11-3.12): no 3.13+ only syntax.
- Code must run on pandas 2.x (Colab) and 3.x (local). Assign with `df.loc[mask, "col"] = ...`
  (never chained assignment), use `.copy()` for subsets we modify later, and never select text
  columns with `select_dtypes(include="object")`. When output differs between versions, add a
  one-line note pointing to the notebook's "pandas 2 vs pandas 3" cell.
- At the end of each phase, run the notebook in both `.venv` (pandas 3) and `.venv-pandas2`.
- The notebook adds the project root to `sys.path` so `from src import physics` works.

## How to run (Windows)
```
.venv\Scripts\activate
python -m pytest
jupyter nbconvert --to notebook --execute notebooks/exoplanet_habitability.ipynb --output-dir outputs/_run
```
Set up from scratch: `py -3.14 -m venv .venv` then `pip install -r requirements.txt`
(`requirements-lock.txt` holds the exact tested versions).

pandas 2 check environment:
```
py -3.14 -m venv .venv-pandas2
.venv-pandas2\Scripts\python -m pip install -r requirements.txt "pandas>=2.0,<3"
.venv-pandas2\Scripts\jupyter nbconvert --to notebook --execute notebooks/exoplanet_habitability.ipynb --output-dir outputs/_run/pandas2
```

## Roadmap
- Phase 0: project setup
- Phase 1: load the data (pscomppars via TAP)
- Phase 2: clean and filter, rocky labels, radius valley
- Phase 3: stellar energy (src/physics.py + tests), habitable zone flags, candidate table
- Phase 4: visualize
- Phase 5: KMeans clustering, PCA, similarity to Earth
- Phase 6: compare with NASA research (Kopparapu, HWO stars, Bohl et al.)
- Phase 7: measurement uncertainty (Monte Carlo probabilities, robust vs fragile candidates)
- Final: notebook runs top to bottom, tests pass, CSVs in outputs/, figures/, README.md

## Comparison rules (Phase 6, user approved; code in `src/compare.py`)
- HWO target stars: archive table `DI_STARS_EXEP` (164 stars, no Gaia IDs). Crossmatch by HIP and TIC
  **numbers** (`compare.catalog_number`), never by name: IDs find 29 hosts, names only 8.
- Bohl answer keys: Zenodo Table 1 (45 empirical), 3D subset (24), All HZ file (290, used for reasons).
- Precision/recall reported with and without `new_since_bohl`; `disagreement_reason` explains every mismatch.
- Deliverables: `outputs/hz_candidates.csv`, `outputs/comparison_table.csv`.

## Uncertainty rules (Phase 7; code in `src/uncertainty.py`)
- Error bars: `data/raw/pscomppars_errors_2026-11-12.csv` (pscomppars has none in the 24 Oct snapshot). Used only where all
  central values (rade, bmasse, insol, orbsmax, teff, lum, rad, bmassprov) equal the 24 Oct snapshot; 84 planets changed
  (none of the 50 candidates) and get defaults.
- Split normal with the reported value as the median (each side half the time); positive quantities redrawn if <= 0.
- 10,000 draws, seed 2026, per planet generator from (seed, crc32(name)). Same criteria as the point estimate: R <= 2.0 or
  M <= 5, inside K14 optimistic at clamp(Teff) (equivalent to the strict rule plus the clamped extras).
- Flux methods: overrides scale corrected flux by drawn L (GJ 682 b from R and Teff, Kepler-441 b from st_lum); measured
  pl_insol with both errors; else S scaled by drawn L / a^2; else insolation with default error. Eccentricity factor fixed.
- Missing errors: conservative default = 90th percentile relative error (measured radii / measured masses only for those);
  alternative median tested (changes nothing). Zero error run must reproduce the 50 candidates exactly (asserted).
- Screening margin: R <= 3.0 or M <= 10, flux between 0.5x outer and 2x inner edge (198 planets); threshold lists use every
  evaluable planet. Robust >= 0.9, moderate 0.5 to 0.9, fragile < 0.5. Output `outputs/candidate_probabilities.csv`,
  figure `figures/candidate_probabilities.png`. Random inclination for Msini is a sensitivity test only.

**Current phase:** Phase 7 (measurement uncertainty) complete: 32 of 50 candidates robust, 0 fragile, 0 outside planets >= 0.5.
Next: final deliverables (README, full notebook run, outputs check).
