import type { RiskLevel, RoutePlan } from "./types";

export const RISK_COLORS: Record<RiskLevel, string> = {
  low: "#2f9e6b",
  moderate: "#b8860b",
  high: "#d86112",
  severe: "#c73636",
  no_travel: "#6a2154",
};

export const RISK_LABELS: Record<RiskLevel, string> = {
  low: "Low",
  moderate: "Moderate",
  high: "High",
  severe: "Severe",
  no_travel: "No Travel",
};

export const RISK_ORDER: RiskLevel[] = ["low", "moderate", "high", "severe", "no_travel"];

export function formatDuration(seconds: number): string {
  const total = Math.max(0, Math.round(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.round((total % 3600) / 60);
  if (hours <= 0) return `${minutes} min`;
  return `${hours} h ${minutes.toString().padStart(2, "0")} min`;
}

export function formatMiles(miles: number, digits = 0): string {
  return `${miles.toLocaleString(undefined, {
    maximumFractionDigits: digits,
    minimumFractionDigits: digits,
  })} mi`;
}

export function formatWhen(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    weekday: "short",
    month: "short",
    day: "numeric",
    hour: "numeric",
    minute: "2-digit",
  }).format(date);
}

export function formatClock(iso: string): string {
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat(undefined, {
    month: "short",
    day: "numeric",
    hour: "numeric",
  }).format(date);
}

export function nextHourInputValue(from = new Date()): string {
  const date = new Date(from);
  date.setMinutes(0, 0, 0);
  date.setHours(date.getHours() + 1);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:00`;
}

export function localInputToIso(value: string): string | null {
  if (!value) return null;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return null;
  return date.toISOString();
}

export function boundsOf(plan: RoutePlan): {
  south: number;
  west: number;
  north: number;
  east: number;
} {
  let south = 90;
  let north = -90;
  let west = 180;
  let east = -180;
  const consider = (lat: number, lon: number) => {
    south = Math.min(south, lat);
    north = Math.max(north, lat);
    west = Math.min(west, lon);
    east = Math.max(east, lon);
  };
  for (const route of plan.routes) {
    for (const segment of route.segments) {
      for (const [lat, lon] of segment.path) consider(lat, lon);
    }
    for (const checkpoint of route.checkpoints) consider(checkpoint.lat, checkpoint.lon);
  }
  const latPad = Math.max(0.35, (north - south) * 0.08);
  const lonPad = Math.max(0.35, (east - west) * 0.08);
  return {
    south: south - latPad,
    west: west - lonPad,
    north: north + latPad,
    east: east + lonPad,
  };
}

export function hourIndexFor(hours: string[], iso: string | null): number {
  if (!iso || hours.length === 0) return 0;
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return 0;
  let best = 0;
  let bestDelta = Number.POSITIVE_INFINITY;
  hours.forEach((hour, index) => {
    const delta = Math.abs(new Date(hour).getTime() - target);
    if (delta < bestDelta) {
      bestDelta = delta;
      best = index;
    }
  });
  return bestDelta <= 60 * 60 * 1000 ? best : 0;
}
