# Loom script (about 8 minutes)

Record the desk at http://localhost:5173 with the API running (`python manage.py runserver` in `backend`, `npm run dev` in `frontend`). Use Dallas → Denver, 35,000 lb, 25-mile samples. Speak to the rules first, then the screen, so a reviewer who skips the repo still hears the decisions.

## 0:00 — What this is

“This is a desk for a loaded truck. I enter where I’m leaving, where I’m going, when I leave, and how heavy the trailer is. The app does not invent roads. It asks a routing API for three options, then scores the weather the truck will actually meet, at the hour it arrives at each checkpoint.”

Click nothing yet. Point at the empty map and the form.

## 0:45 — How the code is split

Share the README architecture diagram, or the folders.

“The scoring is plain Python in `planner/domain`. It cannot import Django. Use cases in `planner/application` talk to ports: routing, geocoding, weather, cache. OSRM, Open-Meteo, and Photon are adapters, wired in one container. The React side is the same idea: types, one API client, a hook, and presentational components.”

## 1:40 — The thresholds, said out loud

Open **How risk is scored** in the sidebar.

“Wind under 25 is Low, 25 through 34 is Moderate, 35 through 44 is High, 45 through 54 is Severe, 55 and above is No Travel. I treat those as continuous half-open bands, so 34.9 stays Moderate and 35.0 starts High. Rain and snow share the printed endpoints, and I give the shared point to the worse side. The exception is the top: 1.00 inch of rain and 3.0 inches of snow stay Severe, because No Travel is only strictly above those numbers.”

“Load is strict too. Over 30,000 pounds, 45 to 54 mph wind becomes No Travel. Exactly 30,000 does not. Over 40,000 pounds, 35 to 44 mph becomes Severe. Exactly 40,000 does not. Fifty-five miles an hour is No Travel for any load. The checkpoint level is the worst of wind, rain, and snow. Wind is the gust, not the sustained speed, unless the gust is missing.”

## 3:00 — How a route wins

Point at the five-line order under the form copy.

“I sort by fewest No Travel miles, then fewest Severe, then fewest High, then lowest mile-weighted average, then shortest time. No Travel is first so a closed road cannot win by having zero Severe miles. If every route is undrivable, I still highlight the least bad one and say so.”

## 3:40 — Run the example

Click **Dallas → Denver**. Wait for the table and the lines.

“Origin and destination were geocoded. Three roads came back. The public router often only has two alternatives, so a third is requested through a point offset from the middle of the main road. The gold casing is the recommendation. Each colored piece is one sample, 25 miles, painted with the risk at the arrival time. The dots are the checkpoints.”

Click a checkpoint. Read the ETA, the gust, and one reason sentence.

“That ETA is departure plus the fraction of the trip, at constant speed. It is not the weather at the terminal right now.”

## 5:20 — The comparison

Point at the table: time, NT, Sev, High, average.

“These columns are the sort keys. If the forecast is calm, they tie on risk and the shorter road wins. If one road picks up Severe miles, it drops even when it is faster.”

Click the second row and show the line coming forward.

## 6:10 — The slider, and why it stays smooth

Point at **Corridor forecast**.

“This grid is the next 48 hours along the corridor, fetched once. Play, or drag. The canvas redraws the hour we already have. There is no request per tick. Jump to departure moves the field to the hour we leave, which is a different question from the checkpoint ETAs.”

Drag across a few hours. If a purple or red patch appears, say it is wind at that hour, scored with the same load rules.

## 7:20 — Tests and what I would not pretend

“`pytest` walks every threshold, both load boundaries, the ETA math, and the sort, with fake adapters so CI never calls the network. Ruff covers the backend. The frontend job is a typecheck and a production build.”

“Two limits worth saying: the default router is a car profile, not a truck-legal network, and the ETA assumes constant speed. An OpenRouteService key switches the adapter to the HGV profile without touching the rules. Hosting is one Docker image on Render. No weather key, no routing key.”

Stop. The README has the exact Render clicks and the env vars.
