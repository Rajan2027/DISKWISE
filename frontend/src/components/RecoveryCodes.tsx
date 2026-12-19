import { useState, type FormEvent } from "react";
import { Copy, Download } from "lucide-react";
import { api } from "../services/api";
import { useTheme } from "../theme";
import { Button, Callout, ErrorNote, fmtDate, useAsync } from "./ui";

/** What the downloaded file says. Plain text, so it can be printed or kept in a password manager. */
export function codesFileText(codes: string[], email: string) {
  return [`DiskWise recovery codes for ${email}`, `Made on ${new Date().toLocaleDateString()}`, "",
    "Each code works once. If you forget your password, use one on the Forgot password page to set a new one.",
    "Keep this file private: anyone who has a code and your email address can reset your password.", "", ...codes, ""].join("\n");
}

export function RecoveryCodeList({ codes, email }: { codes: string[]; email: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try { await navigator.clipboard.writeText(codes.join("\n")); setCopied(true); }
    catch { /* clipboard blocked: the codes are plain text on screen and can still be selected */ }
  };
  const download = () => {
    const url = URL.createObjectURL(new Blob([codesFileText(codes, email)], { type: "text/plain" }));
    const link = document.createElement("a");
    link.href = url; link.download = "diskwise-recovery-codes.txt"; link.click();
    URL.revokeObjectURL(url);
  };
  return (
    <div className="space-y-3">
      <ol aria-label="Recovery codes" className="grid grid-cols-2 gap-2 rounded border border-line p-3 font-mono text-sm">
        {codes.map((code) => <li key={code} className="select-all tracking-wider">{code}</li>)}
      </ol>
      <div className="flex flex-wrap gap-2">
        <Button type="button" variant="secondary" onClick={copy}><Copy className="h-4 w-4" aria-hidden="true" />{copied ? "Copied" : "Copy codes"}</Button>
        <Button type="button" variant="secondary" onClick={download}><Download className="h-4 w-4" aria-hidden="true" />Download as text file</Button>
      </div>
    </div>
  );
}

/** Shown once, right after the account is created. The codes are not stored anywhere that can show them again. */
export function RecoveryCodesGate({ codes, email, onDone }: { codes: string[]; email: string; onDone: () => void }) {
  const { resolved } = useTheme();
  const [saved, setSaved] = useState(false);
  return (
    <div className={`workspace-shell auth-page theme-${resolved}`}>
      <main className="auth-main">
        <div className="auth-card" role="region" aria-labelledby="recovery-title">
          <h1 id="recovery-title">Save your recovery codes</h1>
          <p className="auth-lead">If you ever forget your password, one of these codes lets you set a new one. DiskWise has no email reset, and it cannot show these codes again.</p>
          <RecoveryCodeList codes={codes} email={email} />
          <label className="auth-terms">
            <input type="checkbox" checked={saved} onChange={(e) => setSaved(e.target.checked)} />
            <span>I have saved these codes somewhere safe.</span>
          </label>
          <Button type="button" className="w-full" disabled={!saved} onClick={onDone}>Continue to DiskWise</Button>
        </div>
      </main>
    </div>
  );
}

const lab = "block text-sm text-slate-300";
const inp = "mt-1 block w-full rounded border border-line bg-ink px-2 py-1.5 text-sm";

/** In Settings: how many codes are left, and a way to make a fresh set (which replaces the old ones). */
export function RecoveryCodesCard({ email }: { email: string }) {
  const status = useAsync(() => api.recoveryStatus(), []);
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const [codes, setCodes] = useState<string[]>();
  const submit = async (e: FormEvent) => {
    e.preventDefault(); setError(undefined);
    setBusy(true);
    try { setCodes((await api.generateRecoveryCodes(password)).recovery_codes); setPassword(""); status.reload(); }
    catch (err) { setError((err as Error).message); }
    finally { setBusy(false); }
  };
  const s = status.data;
  return (
    <section aria-labelledby="recovery-h" className="space-y-3 border-t border-line pt-5">
      <h2 id="recovery-h" className="text-sm font-semibold">Recovery codes</h2>
      <p className="text-sm text-mute">One-time codes that let you set a new password if you forget it. DiskWise has no email reset, so keep them somewhere safe.</p>
      {s && <p className="text-sm" role="status">
        {s.remaining === 0 ? "You have no recovery codes yet." : `You have ${s.remaining} of ${s.total} recovery codes left.`}
        {s.generated_at && <span className="text-mute"> Made {fmtDate(s.generated_at)}.</span>}
      </p>}
      {s && s.remaining > 0 && s.remaining <= 2 && <Callout tone="warn">You are running low. Make a new set before you run out.</Callout>}
      {codes ? (
        <div className="space-y-3">
          <Callout tone="success" role="status">Your new codes are below. The old ones no longer work. They are shown only now, so save them.</Callout>
          <RecoveryCodeList codes={codes} email={email} />
          <Button type="button" variant="secondary" onClick={() => setCodes(undefined)}>I have saved them</Button>
        </div>
      ) : (
        <form onSubmit={submit} className="space-y-3" noValidate>
          <label className={lab}>Your password<input className={inp} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} /></label>
          {error && <ErrorNote message={error} />}
          <Button type="submit" loading={busy} disabled={!password}>{s && s.remaining > 0 ? "Make new codes" : "Make recovery codes"}</Button>
          {s && s.remaining > 0 && <p className="text-sm text-mute">Making new codes replaces the old ones.</p>}
        </form>
      )}
    </section>
  );
}
