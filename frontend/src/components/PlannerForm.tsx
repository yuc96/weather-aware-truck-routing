import { useEffect, useId, useRef, useState } from "react";

import { api } from "../api/client";
import { localInputToIso, nextHourInputValue } from "../domain/format";
import type { Place, PlanInput } from "../domain/types";

interface Props {
  loading: boolean;
  onSubmit: (input: PlanInput) => void;
}

interface FieldState {
  text: string;
  place: Place | null;
}

const EXAMPLE = {
  origin: "Dallas, TX",
  destination: "Denver, CO",
  load: "35000",
  interval: 25 as const,
};

export function PlannerForm({ loading, onSubmit }: Props) {
  const [origin, setOrigin] = useState<FieldState>({ text: "", place: null });
  const [destination, setDestination] = useState<FieldState>({ text: "", place: null });
  const [departure, setDeparture] = useState(nextHourInputValue);
  const [load, setLoad] = useState("35000");
  const [interval, setInterval] = useState<10 | 25 | 50>(25);
  const [formError, setFormError] = useState<string | null>(null);

  function submit(next?: {
    origin: FieldState;
    destination: FieldState;
    departure: string;
    load: string;
    interval: 10 | 25 | 50;
  }) {
    const values = next ?? { origin, destination, departure, load, interval };
    const iso = localInputToIso(values.departure);
    const pounds = Number(values.load);
    if (!values.origin.text.trim() || !values.destination.text.trim()) {
      setFormError("Enter an origin and a destination.");
      return;
    }
    if (!iso) {
      setFormError("Choose a departure date and time.");
      return;
    }
    if (!Number.isFinite(pounds) || pounds < 1 || pounds > 200000) {
      setFormError("Load weight must be between 1 and 200,000 pounds.");
      return;
    }
    setFormError(null);
    onSubmit({
      origin: values.origin.place ?? values.origin.text.trim(),
      destination: values.destination.place ?? values.destination.text.trim(),
      departure: iso,
      load_weight_lb: pounds,
      sample_interval_miles: values.interval,
    });
  }

  function useExample() {
    const nextOrigin = { text: EXAMPLE.origin, place: null };
    const nextDestination = { text: EXAMPLE.destination, place: null };
    const nextDeparture = nextHourInputValue();
    setOrigin(nextOrigin);
    setDestination(nextDestination);
    setDeparture(nextDeparture);
    setLoad(EXAMPLE.load);
    setInterval(EXAMPLE.interval);
    submit({
      origin: nextOrigin,
      destination: nextDestination,
      departure: nextDeparture,
      load: EXAMPLE.load,
      interval: EXAMPLE.interval,
    });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <PlaceField
        label="Origin"
        placeholder="Dallas, TX"
        value={origin}
        onChange={setOrigin}
        disabled={loading}
      />
      <PlaceField
        label="Destination"
        placeholder="Denver, CO"
        value={destination}
        onChange={setDestination}
        disabled={loading}
      />
      <div className="row">
        <div className="field">
          <label htmlFor="departure">Departure</label>
          <input
            id="departure"
            className="time-input"
            type="datetime-local"
            value={departure}
            disabled={loading}
            onChange={(event) => setDeparture(event.target.value)}
          />
        </div>
        <div className="field">
          <label htmlFor="load">Load (lb)</label>
          <input
            id="load"
            className="number-input"
            inputMode="numeric"
            value={load}
            disabled={loading}
            onChange={(event) => setLoad(event.target.value)}
          />
        </div>
      </div>
      <p className="hint">
        Above 30,000 lb, 45–54 mph wind becomes No Travel. Above 40,000 lb, 35–44 mph wind becomes
        Severe. Departure is read in your local timezone.
      </p>
      <div className="field">
        <span className="label-text" id="interval-label">
          Weather sample
        </span>
        <div className="segments" role="group" aria-labelledby="interval-label">
          {([10, 25, 50] as const).map((miles) => (
            <button
              key={miles}
              type="button"
              aria-pressed={interval === miles}
              disabled={loading}
              onClick={() => setInterval(miles)}
            >
              {miles} mi
            </button>
          ))}
        </div>
      </div>
      {formError ? (
        <p className="banner" role="alert">
          {formError}
        </p>
      ) : null}
      <div className="actions">
        <button className="primary" type="submit" disabled={loading}>
          {loading ? "Planning routes…" : "Plan routes"}
        </button>
        <button className="ghost" type="button" disabled={loading} onClick={useExample}>
          Dallas → Denver
        </button>
      </div>
    </form>
  );
}

function PlaceField({
  label,
  placeholder,
  value,
  onChange,
  disabled,
}: {
  label: string;
  placeholder: string;
  value: FieldState;
  onChange: (next: FieldState) => void;
  disabled: boolean;
}) {
  const listId = useId();
  const inputRef = useRef<HTMLInputElement>(null);
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState(false);
  const [results, setResults] = useState<Place[]>([]);
  const [active, setActive] = useState(0);
  const boxRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!focused || value.place || value.text.trim().length < 2) {
      setResults([]);
      if (!focused) setOpen(false);
      return;
    }
    const controller = new AbortController();
    const handle = window.setTimeout(() => {
      api
        .geocode(value.text, controller.signal)
        .then((places) => {
          if (controller.signal.aborted) return;
          setResults(places);
          setActive(0);
          setOpen(places.length > 0);
        })
        .catch(() => {
          if (!controller.signal.aborted) setResults([]);
        });
    }, 250);
    return () => {
      controller.abort();
      window.clearTimeout(handle);
    };
  }, [value.text, value.place, focused]);

  useEffect(() => {
    function onPointer(event: MouseEvent) {
      if (!boxRef.current?.contains(event.target as Node)) setOpen(false);
    }
    window.addEventListener("mousedown", onPointer);
    return () => window.removeEventListener("mousedown", onPointer);
  }, []);

  function pick(place: Place) {
    onChange({ text: place.label, place });
    setOpen(false);
  }

  return (
    <div className="field suggest" ref={boxRef}>
      <label htmlFor={listId}>{label}</label>
      <input
        id={listId}
        ref={inputRef}
        className="text-input"
        placeholder={placeholder}
        value={value.text}
        disabled={disabled}
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        aria-controls={`${listId}-list`}
        autoComplete="off"
        onChange={(event) => {
          onChange({ text: event.target.value, place: null });
          setOpen(true);
        }}
        onFocus={() => setFocused(true)}
        onBlur={() => {
          setFocused(false);
          window.setTimeout(() => setOpen(false), 120);
        }}
        onKeyDown={(event) => {
          if (!open || results.length === 0) return;
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setActive((current) => (current + 1) % results.length);
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActive((current) => (current - 1 + results.length) % results.length);
          } else if (event.key === "Enter" && open) {
            event.preventDefault();
            pick(results[active]);
          } else if (event.key === "Escape") {
            setOpen(false);
          }
        }}
      />
      {open && results.length > 0 ? (
        <ul id={`${listId}-list`} role="listbox">
          {results.map((place, index) => (
            <li key={`${place.label}-${place.lat}-${place.lon}`}>
              <button
                type="button"
                role="option"
                aria-selected={index === active}
                onMouseDown={(event) => event.preventDefault()}
                onMouseEnter={() => setActive(index)}
                onClick={() => pick(place)}
              >
                {place.label}
              </button>
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
