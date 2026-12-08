# Weather-aware truck routing

A dispatch desk for a loaded truck. The driver enters an origin, a destination, a departure time, and a load weight. The app asks a routing engine for three roads, samples the hourly forecast at the truck’s estimated arrival on each checkpoint, scores wind, rain, and snow, and recommends the safest driveable option.

This is a Spotter AI full-stack take-home. The interesting part is the scoring, not a routing engine: roads, geocoding, and weather all come from public HTTP APIs behind ports.

## Architecture

The Django API is hexagonal. Domain code is plain Python. Use cases depend on protocols. Adapters are wired once, in `backend/planner/container.py`.

```mermaid
flowchart LR
  subgraph driving [Driving adapter]
    API["Django REST<br/>/api/plan /api/corridor /api/geocode"]
  end
  subgraph application [Application]
    Plan[PlanRoutes]
    Corridor[GetCorridorForecast]
    Geo[GeocodePlaces]
    Ports["Ports: Routing, Geocoding,<br/>WeatherForecast, Cache"]
  end
  subgraph domain [Domain]
    Risk[Risk rules]
    Rec[Recommendation]
    GeoMath[Checkpoint geometry and ETA]
  end
  subgraph driven [Driven adapters]
    OSRM[OSRM]
    ORS[OpenRouteService HGV]
    Photon[Photon and Nominatim]
    Meteo[Open-Meteo]
    Cache[LocMem cache]
  end
  API --> Plan
  API --> Corridor
  API --> Geo
  Plan --> Risk
  Plan --> Rec
  Plan --> GeoMath
  Plan --> Ports
  Corridor --> Risk
  Corridor --> Ports
  Geo --> Ports
  Ports --> OSRM
  Ports --> ORS
  Ports --> Photon
  Ports --> Meteo
  Ports --> Cache
```

| Layer | Path | Allowed to import |
| --- | --- | --- |
| Domain | `backend/planner/domain/` | Standard library only |
| Application | `backend/planner/application/` | Domain and other application modules |
| Infrastructure | `backend/planner/infrastructure/` | Application ports, domain, Django, HTTP |
| Composition root | `backend/planner/container.py` | Adapters and use cases |

The React app mirrors that split: `src/domain` holds types and formatting, `src/api/client.ts` is the only `fetch` caller, `src/hooks/useTripPlanner.ts` owns request state, and `src/components` render.

## Risk rules

A checkpoint is the worst of wind, rain, and snow at the arrival hour.

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind | &lt; 25 mph | 25–34 | 35–44 | 45–54 | ≥ 55 mph |
| Rain | &lt; 0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | &gt; 1.00 |
| Snow | &lt; 0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | &gt; 3.0 |

**Wind bands are half-open.** “25–34” means `[25, 35)`. So 25.0 and 34.9 mph are Moderate, and 35.0 mph is High. The same cut applies at 45 and 55. There is no gap and no overlap.

**Rain and snow share their printed endpoints.** The shared point takes the more severe side: 0.25 in/hr of rain is High, 0.50 is Severe, 0.5 in/hr of snow is Moderate, 1.0 is High, 2.0 is Severe. The top of Severe stays inclusive because No Travel is strict: rain of exactly 1.00 in/hr is Severe, snow of exactly 3.0 in/hr is Severe, and only higher values are No Travel.

**Load rules use strict greater-than**, matching the written inequalities:

- Wind at or above 55 mph is No Travel at any load.
- 45 mph up to but not including 55, and load **over** 30,000 lb, upgrades Severe wind to No Travel. Exactly 30,000 lb stays Severe.
- 35 mph up to but not including 45, and load **over** 40,000 lb, upgrades High wind to Severe. Exactly 40,000 lb stays High.
- Load does not change rain, snow, or wind below 35 mph.

Negative sensor glitches are treated as zero. A missing gust falls back to sustained wind; if both are missing, wind is 0 mph and the checkpoint says so.

## Recommendation

Best route first:

1. Fewest **No Travel** miles.
2. Fewest Severe miles (No Travel miles are not added into this number).
3. Fewest High miles.
4. Lowest mile-weighted average risk. Scores are Low 0, Moderate 1, High 2, Severe 3, No Travel 4. The origin checkpoint has a zero-length segment and does not move the average.
5. Shortest travel time.
6. Original order, so a complete tie is stable.

No Travel is the first key on purpose. A route with one undrivable mile ranks worse than a route with hundreds of Severe miles and zero No Travel miles. Otherwise a fully closed road could look “best” by having no Severe and no High miles. A route is drivable when No Travel miles are about zero. If every option is undrivable, the app still highlights the least bad one and says it is not a clearance to drive.

Checkpoint miles are the road distance from the previous sample to this one. The origin is shown, with a segment length of 0. Spacing is 10, 25, or 50 miles, and the destination is always included. A tail shorter than half a mile is snapped onto the destination instead of becoming its own dot.

## Assumptions

- **Wind is the hourly gust** (`wind_gusts_10m`), because gusts are what tip a trailer. Sustained wind (`wind_speed_10m`) is shown and used only when the gust is missing.
- **Rain is liquid only** (Open-Meteo `rain`). Snow is `snowfall`. Both are requested in inches, so an hourly amount is in/hr. Precipitation is not scored on its own, which would double-count snow.
- **Arrival time assumes constant speed** along the routed duration. The app does not model traffic, breaks, or mountains. The fraction of road miles is the fraction of duration, and the dot is placed at that fraction of the drawn line.
- **The forecast hour is the nearest hour** to the ETA. If the nearest hour is more than 90 minutes away, the checkpoint is marked extrapolated.
- **Weather requests snap coordinates to 0.01°** (about 0.7 miles) so nearby checkpoints share one sample.
- **The corridor slider is the next 48 hours from the forecast run** (hours 0 through 48, 49 stamps). It is not a second copy of the trip timeline. “Jump to departure” moves the slider to the departure hour when that hour is inside the window. The grid is fetched once per plan and redrawn on a canvas. Dragging the slider does not call the network.
- **Routing default is the public OSRM server**, which needs no key and often returns two alternatives. The application then offsets the midpoint of the primary road and asks for via routes until it has three distinct lines, or it runs out of candidates. A via more than 1.85× the primary distance is dropped. If the provider still returns fewer than three, the desk shows what it got.
- **OpenRouteService is optional.** Set `ROUTING_PROVIDER=ors` and `ORS_API_KEY` to use the HGV profile. `alternative_routes.target_count` asks for two extras besides the recommended road. The same via fallback fills gaps.
- **Geocoding is Photon, then Nominatim.** Nominatim is paced at one request per second. Autocomplete results are cached.
- **Cache is in-process** (Django LocMem): routes 10 minutes, weather 30 minutes, geocodes 24 hours. Two gunicorn workers do not share it. That is enough for a demo dyno and wrong for a multi-node deployment.
- Routes that cross the antimeridian are rejected. The corridor box is capped so one forecast stays small (at most about 120 grid points).

## Run locally

Requirements: Python 3.11+ (3.12 is what CI uses) and Node 22.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements-dev.txt

# terminal 1
cd backend
python manage.py runserver

# terminal 2
cd frontend
npm install
npm run dev
```

Open http://localhost:5173. The Vite server proxies `/api` to Django, so no API key and no CORS setup are required. **Dallas → Denver** fills a 35,000 lb example and plans it.

Copy `.env.example` to `.env` only if you want to override a URL or switch on OpenRouteService. The defaults work with an empty environment.

## Tests

```bash
cd backend
ruff check .
pytest
```

```bash
cd frontend
npm run typecheck
npm run build
```

Domain tests cover every wind, rain, and snow threshold, both load cutovers (including the exact 30,000 and 40,000 lb values), checkpoint ETA interpolation, and the recommendation order. Use-case tests drive `PlanRoutes` and `GetCorridorForecast` with fake ports, including the cache. Parser tests lock the OSRM, ORS, Open-Meteo, Photon, and Nominatim payload shapes without the network. API tests hit the Django views with those fakes. An import test fails if `domain/` or `application/` starts importing Django or HTTP.

GitHub Actions (`.github/workflows/ci.yml`) runs the backend lint and tests, and the frontend typecheck and production build.

## API

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health/` | Liveness |
| GET | `/api/geocode/?q=dallas&limit=5` | Autocomplete |
| POST | `/api/plan/` | Three routes, checkpoints, recommendation |
| POST | `/api/corridor/` | 0–48h risk grid for the map slider |

`POST /api/plan/`

```json
{
  "origin": "Dallas, TX",
  "destination": {"label": "Denver, CO", "lat": 39.74, "lon": -104.99},
  "departure": "2026-12-08T15:00:00Z",
  "load_weight_lb": 35000,
  "sample_interval_miles": 25
}
```

Origin and destination accept a string or `{lat, lon, label}`. `departure` must be ISO-8601 with a timezone offset. The departure has to be within an hour of now in the past, or within six days in the future, so the ETA stays inside the forecast. Interval is 10, 25, or 50. Load is 1 to 200,000 pounds.

The response lists routes best-first. Each route has `checkpoints` (risk, ETA, gust, rain, snow, and the sentences that produced the level) and `segments` (colored path pieces). `recommended_route_id` is the winner. `notes` restates the assumptions that applied.

`POST /api/corridor/`

```json
{
  "south": 32.2,
  "west": -105.4,
  "north": 40.2,
  "east": -96.3,
  "load_weight_lb": 35000
}
```

`hours` has one stamp per hour from the current forecast hour through +48h. `risk`, `wind_mph`, `rain_in_hr`, and `snow_in_hr` are hour-major grids aligned with `points`. The same load rules used on the route are used on the grid, so a heavy load paints 35 mph wind as Severe.

Errors are `{"error": "..."}` with status 400 (bad input), 404 (no place or no road), or 502 (an upstream timeout or outage). The message names the kind of service (routing, weather, geocoding) and does not include raw upstream bodies.

## Deploy

The simplest host is one container. Django serves the built React app with WhiteNoise, so the browser and the API share an origin and CORS can stay empty. No database is required.

### Render (free web service)

1. Create a [Render](https://render.com) account and connect this GitHub repository.
2. New → Blueprint, and point it at `render.yaml`. Render reads the Dockerfile, generates `DJANGO_SECRET_KEY`, and sets `DJANGO_ALLOWED_HOSTS=.onrender.com`.
3. No other secrets. Leave `ORS_API_KEY` unset to keep the public OSRM router.
4. After the first deploy, open the service URL. Health check is `/api/health/`. The free instance sleeps when idle; the first request after sleep is slow because it also calls OSRM and Open-Meteo.

### Any Docker host

```bash
docker build -t spotter-route-planner .
docker run --rm -p 8000:8000 \
  -e DJANGO_SECRET_KEY=replace-me \
  -e DJANGO_DEBUG=false \
  -e DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1 \
  -e CORS_ALLOWED_ORIGINS= \
  spotter-route-planner
```

Open http://localhost:8000.

### Optional: frontend and API on different hosts

Build the frontend with `VITE_API_BASE_URL=https://your-api.example.com` and set `CORS_ALLOWED_ORIGINS` on the API to the frontend origin. The Vite production base path is `/static/` because the default image serves the bundle from Django. A separately hosted frontend should be built with `base: "/"` (Vite `command === "serve"` already uses `/`; for a static host, override `base` in `frontend/vite.config.ts` before `npm run build`).

### Optional truck profile

Create a free key at [OpenRouteService](https://openrouteservice.org/) and set:

```bash
ROUTING_PROVIDER=ors
ORS_API_KEY=your-key
```

That selects the HGV directions profile. The public OSRM car profile remains the default so a hosted demo runs with zero keys.

## Known limitations

- OSRM’s public server is a car profile. It does not know truck height, weight, or hazmat restrictions. The ORS HGV adapter is the swap for that, and it needs a key.
- Constant-speed ETAs ignore traffic, fuel stops, and hours of service.
- Public OSRM, Photon, Nominatim, and Open-Meteo are fair-use services. The cache and the batched weather calls are there to be polite. This is not a multi-tenant production router.
- The in-process cache is not shared across gunicorn workers or machines.
- The corridor is a coarse lattice (on the order of 100 points), drawn as soft discs on a canvas. It shows where the bad weather sits relative to the roads. It is not a radar mosaic.
- Map tiles come from the public OpenStreetMap tile server. That is appropriate for a light demo and not for heavy production traffic.
- A calm forecast produces three green routes. The ranking still prefers the shorter one, and the slider can show risk that the roads themselves miss.
