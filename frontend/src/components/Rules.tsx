export function Rules() {
  return (
    <details className="rules">
      <summary>How risk is scored</summary>
      <div>
        <p>A checkpoint takes the worst of wind, rain, and snow at the truck’s ETA.</p>
        <table>
          <thead>
            <tr>
              <th>Condition</th>
              <th>Low</th>
              <th>Moderate</th>
              <th>High</th>
              <th>Severe</th>
              <th>No Travel</th>
            </tr>
          </thead>
          <tbody>
            <tr>
              <td>Wind</td>
              <td>&lt; 25</td>
              <td>25–34</td>
              <td>35–44</td>
              <td>45–54</td>
              <td>≥ 55 mph</td>
            </tr>
            <tr>
              <td>Rain</td>
              <td>&lt; 0.10</td>
              <td>0.10–0.25</td>
              <td>0.25–0.50</td>
              <td>0.50–1.00</td>
              <td>&gt; 1.00 in/hr</td>
            </tr>
            <tr>
              <td>Snow</td>
              <td>&lt; 0.5</td>
              <td>0.5–1.0</td>
              <td>1.0–2.0</td>
              <td>2.0–3.0</td>
              <td>&gt; 3.0 in/hr</td>
            </tr>
          </tbody>
        </table>
        <p>
          Values between the printed wind bands stay in the lower band: 34.9 mph is Moderate and 35.0
          is High. Shared rain and snow endpoints take the more severe side, except rain of 1.00 in/hr
          and snow of 3.0 in/hr, which stay Severe. Wind uses gusts. Load over 30,000 lb turns 45–54
          mph into No Travel; load over 40,000 lb turns 35–44 mph into Severe. Exactly 30,000 and
          40,000 do not.
        </p>
      </div>
    </details>
  );
}
