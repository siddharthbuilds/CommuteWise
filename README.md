# CommuteWise

**Multi-modal public transit route recommendations for Chennai.**

CommuteWise combines the Chennai Metro, Suburban Rail and MTC bus networks into one graph and recommends routes ranked by travel time, fare, expected delay and carbon emissions.

[![CI](https://github.com/siddharthbuilds/CommuteWise/actions/workflows/ci.yml/badge.svg)](https://github.com/siddharthbuilds/CommuteWise/actions/workflows/ci.yml)

> [!WARNING]
> The delay prediction is **experimental**. See [Delay model: limitations](#delay-model-limitations) before relying on it.

---

## Features

- **Multi-modal routing** across Metro, Suburban Rail and Bus, with walking transfers between nearby stops of different modes (within 250 m).
- **Alternative routes**: several candidate journeys per request, de-duplicated and ranked.
- **Badges**: *Best*, *Fastest*, *Cheapest* and *Greenest*.
- **Weather-aware delay estimate** using Open-Meteo weather for the chosen date and hour, scaled per transport mode.
- **Place lookup** by stop name, falling back to Nominatim geocoding restricted to the Chennai area.

## Architecture

```text
Browser (HTML / CSS / JS)
   │  POST /api/routes
   ▼
FastAPI backend (backend/main.py)
   ├── Input validation (Pydantic)
   ├── location.py        stop-name match, else Nominatim (cached, 1 req/s, Chennai-only)
   ├── delay_model.py     Open-Meteo weather → Random Forest → base delay
   ├── database/dijkstra.py   weighted graph, transfer edges, k alternative routes
   └── route_functions.py     delay per mode, rating, badges
```

| Component | Details |
|---|---|
| Graph | ~1,450 stops; transit edges from route data plus walking edges between different-mode stops within 250 m (grid spatial index). |
| Alternatives | Dijkstra is re-run with penalties on edges already used, for 3 nearby start stops × 3 nearby end stops × 4 alternatives, then de-duplicated. |
| Duration | Per-mode speeds: metro 35, rail 40, bus 18, walking 4 km/h, plus expected delay. |
| Fare | Distance-based approximation per mode plus a transfer charge. It is not the official fare table. |
| Carbon | Metro 30, rail 40, bus 80 g CO₂ per km; walking 0. |
| Rating | 0–5, relative to the other routes found: duration 45 %, cost 25 %, delay 15 %, carbon 15 % (see `RATING_WEIGHTS`). |

## Getting started

Requires **Python 3.13** (the pinned `scikit-learn==1.8.0` has no wheels for newer versions yet).

```bash
git clone https://github.com/siddharthbuilds/CommuteWise.git
cd CommuteWise

python3.13 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r backend/requirements-dev.txt
```

### Run the backend

```bash
cd backend
uvicorn main:app --reload            # http://127.0.0.1:8000  (docs at /docs)
```

### Run the frontend

```bash
cd frontend
python -m http.server 5500           # http://localhost:5500
```

### Configuration

| Setting | Where | Default |
|---|---|---|
| Allowed frontend origins | env var `CORS_ORIGINS` (comma-separated) on the backend | `localhost` / `127.0.0.1` on ports 3000, 5500, 8080 |
| Backend URL | `window.COMMUTEWISE_API_URL` in `frontend/js/config.js` | `http://localhost:8000` |

If you serve the frontend on another port, start the backend with that origin, e.g. `CORS_ORIGINS=http://localhost:9000 uvicorn main:app`.

## API

### `GET /api/home`

Health check. Returns `{"message": "Backend API works!!"}`.

### `POST /api/routes`

Request:

```json
{
  "source": "Tambaram",
  "destination": "Chennai Central",
  "date": "2026-06-16",
  "time": "09:00"
}
```

| Field | Rules |
|---|---|
| `source`, `destination` | non-blank, up to 200 characters; a stop name or a free-text address |
| `date` | real date, `YYYY-MM-DD` |
| `time` | 24-hour `HH:MM` |

Response (`200`), abridged:

```json
{
  "routes": [
    {
      "mode": "Metro",
      "distance": 21.34,
      "duration": 19.04,
      "expenditure": 44.92,
      "timedelay": 2.26,
      "carbonrate": 0.64,
      "rating": 4.41,
      "badges": ["Best", "Fastest", "Greenest"],
      "stops": ["GUINDY", "ALANDUR", "..."],
      "segments": [
        { "from": "GUINDY", "to": "ALANDUR", "mode": "metro", "distance": 2.15 }
      ]
    }
  ]
}
```

Units: `distance` km, `duration` minutes (includes delay), `expenditure` ₹, `timedelay` **seconds**, `carbonrate` kg CO₂, `rating` 0–5.

Errors: `422` invalid request body; `400` bad input; `404` unknown location or no route found. Error bodies are `{"detail": "<message>"}`.

## Tests and linting

```bash
cd backend
pytest              # 46 tests: routing, scoring, delay model, API
ruff check .
```

CI (`.github/workflows/ci.yml`) runs both on every push to `main` and on pull requests.

## Delay model

`ml-models/train_delay_model.py` retrains the Random Forest reproducibly (fixed seed, same preprocessing as the backend):

```bash
python ml-models/train_delay_model.py             # writes ml-models/artifacts/ (git-ignored)
python ml-models/train_delay_model.py --install   # also replaces backend/routes/random_reg_model.pkl
```

It prints and saves metrics for two evaluations: a random row split (what the original scripts reported) and a split that holds out whole days.

### Delay model: limitations

- **Not trained on Chennai.** The training data (`ml-models/Trail Dataset/`) is average bus delay per trip group (in seconds) from the **MIO bus system in Cali, Colombia**, 31 Jul – 5 Sep 2025, joined with Cali's daily weather. Chennai's conditions differ.
- **Very little weather variety.** There are only 36 distinct days, and weather is constant within a day. The model trains on daily means but is asked for hourly values.
- **No measurable skill.** Metrics from the training script:

  | Evaluation | MAE (s) | R² | "Always predict the mean" MAE (s) |
  |---|---|---|---|
  | Random row split | 165.3 | 0.03 | 166.0 |
  | Held-out days | 173.3 | −0.00 | 171.9 |

  The model is no better than a constant guess. In practice the estimated delay mostly reflects average behaviour, scaled by mode and distance.
- Per-mode delay factors (bus 1.0, rail 0.5, metro 0.3, walking 0) are **assumptions**, not fitted values.

Treat `timedelay` as indicative only until a model is trained on real Chennai delay data.

## Project structure

```text
CommuteWise/
├── .github/workflows/ci.yml
├── backend/
│   ├── main.py                   FastAPI app, CORS, request validation
│   ├── errors.py                 errors mapped to HTTP status codes
│   ├── location.py               stop lookup + cached Chennai geocoding
│   ├── routes/
│   │   ├── route_functions.py    orchestration, delay, rating, badges
│   │   ├── routes.py             Route model, rating weights, delay factors
│   │   ├── delay_model.py        weather lookup + model prediction
│   │   └── random_reg_model.pkl  trained model (scikit-learn 1.8.0)
│   ├── database/                 transit data, cleaning scripts, graph, dijkstra.py
│   ├── tests/
│   ├── requirements.txt / requirements-dev.txt
│   └── ruff.toml, pytest.ini
├── frontend/                     static site (index, features, about)
└── ml-models/
    ├── train_delay_model.py      reproducible training + metrics
    ├── Trail Dataset/            data used by the backend model
    └── Public Delay Dataset/     earlier experiment (not used by the backend)
```

## Known limitations and ideas

- Fares, speeds and emission factors are approximations, not official figures.
- No timetables or service frequencies: waiting time and transfer time are not modelled.
- Some stop names in the bus data do not line up with the coordinate list (for example `VADANEMILI`); such stops are skipped for routing.
- The `Public Delay Dataset` scripts and `Trail Dataset` experiment scripts are exploratory and not part of the app.
- Ideas: show routes on a map, place autocomplete, GTFS / real-time data, Chennai delay data collection, Dockerfile.

## Data sources

Chennai Metro Rail Limited station data, Chennai Suburban Rail data (as on 20 June 2019), MTC bus route data, [Open-Meteo](https://open-meteo.com/) weather, [Nominatim](https://nominatim.org/) / OpenStreetMap geocoding, and the MIO delay dataset for model training. Check each source's licence before redistributing.

## License

For educational and research purposes.
