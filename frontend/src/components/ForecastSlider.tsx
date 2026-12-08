import { formatClock, hourIndexFor } from "../domain/format";
import type { Corridor } from "../domain/types";

interface Props {
  corridor: Corridor | null;
  hour: number;
  onHour: (hour: number) => void;
  playing: boolean;
  onTogglePlay: () => void;
  loading: boolean;
  error: string | null;
  departure: string | null;
}

export function ForecastSlider({
  corridor,
  hour,
  onHour,
  playing,
  onTogglePlay,
  loading,
  error,
  departure,
}: Props) {
  const max = corridor ? Math.max(0, corridor.hours.length - 1) : 48;
  const stamp = corridor?.hours[hour];
  const departureIndex =
    corridor && departure ? hourIndexFor(corridor.hours, departure) : null;

  return (
    <div className="overlay slider-card">
      <div className="slider-top">
        <div>
          <strong>Corridor forecast</strong>
          <span>{stamp ? formatClock(stamp) : loading ? "Loading the 48-hour grid…" : "Plan a trip to load it"}</span>
        </div>
        <div className="slider-actions">
          {departureIndex !== null && corridor ? (
            <button type="button" className="text-button" onClick={() => onHour(departureIndex)}>
              Jump to departure
            </button>
          ) : null}
          <button
            type="button"
            className="text-button"
            onClick={onTogglePlay}
            disabled={!corridor}
            aria-pressed={playing}
          >
            {playing ? "Pause" : "Play"}
          </button>
        </div>
      </div>
      <input
        type="range"
        min={0}
        max={max}
        step={1}
        value={Math.min(hour, max)}
        disabled={!corridor}
        aria-label="Forecast hour"
        aria-valuetext={stamp ? formatClock(stamp) : "No forecast loaded"}
        onChange={(event) => onHour(Number(event.target.value))}
      />
      <div className="slider-meta">
        <span>
          Hour {corridor ? hour : 0} of {max}
        </span>
        <span>Cached on this page. Dragging does not call the network.</span>
      </div>
      {error ? <p className="inline-error">{error}</p> : null}
    </div>
  );
}
