# Data Dictionary

## `locations_template.csv` — one row per physical location
| Column | Meaning | Notes |
|---|---|---|
| `location_id` | Unique ID | Stable ID, e.g. LOC001 |
| `location_name` | Name | |
| `location_type` | Type | Library, Study cafe, Cafe, Other; use consistent categories |
| `address` | Address | |
| `latitude`, `longitude` | Coordinates | Needed for geographic distance |
| `opening_hours` | Opening hours | Optional; structured format can be added later |
| `website` | Official website | Optional |
| `notes` | Notes | Optional |

## `campuses_template.csv` — reference points
| Column | Meaning |
|---|---|
| `campus_id` | Unique reference-point ID |
| `campus_name` | Campus/reference-point name |
| `address` | Address |
| `latitude`, `longitude` | Coordinates |
| `notes` | Optional |

## `study_sessions_template.csv` — one row per completed session
| Column | Meaning | Collection rule |
|---|---|---|
| `session_id` | Unique session ID | e.g. SES0001 |
| `location_id` | Foreign key to locations | Must match a location |
| `session_start_datetime` | Session start date/time | Prefer ISO format `YYYY-MM-DD HH:MM:SS`; record local time |
| `duration_minutes` | Actual study duration | Positive integer |
| `noise_level` | Perceived noise during session | 1–5; 1=very quiet, 5=very loud |
| `crowding_level` | Perceived crowding during session | 1–5; 1=very empty, 5=very crowded |
| `concentration_score` | **Observed target score** | 1–10; participant rates their concentration after session |
| `notes` | Optional contextual notes | Avoid personal/sensitive information |

## Features calculated later (not collected as session columns)
- `hour`, `day_of_week`, `is_weekend`, `time_period`: derived from `session_start_datetime`.
- `distance_km`: calculated from a selected reference point/campus and location coordinates. It is context-specific, so do not treat it as an intrinsic location property.
- Historical noise/crowding summaries: calculated from past sessions by location and relevant time period. During model evaluation, compute these from training data only to avoid leakage.

## Important methodological notes
- Noise and crowding are session-level observations; they change over time.
- `concentration_score` is the student's observed rating, not a model prediction.
- Do not fill missing concentration scores with fabricated values.
- Example CSVs are synthetic and for testing format only.
- Do not collect participant IDs in this initial dataset. Avoid collecting identifying details.

## Populated files and feedback
`campuses.csv`, `locations.csv`, and `study_sessions.csv` retain the template schemas. The 12,000 session rows are explicitly labeled synthetic. `kakao_location_ids.csv` has `location_id`, `provider`, `provider_place_id`, and `kakao_place_url`; only manually confirmed matches are populated. The separate SQLite `feedback` table uses session columns plus `location_type` (confirmed by the student) and `provider_place_id` (optional). Only actual completed sessions belong in that table. `Night` (00:00–05:59), `Morning` (06:00–11:59), `Afternoon` (12:00–17:59), and `Evening` (18:00–23:59) are derived from KST timestamps.
