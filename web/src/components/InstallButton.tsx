import { useInstall } from "../app/install";

/** In the footer while the browser offers installation (specs/009 FR-013). */
export function InstallButton() {
  const install = useInstall();
  if (!install) return null;
  return (
    <p>
      <button type="button" className="install-button" onClick={install}>
        Install the app
      </button>
    </p>
  );
}
