import { useState } from "react";
import { THEMES, saveTheme, savedTheme, type Theme } from "./theme";

/** Choose the look of the dashboard, which this browser remembers. */
export function Appearance() {
  const [chosen, setChosen] = useState(savedTheme);
  return (
    <section className="panel" aria-labelledby="appearance">
      <h2 id="appearance">Appearance</h2>
      <p className="lead">This browser remembers your choice.</p>
      <div className="choices" role="radiogroup" aria-labelledby="appearance">
        {(Object.keys(THEMES) as Theme[]).map((theme) => (
          <label key={theme}>
            <input
              type="radio"
              name="theme"
              checked={theme === chosen}
              onChange={() => {
                saveTheme(theme);
                setChosen(theme);
              }}
            />
            {THEMES[theme]}
          </label>
        ))}
      </div>
    </section>
  );
}
