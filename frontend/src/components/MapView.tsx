import { memo, useEffect, useMemo, useRef } from "react";
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, useMap, ZoomControl } from "react-leaflet";

import { formatMiles, formatWhen, RISK_COLORS, RISK_LABELS } from "../domain/format";
import type { Checkpoint, Corridor, RouteOption, RoutePlan } from "../domain/types";
import { CorridorHeat, type HeatPoint } from "./corridorLayer";

interface Props {
  plan: RoutePlan | null;
  selectedId: string | null;
  onSelect: (id: string) => void;
  corridor: Corridor | null;
  hour: number;
}

const TILES = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const ATTRIBUTION =
  '&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>';

export function MapView({ plan, selectedId, onSelect, corridor, hour }: Props) {
  const frames = useMemo(() => (corridor ? buildFrames(corridor) : []), [corridor]);
  const focusToken = plan
    ? `${plan.origin.label}|${plan.destination.label}|${plan.departure}|${plan.sample_interval_miles}`
    : "";

  return (
    <MapContainer
      center={[39.5, -98.35]}
      zoom={4}
      zoomControl={false}
      style={{ height: "100%", width: "100%" }}
    >
      <TileLayer attribution={ATTRIBUTION} url={TILES} />
      <ZoomControl position="topright" />
      <CorridorOverlay frames={frames} hour={hour} />
      {plan ? (
        <>
          <FitToPlan plan={plan} token={focusToken} />
          <RouteLayers
            plan={plan}
            selectedId={selectedId ?? plan.recommended_route_id}
            onSelect={onSelect}
          />
        </>
      ) : null}
    </MapContainer>
  );
}

const RouteLayers = memo(function RouteLayers({
  plan,
  selectedId,
  onSelect,
}: {
  plan: RoutePlan;
  selectedId: string;
  onSelect: (id: string) => void;
}) {
  const ordered = useMemo(() => {
    const rest = plan.routes.filter((route) => route.id !== selectedId);
    const selected = plan.routes.find((route) => route.id === selectedId);
    return selected ? [...rest, selected] : plan.routes;
  }, [plan.routes, selectedId]);

  return (
    <>
      {ordered.map((route) => (
        <RouteShape
          key={route.id}
          route={route}
          selected={route.id === selectedId}
          onSelect={onSelect}
        />
      ))}
    </>
  );
});

function RouteShape({
  route,
  selected,
  onSelect,
}: {
  route: RouteOption;
  selected: boolean;
  onSelect: (id: string) => void;
}) {
  const casing = useMemo(
    () => route.segments.flatMap((segment) => segment.path),
    [route.segments],
  );
  return (
    <>
      {route.recommended && casing.length > 1 ? (
        <Polyline
          positions={casing}
          pathOptions={{ color: "#e6c15a", weight: selected ? 14 : 10, opacity: 0.95 }}
        />
      ) : null}
      {route.segments.map((segment, index) =>
        segment.path.length > 1 ? (
          <Polyline
            key={`${route.id}-seg-${index}`}
            positions={segment.path}
            pathOptions={{
              color: RISK_COLORS[segment.risk],
              weight: selected ? 6 : 4,
              opacity: selected ? 0.95 : 0.42,
            }}
            eventHandlers={{ click: () => onSelect(route.id) }}
          />
        ) : null,
      )}
      {route.checkpoints.map((checkpoint) => (
        <CircleMarker
          key={`${route.id}-cp-${checkpoint.index}`}
          center={[checkpoint.lat, checkpoint.lon]}
          radius={selected ? 6 : 3.5}
          pathOptions={{
            className: "checkpoint-dot",
            color: "#fffdf8",
            weight: selected ? 2 : 1,
            fillColor: RISK_COLORS[checkpoint.risk],
            fillOpacity: selected ? 1 : 0.85,
          }}
          eventHandlers={{ click: () => onSelect(route.id) }}
        >
          <Popup>
            <CheckpointPopup routeName={route.name} checkpoint={checkpoint} />
          </Popup>
        </CircleMarker>
      ))}
    </>
  );
}

function CheckpointPopup({
  routeName,
  checkpoint,
}: {
  routeName: string;
  checkpoint: Checkpoint;
}) {
  const gust =
    checkpoint.wind_gust_mph === null ? "missing" : `${checkpoint.wind_gust_mph.toFixed(1)} mph`;
  return (
    <div className="popup">
      <strong>
        {routeName} · mile {Math.round(checkpoint.distance_miles)}
      </strong>
      <span className={`pill pill-${checkpoint.risk}`}>{RISK_LABELS[checkpoint.risk]}</span>
      <p>{formatWhen(checkpoint.eta)}</p>
      <p>
        Gust {gust} · sustained {checkpoint.wind_sustained_mph.toFixed(1)} mph
        {checkpoint.wind_source === "gust" ? " · gust used" : ` · ${checkpoint.wind_source} used`}
      </p>
      <p>
        Rain {checkpoint.rain_in_hr.toFixed(2)} in/hr · snow {checkpoint.snow_in_hr.toFixed(2)} in/hr
        {checkpoint.segment_miles > 0 ? ` · ${formatMiles(checkpoint.segment_miles, 1)} in this sample` : ""}
      </p>
      <ul>
        {checkpoint.reasons.map((reason) => (
          <li key={reason}>{reason}</li>
        ))}
      </ul>
      {checkpoint.extrapolated ? <p>Nearest forecast hour; the ETA is outside the hourly grid.</p> : null}
    </div>
  );
}

function FitToPlan({ plan, token }: { plan: RoutePlan; token: string }) {
  const map = useMap();
  useEffect(() => {
    const points: [number, number][] = [];
    for (const route of plan.routes) {
      for (const segment of route.segments) points.push(...segment.path);
      for (const checkpoint of route.checkpoints) points.push([checkpoint.lat, checkpoint.lon]);
    }
    if (points.length < 2) return;
    map.fitBounds(points, { padding: [48, 48] });
  }, [map, token, plan]);
  return null;
}

function CorridorOverlay({ frames, hour }: { frames: HeatPoint[][]; hour: number }) {
  const map = useMap();
  const layerRef = useRef<CorridorHeat | null>(null);

  useEffect(() => {
    if (frames.length === 0) return;
    const layer = new CorridorHeat(frames, hour);
    layer.addTo(map);
    layerRef.current = layer;
    return () => {
      layer.remove();
      layerRef.current = null;
    };
    // The hour effect below moves the frame without rebuilding the canvas.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, frames]);

  useEffect(() => {
    layerRef.current?.setHour(hour);
  }, [hour, frames]);

  return null;
}

function buildFrames(corridor: Corridor): HeatPoint[][] {
  return corridor.risk.map((row) =>
    row.map((risk, index) => ({
      lat: corridor.points[index]?.lat ?? 0,
      lon: corridor.points[index]?.lon ?? 0,
      risk,
    })),
  );
}
