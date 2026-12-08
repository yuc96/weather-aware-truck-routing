import { useEffect, useState } from "react";

import { ForecastSlider } from "./components/ForecastSlider";
import { Legend } from "./components/Legend";
import { MapView } from "./components/MapView";
import { PlannerForm } from "./components/PlannerForm";
import { RouteComparison } from "./components/RouteComparison";
import { Rules } from "./components/Rules";
import { hourIndexFor } from "./domain/format";
import { useTripPlanner } from "./hooks/useTripPlanner";

export function App() {
  const trip = useTripPlanner();
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [hour, setHour] = useState(0);
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (trip.plan) setSelectedId(trip.plan.recommended_route_id);
  }, [trip.plan]);

  useEffect(() => {
    if (!trip.corridor) return;
    setHour(hourIndexFor(trip.corridor.hours, trip.plan?.departure ?? null));
    setPlaying(false);
  }, [trip.corridor, trip.plan]);

  useEffect(() => {
    if (!playing || !trip.corridor) return;
    const count = trip.corridor.hours.length;
    const id = window.setInterval(() => {
      setHour((current) => (current + 1) % count);
    }, 700);
    return () => window.clearInterval(id);
  }, [playing, trip.corridor]);

  return (
    <div className="app">
      <aside>
        <header className="brand">
          <span className="kicker">Spotter AI</span>
          <h1>Weather desk</h1>
          <p className="lede">
            Three road options, scored at the truck’s arrival time. The recommendation puts No Travel
            miles ahead of Severe, then High, then average risk, then driving time.
          </p>
        </header>
        <PlannerForm loading={trip.planning} onSubmit={trip.planTrip} />
        {trip.planError ? (
          <p className="banner" role="alert">
            {trip.planError}
          </p>
        ) : null}
        {trip.planning ? <p className="status">Sampling the forecast along each road…</p> : null}
        {trip.plan ? (
          <RouteComparison plan={trip.plan} selectedId={selectedId} onSelect={setSelectedId} />
        ) : (
          <p className="status">
            Try Dallas to Denver at 35,000 lb. Checkpoints use the forecast for the hour the truck
            arrives, not the weather right now.
          </p>
        )}
        <Rules />
      </aside>
      <main className="map-stage">
        <MapView
          plan={trip.plan}
          selectedId={selectedId}
          onSelect={setSelectedId}
          corridor={trip.corridor}
          hour={hour}
        />
        {!trip.plan && !trip.planning ? (
          <div className="overlay map-empty">Plan a trip to draw routes and the corridor.</div>
        ) : null}
        <Legend />
        <ForecastSlider
          corridor={trip.corridor}
          hour={hour}
          onHour={(next) => {
            setPlaying(false);
            setHour(next);
          }}
          playing={playing}
          onTogglePlay={() => setPlaying((value) => !value)}
          loading={trip.corridorLoading}
          error={trip.corridorError}
          departure={trip.plan?.departure ?? null}
        />
      </main>
    </div>
  );
}
