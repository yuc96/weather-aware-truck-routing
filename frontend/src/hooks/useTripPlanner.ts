import { useCallback, useRef, useState } from "react";

import { ApiError, api } from "../api/client";
import { boundsOf } from "../domain/format";
import type { Corridor, PlanInput, RoutePlan } from "../domain/types";

export function useTripPlanner() {
  const [plan, setPlan] = useState<RoutePlan | null>(null);
  const [corridor, setCorridor] = useState<Corridor | null>(null);
  const [planning, setPlanning] = useState(false);
  const [corridorLoading, setCorridorLoading] = useState(false);
  const [planError, setPlanError] = useState<string | null>(null);
  const [corridorError, setCorridorError] = useState<string | null>(null);
  const requestId = useRef(0);

  const planTrip = useCallback(async (input: PlanInput) => {
    const request = ++requestId.current;
    setPlanning(true);
    setPlanError(null);
    setCorridor(null);
    setCorridorError(null);
    try {
      const next = await api.plan(input);
      if (requestId.current !== request) return;
      setPlan(next);
      setPlanning(false);
      setCorridorLoading(true);
      try {
        const grid = await api.corridor({
          ...boundsOf(next),
          load_weight_lb: input.load_weight_lb,
        });
        if (requestId.current !== request) return;
        setCorridor(grid);
      } catch (error) {
        if (requestId.current !== request) return;
        setCorridorError(messageOf(error, "Could not load the corridor forecast."));
      } finally {
        if (requestId.current === request) setCorridorLoading(false);
      }
    } catch (error) {
      if (requestId.current !== request) return;
      setPlan(null);
      setPlanError(messageOf(error, "Could not plan that trip."));
      setPlanning(false);
    }
  }, []);

  return {
    plan,
    corridor,
    planning,
    corridorLoading,
    planError,
    corridorError,
    planTrip,
  };
}

function messageOf(error: unknown, fallback: string): string {
  if (error instanceof ApiError) return error.message;
  return fallback;
}
