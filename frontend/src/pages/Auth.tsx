import { useEffect, useId, useState, type FormEvent } from "react";
import { Link, Navigate, useNavigate } from "react-router-dom";
import { Check, Circle } from "lucide-react";
import { useAuth } from "../auth/AuthContext";
import { useTheme } from "../theme";
import { Button, ErrorNote } from "../components/ui";

const MIN_PASSWORD = 12;
const STEPS = ["Upload and inspect FITS images", "Preprocess them with a recorded recipe", "Train an autoencoder on the shapes", "Extract features and cluster them", "Validate the result", "Export a report"];

function BrandMark() {
  return (
    <svg viewBox="0 0 32 32" aria-hidden="true" fill="none" stroke="currentColor">
      <g transform="rotate(-25 16 16)"><ellipse cx="16" cy="16" rx="13.5" ry="6.5" strokeWidth="2" /><ellipse cx="16" cy="16" rx="8.5" ry="4.1" strokeWidth="1.3" opacity=".6" /><ellipse cx="16" cy="16" rx="3" ry="1.5" fill="currentColor" stroke="none" /></g>
    </svg>
  );
}

/** Two columns on wide screens (what DiskWise is, then the form); the form alone on narrow ones. */
function AuthLayout({ title, lead, children, footer }: { title: string; lead: string; children: React.ReactNode; footer: React.ReactNode }) {
  const { resolved } = useTheme();
  useEffect(() => { document.title = `${title} · DiskWise`; }, [title]);
  return (
    <div className={`workspace-shell auth-page theme-${resolved}`}>
      <a className="skip-to-content" href="#auth-main">Skip to the form</a>
      <aside className="auth-aside" aria-label="About DiskWise">
        <Link to="/" className="auth-brand"><BrandMark /><span>DiskWise</span></Link>
        <div className="auth-aside-body">
          <p className="auth-tagline">A workbench for the shapes of protoplanetary disks</p>
          <p>Upload ALMA-style FITS images, learn compact features from their morphology, cluster them, and test the result before you rely on it.</p>
          <ol className="auth-steps">{STEPS.map((s, i) => <li key={s}><span aria-hidden="true">{i + 1}</span><span>{s}</span></li>)}</ol>
          <p className="auth-note">Structures it finds are candidate morphological features, not planet detections.</p>
        </div>
        <Link to="/" className="auth-back">← Back to the introduction</Link>
      </aside>
      <main id="auth-main" className="auth-main">
        <div className="auth-card">
          <h1>{title}</h1>
          <p className="auth-lead">{lead}</p>
          {children}
          <p className="auth-switch">{footer}</p>
        </div>
      </main>
    </div>
  );
}

function PasswordField({ label, value, onChange, autoComplete, invalid, describedBy }: { label: string; value: string; onChange: (v: string) => void; autoComplete: string; invalid?: boolean; describedBy?: string }) {
  const [show, setShow] = useState(false);
  const id = useId();
  return (
    <div>
      <label className="auth-label" htmlFor={id}>{label}</label>
      <div className="auth-field-row">
        <input id={id} className="auth-input" type={show ? "text" : "password"} value={value} onChange={(e) => onChange(e.target.value)} autoComplete={autoComplete}
          aria-invalid={invalid || undefined} aria-describedby={describedBy} />
        <button type="button" className="auth-toggle" onClick={() => setShow(!show)} aria-pressed={show} aria-label={`${show ? "Hide" : "Show"} ${label.toLowerCase()}`}>{show ? "Hide" : "Show"}</button>
      </div>
    </div>
  );
}

export function Login() {
  const { user, login, loading } = useAuth();
  const navigate = useNavigate();
  const emailId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!loading && user) return <Navigate to="/" replace />;
  async function submit(event: FormEvent) {
    event.preventDefault(); setError("");
    if (!email.trim()) { setError("Enter your email address."); return; }
    if (!password) { setError("Enter your password."); return; }
    setBusy(true);
    try { await login(email.trim(), password); navigate("/", { replace: true }); }
    catch (e) { setError(e instanceof Error ? e.message : "Unable to sign in"); }
    finally { setBusy(false); }
  }
  return (
    <AuthLayout title="Sign in" lead="Welcome back. Use the account you created for this DiskWise installation."
      footer={<>No account yet? <Link to="/register">Create one</Link></>}>
      <form onSubmit={submit} className="auth-form" noValidate>
        <div>
          <label className="auth-label" htmlFor={emailId}>Email</label>
          <input id={emailId} className="auth-input" type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="current-password" />
        {error && <ErrorNote message={error} />}
        <Button type="submit" loading={busy} className="w-full">{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </AuthLayout>
  );
}

export function Register() {
  const { user, register } = useAuth();
  const navigate = useNavigate();
  const emailId = useId();
  const rulesId = useId();
  const matchId = useId();
  const termsId = useId();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (user) return <Navigate to="/" replace />;
  const longEnough = password.length >= MIN_PASSWORD;
  const mismatch = confirm.length > 0 && confirm !== password;
  async function submit(event: FormEvent) {
    event.preventDefault(); setError("");
    if (!email.trim()) { setError("Enter your email address."); return; }
    if (!longEnough) { setError(`Choose a password of at least ${MIN_PASSWORD} characters.`); return; }
    if (password !== confirm) { setError("The two passwords do not match."); return; }
    if (!accepted) { setError("Please confirm that you will use this workspace for responsible scientific research."); return; }
    setBusy(true);
    try { await register(email.trim(), password); navigate("/", { replace: true }); }
    catch (e) { setError(e instanceof Error ? e.message : "Unable to create the account"); }
    finally { setBusy(false); }
  }
  return (
    <AuthLayout title="Create your account" lead="Accounts belong to this DiskWise installation. Your data is not shared with other accounts."
      footer={<>Already have an account? <Link to="/login">Sign in</Link></>}>
      <form onSubmit={submit} className="auth-form" noValidate>
        <div>
          <label className="auth-label" htmlFor={emailId}>Email</label>
          <input id={emailId} className="auth-input" type="email" autoComplete="username" autoFocus value={email} onChange={(e) => setEmail(e.target.value)} />
        </div>
        <div>
          <PasswordField label="Password" value={password} onChange={setPassword} autoComplete="new-password" describedBy={rulesId} />
          <ul id={rulesId} className="auth-rules" aria-label="Password requirement">
            <li data-met={longEnough || undefined}>{longEnough ? <Check aria-hidden="true" /> : <Circle aria-hidden="true" />}<span><span className="sr-only">{longEnough ? "Met: " : "Not yet: "}</span>At least {MIN_PASSWORD} characters</span></li>
          </ul>
        </div>
        <div>
          <PasswordField label="Confirm password" value={confirm} onChange={setConfirm} autoComplete="new-password" invalid={mismatch} describedBy={mismatch ? matchId : undefined} />
          {mismatch && <p id={matchId} className="auth-hint-error">The two passwords do not match.</p>}
        </div>
        <label className="auth-terms" htmlFor={termsId}>
          <input id={termsId} type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
          <span>I agree to use this workspace for responsible scientific research.</span>
        </label>
        {error && <ErrorNote message={error} />}
        <Button type="submit" loading={busy} className="w-full">{busy ? "Creating account…" : "Create account"}</Button>
      </form>
    </AuthLayout>
  );
}
