import { useEffect, useState } from "react";
import { api } from "../services/api";
import type { Cmap, Preferences, Scaling } from "../types/api";
import { CMAPS } from "../lib/display";
import { useAuth } from "../auth/AuthContext";
import { useTheme, type ThemePreference } from "../theme";
import { setPreferencesCache } from "../preferences";
import { useConfirm } from "../components/confirm";
import { RecoveryCodesCard } from "../components/RecoveryCodes";
import { Button, Callout, Card, ErrorNote, PageHeader, Spinner, TabPanel, Tabs, fmtDate, useAsync } from "../components/ui";

const TABS = [{ id: "appearance", label: "Appearance" }, { id: "defaults", label: "Defaults" }, { id: "security", label: "Password" }, { id: "activity", label: "Sessions & activity" }];
const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";
const num = `${inp} font-mono`;
const lab = "block text-sm text-slate-300";
const hint = "mt-1 block text-xs text-mute";

// ---------------------------------------------------------------------------------------------- appearance
const THEMES: { id: ThemePreference; label: string; text: string }[] = [
  { id: "system", label: "Match my system", text: "Follows your operating system's light or dark setting and changes with it." },
  { id: "dark", label: "Dark", text: "Low glare for long sessions. This is the default." },
  { id: "light", label: "Light", text: "Paper-toned background for bright rooms and printing." },
];

function Appearance() {
  const { preference, resolved, setPreference } = useTheme();
  return (
    <fieldset className="max-w-xl space-y-2">
      <legend className="mb-2 text-sm font-semibold">Theme</legend>
      {THEMES.map((t) => (
        <label key={t.id} className="flex cursor-pointer items-start gap-3 rounded border border-line p-3 hover:bg-raised has-[:checked]:border-accent">
          <input type="radio" name="theme" className="mt-1" checked={preference === t.id} onChange={() => setPreference(t.id)} />
          <span><span className="block text-sm font-medium text-slate-100">{t.label}</span><span className="block text-sm text-mute">{t.text}</span></span>
        </label>))}
      <p className="pt-1 text-sm text-mute" role="status">Showing the {resolved} theme. The choice is remembered on this device.</p>
    </fieldset>
  );
}

// ---------------------------------------------------------------------------------------------- defaults
type Draft = { [S in keyof Preferences]: { [K in keyof Preferences[S]]: Preferences[S][K] extends number ? string : Preferences[S][K] } };
const toDraft = (p: Preferences): Draft => ({
  viewer: { ...p.viewer },
  preprocessing: { preset: p.preprocessing.preset, target_size: String(p.preprocessing.target_size), fits_plane: String(p.preprocessing.fits_plane) },
  training: { epochs: String(p.training.epochs), batch_size: String(p.training.batch_size), learning_rate: String(p.training.learning_rate), weight_decay: String(p.training.weight_decay),
    latent_dim: String(p.training.latent_dim), validation_fraction: String(p.training.validation_fraction), device: p.training.device },
  clustering: { umap_components: String(p.clustering.umap_components), space: p.clustering.space, seed: String(p.clustering.seed), selection: p.clustering.selection, stability_check: p.clustering.stability_check },
});

/** Turn the form back into preferences, or say what is wrong. The server checks the same ranges. */
export function fromDraft(d: Draft): { prefs?: Preferences; errors: string[] } {
  const errors: string[] = [];
  const int = (v: string, name: string, lo: number, hi: number) => { const n = Number(v); if (v.trim() === "" || !Number.isInteger(n) || n < lo || n > hi) { errors.push(`${name} must be a whole number from ${lo} to ${hi}.`); return lo; } return n; };
  const real = (v: string, name: string, lo: number, hi: number, loOpen = false) => { const n = Number(v); if (v.trim() === "" || !Number.isFinite(n) || n > hi || (loOpen ? n <= lo : n < lo)) { errors.push(`${name} must be ${loOpen ? "above" : "at least"} ${lo} and at most ${hi}.`); return lo; } return n; };
  const prefs: Preferences = {
    viewer: { scaling: d.viewer.scaling as Scaling, colormap: d.viewer.colormap as Cmap },
    preprocessing: { preset: d.preprocessing.preset, target_size: Number(d.preprocessing.target_size), fits_plane: int(d.preprocessing.fits_plane, "FITS plane", 0, 16) },
    training: { epochs: int(d.training.epochs, "Epochs", 1, 1000), batch_size: int(d.training.batch_size, "Batch size", 1, 512), learning_rate: real(d.training.learning_rate, "Learning rate", 0, 1, true),
      weight_decay: real(d.training.weight_decay, "Weight decay", 0, 1), latent_dim: int(d.training.latent_dim, "Latent dimension", 2, 1024), validation_fraction: real(d.training.validation_fraction, "Validation fraction", 0, 0.5), device: d.training.device },
    clustering: { umap_components: Number(d.clustering.umap_components) as 2 | 3, space: d.clustering.space, seed: int(d.clustering.seed, "Seed", 0, 2147483647), selection: d.clustering.selection, stability_check: d.clustering.stability_check },
  };
  return errors.length ? { errors } : { prefs, errors };
}

function DefaultsForm({ initial, customized }: { initial: Preferences; customized: boolean }) {
  const confirm = useConfirm();
  const [saved, setSaved] = useState(toDraft(initial));
  const [draft, setDraft] = useState(saved);
  const [isCustom, setIsCustom] = useState(customized);
  const [errors, setErrors] = useState<string[]>([]);
  const [serverErr, setServerErr] = useState<string>();
  const [done, setDone] = useState<string>();
  const [busy, setBusy] = useState(false);
  const dirty = JSON.stringify(draft) !== JSON.stringify(saved);
  const set = <S extends keyof Draft, K extends keyof Draft[S]>(section: S, key: K, value: Draft[S][K]) => { setDraft((d) => ({ ...d, [section]: { ...d[section], [key]: value } }) as Draft); setDone(undefined); };
  const adopt = (p: Preferences, custom: boolean) => { const d = toDraft(p); setSaved(d); setDraft(d); setIsCustom(custom); setPreferencesCache(p); };

  const save = async () => {
    setDone(undefined); setServerErr(undefined);
    const { prefs, errors: found } = fromDraft(draft);
    setErrors(found);
    if (!prefs) return;
    setBusy(true);
    try { const r = await api.saveSettings(prefs); adopt(r.preferences, r.customized); setDone("Defaults saved. New forms start with these values; analyses you already ran are not changed."); }
    catch (e) { setServerErr((e as Error).message); }
    finally { setBusy(false); }
  };
  const reset = async () => {
    if (!(await confirm({ title: "Reset defaults", message: "Go back to the built-in defaults for every setting on this tab? Analyses you already ran are not affected.", confirmLabel: "Reset defaults", tone: "danger" }))) return;
    setBusy(true); setServerErr(undefined); setErrors([]);
    try { const r = await api.resetSettings(); adopt(r.preferences, r.customized); setDone("Defaults reset to the built-in values."); }
    catch (e) { setServerErr((e as Error).message); }
    finally { setBusy(false); }
  };

  const group = "space-y-3 rounded border border-line p-4";
  const legend = "px-1 text-sm font-semibold";
  return (
    <div className="space-y-4">
      <p className="max-w-3xl text-sm text-mute">These values fill the forms when you open them: the image viewer, preprocessing, training and clustering. You can still change them for any single run. {isCustom ? "You have saved your own defaults." : "Nothing is saved yet, so the built-in defaults apply."}</p>
      <div className="grid items-start gap-4 xl:grid-cols-2">
        <fieldset className={group}><legend className={legend}>Image viewer</legend>
          <label className={lab}>Scaling<select className={inp} value={draft.viewer.scaling} onChange={(e) => set("viewer", "scaling", e.target.value as Scaling)}>{["zscale", "percentile", "minmax", "asinh"].map((s) => <option key={s}>{s}</option>)}</select></label>
          <label className={lab}>Colormap<select className={inp} value={draft.viewer.colormap} onChange={(e) => set("viewer", "colormap", e.target.value as Cmap)}>{CMAPS.map((s) => <option key={s}>{s}</option>)}</select></label>
          <span className={hint}>Display only; the stored FITS is never changed.</span>
        </fieldset>

        <fieldset className={group}><legend className={legend}>Preprocessing</legend>
          <label className={lab}>Preset<select className={inp} value={draft.preprocessing.preset} onChange={(e) => set("preprocessing", "preset", e.target.value as Preferences["preprocessing"]["preset"])}><option value="legacy">Legacy (ZScale + background subtraction)</option><option value="notebook">Notebook (PDF order: background on full image, then resize)</option><option value="flux_preserving">Flux-preserving (no clipping)</option></select></label>
          <label className={lab}>Image size<select className={inp} value={draft.preprocessing.target_size} onChange={(e) => set("preprocessing", "target_size", e.target.value)}>{[64, 96, 128, 192, 256].map((s) => <option key={s} value={s}>{s} px</option>)}</select></label>
          <label className={lab}>FITS plane<input className={num} inputMode="numeric" value={draft.preprocessing.fits_plane} onChange={(e) => set("preprocessing", "fits_plane", e.target.value)} /><span className={hint}>0 to 16. Plane 0 is the image in the usual 4-plane layout.</span></label>
        </fieldset>

        <fieldset className={group}><legend className={legend}>Training</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={lab}>Epochs<input className={num} inputMode="numeric" value={draft.training.epochs} onChange={(e) => set("training", "epochs", e.target.value)} /></label>
            <label className={lab}>Batch size<input className={num} inputMode="numeric" value={draft.training.batch_size} onChange={(e) => set("training", "batch_size", e.target.value)} /></label>
            <label className={lab}>Learning rate<input className={num} value={draft.training.learning_rate} onChange={(e) => set("training", "learning_rate", e.target.value)} /></label>
            <label className={lab}>Weight decay<input className={num} value={draft.training.weight_decay} onChange={(e) => set("training", "weight_decay", e.target.value)} /></label>
            <label className={lab}>Latent dimension<input className={num} inputMode="numeric" value={draft.training.latent_dim} onChange={(e) => set("training", "latent_dim", e.target.value)} /></label>
            <label className={lab}>Validation fraction<input className={num} value={draft.training.validation_fraction} onChange={(e) => set("training", "validation_fraction", e.target.value)} /></label>
          </div>
          <label className={lab}>Device<select className={inp} value={draft.training.device} onChange={(e) => set("training", "device", e.target.value as Preferences["training"]["device"])}><option value="auto">auto</option><option value="cpu">cpu</option><option value="cuda">cuda</option></select></label>
          <span className={hint}>A validation fraction above 0 holds out whole simulations, which the validation checklist needs.</span>
        </fieldset>

        <fieldset className={group}><legend className={legend}>Clustering</legend>
          <div className="grid gap-3 sm:grid-cols-2">
            <label className={lab}>UMAP dimensions<select className={inp} value={draft.clustering.umap_components} onChange={(e) => set("clustering", "umap_components", e.target.value)}><option>2</option><option>3</option></select></label>
            <label className={lab}>Cluster in<select className={inp} value={draft.clustering.space} onChange={(e) => set("clustering", "space", e.target.value as Preferences["clustering"]["space"])}><option value="umap">UMAP space</option><option value="latent">PCA latent space</option></select></label>
            <label className={lab}>Seed<input className={num} inputMode="numeric" value={draft.clustering.seed} onChange={(e) => set("clustering", "seed", e.target.value)} /></label>
            <label className={lab}>Cluster selection<select className={inp} value={draft.clustering.selection} onChange={(e) => set("clustering", "selection", e.target.value as Preferences["clustering"]["selection"])}><option value="eom">eom (default)</option><option value="leaf">leaf (finer clusters)</option></select></label>
          </div>
          <label className="flex min-h-9 items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={draft.clustering.stability_check} onChange={(e) => set("clustering", "stability_check", e.target.checked)} /> Run the seed-stability check by default (slower)</label>
        </fieldset>
      </div>

      {errors.length > 0 && <ErrorNote message={errors.join(" ")} />}
      {serverErr && <ErrorNote message={serverErr} />}
      {done && <Callout tone="success" role="status">{done}</Callout>}
      <div className="flex flex-wrap items-center gap-3">
        <Button onClick={save} loading={busy} disabled={!dirty}>Save defaults</Button>
        <Button variant="secondary" onClick={() => { setDraft(saved); setErrors([]); setDone(undefined); }} disabled={!dirty || busy}>Discard changes</Button>
        <Button variant="danger" onClick={reset} disabled={busy || (!isCustom && !dirty)}>Reset to built-in defaults</Button>
      </div>
    </div>
  );
}

function Defaults() {
  const q = useAsync(() => api.settings(), []);
  if (q.loading) return <Spinner />;
  if (q.error || !q.data) return <ErrorNote message={q.error ?? "Settings unavailable"} onRetry={q.reload} />;
  return <DefaultsForm initial={q.data.preferences} customized={q.data.customized} />;
}

// ---------------------------------------------------------------------------------------------- password
function Security() {
  const { user } = useAuth();
  const [f, setF] = useState({ current: "", next: "", confirm: "" });
  const [show, setShow] = useState(false);
  const [error, setError] = useState<string>();
  const [done, setDone] = useState<string>();
  const [busy, setBusy] = useState(false);
  const type = show ? "text" : "password";
  const submit = async (e: React.FormEvent) => {
    e.preventDefault(); setError(undefined); setDone(undefined);
    if (f.next.length < 12) { setError("The new password must be at least 12 characters."); return; }
    if (f.next === f.current) { setError("The new password must be different from the current one."); return; }
    if (f.next !== f.confirm) { setError("The new password and its confirmation do not match."); return; }
    setBusy(true);
    try {
      const r = await api.changePassword(f.current, f.next);
      setF({ current: "", next: "", confirm: "" });
      setDone(r.sessions_signed_out ? `Password changed. ${r.sessions_signed_out} other signed-in session${r.sessions_signed_out === 1 ? " was" : "s were"} signed out.` : "Password changed. No other sessions were signed in.");
    } catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  };
  return (
    <div className="max-w-md space-y-5">
      <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-sm">
        <dt className="text-mute">Signed in as</dt><dd className="font-mono">{user?.email}</dd>
        <dt className="text-mute">Role</dt><dd>{user?.role}</dd>
      </dl>
      <form onSubmit={submit} className="space-y-3" noValidate>
        <h2 className="text-sm font-semibold">Change password</h2>
        <label className={lab}>Current password<input className={inp} type={type} autoComplete="current-password" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} /></label>
        <div><label className={lab}>New password<input aria-describedby="new-password-hint" className={inp} type={type} autoComplete="new-password" value={f.next} onChange={(e) => setF({ ...f, next: e.target.value })} /></label><span id="new-password-hint" className={hint}>At least 12 characters.</span></div>
        <label className={lab}>Confirm new password<input className={inp} type={type} autoComplete="new-password" value={f.confirm} onChange={(e) => setF({ ...f, confirm: e.target.value })} /></label>
        <label className="flex min-h-9 items-center gap-2 text-sm text-slate-300"><input type="checkbox" checked={show} onChange={(e) => setShow(e.target.checked)} /> Show passwords</label>
        {error && <ErrorNote message={error} />}
        {done && <Callout tone="success" role="status">{done}</Callout>}
        <Button type="submit" loading={busy} disabled={!f.current || !f.next || !f.confirm}>Change password</Button>
        <p className="text-sm text-mute">Changing your password signs out every other session. This one stays signed in.</p>
      </form>
      <RecoveryCodesCard email={user?.email ?? ""} />
    </div>
  );
}

// ---------------------------------------------------------------------------------------------- sessions & activity
function Activity() {
  const sessions = useAsync(() => api.sessions(), []);
  const audit = useAsync(() => api.auditEvents(), []);
  const [busy, setBusy] = useState<number | null>(null);
  const [message, setMessage] = useState("");
  const revoke = async (id: number) => {
    setBusy(id); setMessage("");
    try { await api.revokeSession(id); setMessage("Session revoked. If it was this one, sign in again."); sessions.reload(); audit.reload(); }
    catch (e) { setMessage(e instanceof Error ? e.message : "Could not revoke session"); }
    finally { setBusy(null); }
  };
  return (
    <div className="grid items-start gap-6 xl:grid-cols-2">
      <section aria-labelledby="sessions-h">
        <h2 id="sessions-h" className="mb-2 text-sm font-semibold">Active sessions</h2>
        {sessions.loading ? <Spinner /> : sessions.error ? <ErrorNote message={sessions.error} onRetry={sessions.reload} /> : !sessions.data?.length ? <p className="text-sm text-mute">No active sessions found.</p> : (
          <ul className="divide-y divide-line rounded border border-line">{sessions.data.map((s) => (
            <li key={s.id} className="flex flex-wrap items-center justify-between gap-3 p-3">
              <div className="min-w-0"><div className="text-sm font-medium">{s.current ? "This session" : "Other session"} · #{s.id}</div>
                <div className="text-sm text-mute">Started {fmtDate(s.created_at)} · expires {fmtDate(s.expires_at)}</div>
                <div className="max-w-md truncate text-sm text-mute" title={s.user_agent ?? undefined}>{s.user_agent || "Browser details unavailable"}</div></div>
              <Button variant="danger" disabled={busy === s.id} onClick={() => void revoke(s.id)}>{busy === s.id ? "Revoking…" : "Revoke"}</Button>
            </li>))}</ul>)}
        {message && <p role="status" className="mt-2 text-sm text-mute">{message}</p>}
      </section>
      <section aria-labelledby="activity-h">
        <h2 id="activity-h" className="mb-2 text-sm font-semibold">Security activity</h2>
        {audit.loading ? <Spinner /> : audit.error ? <ErrorNote message={audit.error} onRetry={audit.reload} /> : !audit.data?.items.length ? <p className="text-sm text-mute">No security events recorded yet.</p> : (
          <ul className="divide-y divide-line rounded border border-line">{audit.data.items.map((e) => (
            <li key={e.id} className="flex flex-wrap items-center justify-between gap-2 p-3 text-sm"><span className="font-medium">{e.action.replaceAll(".", " · ").replaceAll("_", " ")}</span><span className="text-mute">{fmtDate(e.created_at)}</span></li>))}</ul>)}
        <p className="mt-2 text-sm text-mute">Only events the application records appear here. It is not a complete record of every research-data operation.</p>
      </section>
    </div>
  );
}

export default function Settings() {
  const [tab, setTab] = useState("appearance");
  useEffect(() => { document.title = "Settings · DiskWise"; }, []);
  return (
    <div className="space-y-6">
      <PageHeader title="Settings" description="Appearance, defaults for new analyses, your password, and sign-in activity." />
      <Card>
        <Tabs tabs={TABS} value={tab} onChange={setTab} label="Settings sections" />
        <TabPanel id={tab}>
          {tab === "appearance" && <Appearance />}
          {tab === "defaults" && <Defaults />}
          {tab === "security" && <Security />}
          {tab === "activity" && <Activity />}
        </TabPanel>
      </Card>
    </div>
  );
}
