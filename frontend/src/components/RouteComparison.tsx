import { formatDuration, formatMiles, RISK_COLORS, RISK_LABELS, RISK_ORDER } from "../domain/format";
import type { RiskLevel, RouteOption, RoutePlan } from "../domain/types";

interface Props {
  plan: RoutePlan;
  selectedId: string | null;
  onSelect: (id: string) => void;
}

export function RouteComparison({ plan, selectedId, onSelect }: Props) {
  const recommended = plan.routes.find((route) => route.recommended);
  return (
    <section className="comparison">
      <header className="section-head">
        <h2>Route comparison</h2>
        <p>
          {plan.origin.label} → {plan.destination.label}
          <span>
            {" "}
            · {plan.sample_interval_miles} mi samples · {plan.load_weight_lb.toLocaleString()} lb ·
            wind {plan.wind_metric}
          </span>
        </p>
      </header>
      {recommended && !recommended.drivable ? (
        <p className="banner" role="status">
          Every option has a No Travel stretch. Route {recommended.name.replace("Route ", "")} is the
          least dangerous, not a clearance to drive.
        </p>
      ) : null}
      <div className="table-wrap">
        <table>
          <thead>
            <tr>
              <th>Route</th>
              <th>Time</th>
              <th title="No Travel miles">NT</th>
              <th title="Severe miles">Sev</th>
              <th title="High miles">High</th>
              <th title="Mile-weighted average risk, 0 to 4">Avg</th>
            </tr>
          </thead>
          <tbody>
            {plan.routes.map((route) => (
              <tr
                key={route.id}
                className={route.id === selectedId ? "selected" : undefined}
                onClick={() => onSelect(route.id)}
                aria-selected={route.id === selectedId}
              >
                <td>
                  <div className="route-name">
                    <span className="shield" aria-hidden>
                      {route.name.replace("Route ", "")}
                    </span>
                    <span>
                      <strong>{route.name}</strong>
                      {route.recommended ? <em className="badge">Recommended</em> : null}
                      <small>
                        {formatMiles(route.distance_miles)} · {route.provider_label}
                        {route.drivable ? "" : " · not drivable"}
                      </small>
                    </span>
                  </div>
                  <MileBar route={route} />
                </td>
                <td>{formatDuration(route.duration_seconds)}</td>
                <td>{formatMiles(route.no_travel_miles)}</td>
                <td>{formatMiles(route.severe_miles)}</td>
                <td>{formatMiles(route.high_miles)}</td>
                <td>{route.average_risk.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <ol className="rank-key">
        <li>Fewest No Travel miles</li>
        <li>Fewest Severe miles</li>
        <li>Fewest High miles</li>
        <li>Lowest average risk</li>
        <li>Shortest time</li>
      </ol>
      {plan.notes.length > 0 ? (
        <details className="notes">
          <summary>Assumptions on this plan</summary>
          <ul>
            {plan.notes.map((note) => (
              <li key={note}>{note}</li>
            ))}
          </ul>
        </details>
      ) : null}
    </section>
  );
}

function MileBar({ route }: { route: RouteOption }) {
  const total = route.distance_miles || 1;
  const miles: Record<RiskLevel, number> = {
    low: route.low_miles,
    moderate: route.moderate_miles,
    high: route.high_miles,
    severe: route.severe_miles,
    no_travel: route.no_travel_miles,
  };
  return (
    <div className="bar" aria-hidden>
      {RISK_ORDER.map((level) =>
        miles[level] > 0 ? (
          <span
            key={level}
            title={`${RISK_LABELS[level]} ${formatMiles(miles[level], 1)}`}
            style={{
              width: `${(miles[level] / total) * 100}%`,
              background: RISK_COLORS[level],
            }}
          />
        ) : null,
      )}
    </div>
  );
}
