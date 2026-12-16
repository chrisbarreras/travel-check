// An airport input with suggestions (specs/007-route-search FR-001, FR-016): the ARIA 1.2
// combobox pattern. Arrow keys move through the list, Enter chooses, Escape closes.
import { useId, useState, type ReactNode } from "react";
import { airportText, matchAirports } from "./airports";
import type { SearchAirport } from "./useSearch";

export function AirportCombobox({
  label,
  airports,
  value,
  onChange,
  onFocus,
  empty,
}: {
  label: string;
  airports: readonly SearchAirport[];
  value: SearchAirport | null;
  onChange: (airport: SearchAirport | null) => void;
  /** Called on first focus, to load the airport list. */
  onFocus?: () => void;
  /** Shown when the text matches none of `airports`. */
  empty?: (text: string) => ReactNode;
}) {
  const id = useId();
  const [text, setText] = useState(value ? airportText(value) : "");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const shownText = value && !open ? airportText(value) : text;
  const options = open ? matchAirports(airports, text) : [];
  // Not part of the popup: it can hold links, so it stays when the field loses focus
  // (specs/008 review round 6).
  const unmatched =
    value === null && text.trim() !== "" && matchAirports(airports, text, 1).length === 0;
  const listId = `${id}-list`;
  const optionId = (k: number) => `${id}-option-${String(k)}`;

  const choose = (a: SearchAirport) => {
    onChange(a);
    setText(airportText(a));
    setOpen(false);
  };

  return (
    <div className="combobox">
      <label htmlFor={`${id}-input`}>{label}</label>
      <input
        id={`${id}-input`}
        type="text"
        role="combobox"
        autoComplete="off"
        spellCheck={false}
        aria-autocomplete="list"
        aria-expanded={options.length > 0}
        aria-controls={listId}
        aria-activedescendant={options.length > 0 ? optionId(active) : undefined}
        placeholder="City or airport code"
        value={shownText}
        onFocus={() => {
          onFocus?.();
        }}
        onChange={(e) => {
          setText(e.target.value);
          setOpen(true);
          setActive(0);
          if (value) onChange(null);
        }}
        onKeyDown={(e) => {
          if (e.key === "ArrowDown") {
            e.preventDefault();
            setOpen(true);
            setActive((k) => Math.min(k + 1, Math.max(options.length - 1, 0)));
          } else if (e.key === "ArrowUp") {
            e.preventDefault();
            setActive((k) => Math.max(k - 1, 0));
          } else if (e.key === "Enter") {
            const a = options[active];
            if (a) {
              e.preventDefault();
              choose(a);
            }
          } else if (e.key === "Escape") {
            setOpen(false);
          }
        }}
        onBlur={() => {
          // A click on an option lands first (onMouseDown below).
          setOpen(false);
        }}
      />
      <div id={listId} role="listbox" aria-label={`${label} suggestions`} className="combobox-list">
        {options.map((a, k) => (
          <div
            key={a.code}
            id={optionId(k)}
            role="option"
            tabIndex={-1}
            aria-selected={k === active}
            className={k === active ? "active" : undefined}
            onMouseDown={(e) => {
              e.preventDefault();
              choose(a);
            }}
          >
            {a.city} ({a.code}) <span className="muted">{a.name}</span>
          </div>
        ))}
      </div>
      {/* Always on the page, so screen readers announce its message (review round 7). */}
      <div role="status" aria-live="polite" className="combobox-empty">
        {unmatched && empty ? empty(text) : null}
      </div>
    </div>
  );
}
