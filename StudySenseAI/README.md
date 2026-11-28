# StudySense AI — concentration prediction and location recommendation

## Quick start
Use Python 3.11–3.13 (3.12/3.13 recommended). The source archive had a macOS Python 3.14 virtual environment; it is intentionally not included. Create a new environment from the project root.

```bash
python3.13 -m venv .venv  # or python3.12
source .venv/bin/activate  # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
streamlit run app.py
```

An already trained scikit-learn 1.8.0 demonstration artifact is included. If you change the dependencies or regenerate the data, retrain it first:

```bash
python -m src.train_model
streamlit run app.py
```

## Search modes
- Offline demo catalogue (default): uses two campus reference points and 37 publicly listed locations in Incheon, with simulated session profiles from 12,000 synthetic rows. No API key required. Choose type, straight-line radius, desired noise and crowding, session duration, start date and time (KST). View ranked venues and a catalogue map.
- Live Kakao search: copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and replace the placeholder with your own Kakao REST API key, or set `KAKAO_REST_API_KEY` in your environment. Do not commit your key. The app searches selected types around a campus or explicitly chosen landmark, requests up to three pages per type, classifies returned locations, deduplicates place IDs, and applies an independent Haversine filter. A real-time API search does not provide real-time crowding, noise, opening hours or access rights.

```bash
cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# Edit .streamlit/secrets.toml locally. Never share it.
```

Map links are returned for live results; the offline map is based on the independently sourced catalogue. The search is not exhaustive. Coordinates and published hours may be approximate/stale; verify venue access and opening hours before travelling. Distance is straight-line distance, not a walking route. No live Kakao requests were run in the test environment. Review current Kakao API terms before public deployment; only place IDs/links are saved by the mapping script, and the app does not store retrieved names/addresses/coordinates in the feedback database.

### Matching Kakao IDs
```bash
python scripts/resolve_kakao_ids.py
```
Manually confirm exact name, branch and address. The script updates `data/raw/kakao_location_ids.csv`; unverified IDs are left blank. Confirmed external IDs map to `LOCxxx`; unmatched live places use the stable namespace `KAKAO_<place ID>` (an internal identifier, not a fabricated historical record). Feedback saved before confirmation is reconciled on read using the verified map. No synthetic sessions are counted as actual observations.

## ML architecture
- Target: self-rated concentration (1–10) after a completed session.
- Inputs: duration, estimated noise, estimated crowding, hour, day of week, time period, venue type.
- Preprocessing: standardization + one-hot encoding in a scikit-learn Pipeline.
- Models: mean baseline, Linear Regression, Decision Tree, Random Forest, Extra Trees, Gradient Boosting, Voting Regressor (RF + ET + GB).
- Train/validation/test chronological split, approximately 70/15/15; tied timestamps stay in the later split. Historical conditions are calculated from training rows only for validation; train+validation only for test. Selection by operational validation MAE, which uses estimated rather than observed conditions. Report conditional MAE/RMSE separately. After evaluation, the chosen model is refitted on all rows for deployment.
- Hierarchical noise/crowding profiles: global -> type -> type/time/weekend -> venue -> venue/time/weekend, with shrinkage toward broader groups for small samples. Demo history uses synthetic observations. Live mode only uses actual recorded venue-level feedback; the initial model and type/time priors are synthetic. A venue without observations falls back to type/time priors; two venues of the same type can have equal predictions until actual feedback accumulates.
- Preferences are NOT fed into the model as if they were actual conditions. They affect only ranking.
- Predicted concentration C is clipped to 1–10, then normalized as (C-1)/9. Preference P is the mean of 1-|estimated_noise-preferred_noise|/4 and 1-|estimated_crowding-preferred_crowding|/4. Distance D = 1-distance_km/radius_km, clipped to [0,1]. Recommendation score = 100*(0.60*C_normalized + 0.25*P + 0.15*D). Weights are design choices, not validated parameters.
- No participant identifier is collected; recommendations are context/preferences based, not individual learned user profiles.

### Evaluation on the synthetic dataset
See `models/concentration_demo.json` and `models/concentration_demo_comparison.csv`. Selected Linear Regression. Test operational MAE 1.1598/10, RMSE 1.4537; conditional MAE 0.9956; type-only test MAE 1.1881; naive test MAE 1.3677. Type-only evaluation omits venue-level profiles but does not hold out entirely new physical venues. Synthetic data generator already embeds relationships in the labels, so these metrics only verify the pipeline. They do not demonstrate actual concentration prediction accuracy or validated ranking utility.

## Actual student observations
Use the `Record completed session` tab. Confirm the venue and category, start date/time, actual duration, noise, crowding and your post-session concentration. Confirm the session was genuinely completed. Observations are saved locally to `data/processed/feedback.sqlite3` with an internal ID and, if known, the external Kakao ID. Export actual observations from the app. Do not populate this database with synthetic data. The app uses latest real feedback for live venue-condition estimates without retraining the concentration regressor.

When enough actual sessions are available:
```bash
python -m src.train_model --real
```
The real-data model is separately saved as `models/concentration_real.joblib`, with its own metrics. Live mode uses it if available; demo mode retains the synthetic model. The training command requires at least 100 actual rows and enough distinct timestamps for temporal splits. That minimum is a software guard, not evidence of adequate sample size. Collect many independent observations across locations/time; for a rigorous study, evaluate on unseen venues and students with ethical pseudonymous IDs, and compare recommendations with measured outcomes. Do not mix synthetic and actual rows or claim these models are personalized to individuals.

SQLite is a local MVP choice to avoid requiring a database server. It is not a multi-user production solution; deployment requires privacy/access control, concurrency planning, policy review and a persistent production database (e.g. PostgreSQL).

## Tests and reproducibility
```bash
python -m unittest discover -s tests -v
python scripts/generate_sessions.py --sessions 12000 --seed 42
python -m src.train_model
```
Regeneration overwrites only the synthetic CSV. `--output` can save elsewhere. 12 tests cover data validation, temporal splits, feature generation, ranking, distance and category filtering, preferences vs conditions, live cold start, synthetic/actual separation, SQLite recording and ID reconciliation, and mocked Kakao discovery. Streamlit could not be installed in the execution environment; the browser UI and live Kakao API were not end-to-end tested. The Python code was syntax-checked. See `docs/TEST_RESULTS.txt` and `docs/DATASET_PROVENANCE.txt`.

## Structure
```
app.py                     Streamlit interface
src/data_preprocessing.py  validated loading and joins
src/feature_engineering.py date/time features
src/profiles.py            noise/crowding estimation
src/train_model.py         comparison and training
src/predict.py             model loading and inference
src/recommendation.py      filtering and ranking
src/location_service.py    Kakao discovery
src/database.py            actual feedback storage
models/                    trained model and evaluation reports
data/raw/                  catalogue, demo CSVs, templates, ID mapping
data/processed/            actual SQLite database (created on first save)
scripts/                   dataset generation and Kakao ID resolver
tests/                     backend tests
```

## Search from your current location

In the sidebar, select **Live Kakao search** (or the offline catalogue), then **Reference location > Current location > Detect from browser**. Click **Use my current location** and allow the browser permission prompt. Click **Find study locations** after coordinates appear. A blue marker identifies the reference location and red markers identify recommendations. You can refresh your position or select **Enter coordinates** instead. The model and ranking formula are unchanged; distances are calculated from the selected coordinates.

Browser location requires a secure context: `http://localhost:8501` on the machine running the app, or HTTPS for a remotely hosted app. A phone visiting a computer via plain HTTP on a local network generally cannot use browser geolocation; use HTTPS or manually enter coordinates. Accuracy depends on the device and its location settings. Offline mode searches only the local catalogue and will not find new venues outside it. Live mode requires the existing Kakao REST API key. Coordinates are requested only after clicking the location button, sent to Kakao only when a live search is submitted, and are not written to the study-session database by this feature. The current search origin remains in Streamlit session state for the results map.

Backend tests: `python -m unittest discover -s tests -v`. Mocked frontend tests (optional Node.js): `node tests/test_geolocation_frontend.cjs`. The browser component uses no additional runtime package or remote JavaScript library.
