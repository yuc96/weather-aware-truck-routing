import { RISK_COLORS, RISK_LABELS, RISK_ORDER } from "../domain/format";

export function Legend() {
  return (
    <div className="overlay legend">
      <strong>Checkpoint risk</strong>
      <ul>
        {RISK_ORDER.map((level) => (
          <li key={level}>
            <i style={{ background: RISK_COLORS[level] }} />
            {RISK_LABELS[level]}
          </li>
        ))}
      </ul>
      <p>Gold casing marks the recommendation. Click a line to inspect it. Tiles © OpenStreetMap.</p>
    </div>
  );
}
