export type RiskLevel = "low" | "moderate" | "high" | "severe" | "no_travel";

export interface Place {
  label: string;
  lat: number;
  lon: number;
}

export interface Checkpoint {
  index: number;
  lat: number;
  lon: number;
  distance_miles: number;
  segment_miles: number;
  eta: string;
  risk: RiskLevel;
  wind_risk: RiskLevel;
  rain_risk: RiskLevel;
  snow_risk: RiskLevel;
  wind_gust_mph: number | null;
  wind_sustained_mph: number;
  wind_used_mph: number;
  wind_source: string;
  rain_in_hr: number;
  snow_in_hr: number;
  extrapolated: boolean;
  reasons: string[];
}

export interface Segment {
  risk: RiskLevel;
  miles: number;
  path: [number, number][];
}

export interface RouteOption {
  id: string;
  name: string;
  provider_label: string;
  distance_miles: number;
  duration_seconds: number;
  drivable: boolean;
  rank: number;
  recommended: boolean;
  no_travel_miles: number;
  severe_miles: number;
  high_miles: number;
  moderate_miles: number;
  low_miles: number;
  average_risk: number;
  checkpoints: Checkpoint[];
  segments: Segment[];
}

export interface RoutePlan {
  origin: Place;
  destination: Place;
  departure: string;
  load_weight_lb: number;
  sample_interval_miles: number;
  wind_metric: string;
  recommended_route_id: string;
  notes: string[];
  routes: RouteOption[];
}

export interface Corridor {
  load_weight_lb: number;
  generated_at: string;
  hours: string[];
  points: { lat: number; lon: number }[];
  risk: RiskLevel[][];
  wind_mph: number[][];
  rain_in_hr: number[][];
  snow_in_hr: number[][];
}

export interface PlanInput {
  origin: string | Place;
  destination: string | Place;
  departure: string;
  load_weight_lb: number;
  sample_interval_miles: 10 | 25 | 50;
}

export interface CorridorQuery {
  south: number;
  west: number;
  north: number;
  east: number;
  load_weight_lb: number;
}
