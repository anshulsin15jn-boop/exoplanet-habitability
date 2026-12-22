# Exoplanet habitability

Finds rocky planets in the habitable zone using the NASA Exoplanet Archive (`pscomppars`) and checks them against published lists. All seven phases are done. The README has the method, results and layout.

Read `docs/decisions.md` before changing a threshold, a flux, candidate selection or a comparison. I approved those choices, so bring me a change as a decision.

## Commands

```
uv venv --seed --python 3.14 .venv && source .venv/bin/activate
pip install -r requirements.txt
python -m pytest
python -m pytest tests/test_physics.py
jupyter nbconvert --to notebook --execute notebooks/exoplanet_habitability.ipynb --output-dir outputs/_run
```

After a notebook change, also run it in a second environment, `.venv-pandas2`, built with `pip install -r requirements.txt "pandas>=2.0,<3"`. CI runs only the tests on both versions, not the notebook.

Running the notebook also rewrites tracked CSVs and figures. Check `git status` afterward, and don't commit those changes unless the results were meant to change.

## Science rules that are easy to break

- A mass with `pl_bmassprov == "M-R relationship"` was computed from the radius. Never use it to support or change a rocky label.
- `data/processed/flux_overrides.csv` corrects two planets. Never take a corrected value from Bohl et al., because we compare against that paper.
- Do not extrapolate the habitable zone model outside 2600 to 7200 K. The one approved exception is in `docs/decisions.md`.
- Match HWO stars by HIP or TIC number, never by name.
- Agreement between the clusters and Bohl et al. is not independent confirmation.
- Never invent a column name, table name or constant. Check the archive docs or the paper, and say when you are unsure.
- When a threshold is a judgment call, give the value, its source and one alternative.
- Print how many planets remain after every filter.

## Data

- Files in `data/raw/` are dated snapshots and are committed. Never overwrite one. A new download gets a new date.
- Load from the snapshot, not the API. Use the helpers in `src/archive.py` for any download.
- Drop rows only for the columns a step needs. No blanket `dropna()`.

## Code

- Code must run on pandas 2 and 3 and use Python 3.11 syntax, because the notebook also runs in Colab.
- Assign with `df.loc[mask, "col"]`. Never use `select_dtypes(include="object")`.
- Keep the `colab-setup` cell as the first code cell.
- Label figure points with `annotate_without_overlap` from `src/plot_labels.py` and assert that no labels overlap.
- Explain a new concept in two or three plain sentences before the code that uses it. No linear algebra.

## Git

- The repo is public. Never rewrite pushed history.
- Push to a branch first. Move `main` only after the Tests workflow passes.
- Commit with a specific summary line and a short body. No attribution trailers.
