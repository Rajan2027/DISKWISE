import { useEffect, useState } from "react";
import { api } from "./services/api";
import type { Preferences } from "./types/api";

/** Same values the server uses when nothing has been saved. */
export const DEFAULT_PREFERENCES: Preferences = {
  viewer: { scaling: "percentile", colormap: "inferno" },
  preprocessing: { preset: "legacy", target_size: 128, fits_plane: 0 },
  training: { epochs: 80, batch_size: 32, learning_rate: 0.0003, weight_decay: 0.0001, latent_dim: 128, validation_fraction: 0.2, device: "auto" },
  clustering: { umap_components: 2, space: "umap", seed: 42, selection: "eom", stability_check: false },
};

let cache: Preferences | undefined;
let inflight: Promise<Preferences> | undefined;

/** Forget what was loaded (on sign-in, sign-out and in tests). */
export function resetPreferencesCache() { cache = undefined; inflight = undefined; }
export function setPreferencesCache(preferences: Preferences) { cache = preferences; inflight = undefined; }

function load(): Promise<Preferences> {
  inflight ??= api.settings().then((r) => (cache = r.preferences)).catch(() => { inflight = undefined; return DEFAULT_PREFERENCES; });
  return inflight;
}

/** The researcher's saved defaults for forms. Falls back silently to the built-in defaults if they cannot be loaded. */
export function usePreferences() {
  const [state, setState] = useState<{ prefs: Preferences; loaded: boolean }>(() => (cache ? { prefs: cache, loaded: true } : { prefs: DEFAULT_PREFERENCES, loaded: false }));
  useEffect(() => {
    if (state.loaded) return;
    let alive = true;
    load().then((prefs) => { if (alive) setState({ prefs, loaded: true }); });
    return () => { alive = false; };
  }, []); // eslint-disable-line react-hooks/exhaustive-deps
  return state;
}
