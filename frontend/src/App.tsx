import { useEffect, useState } from "react";
import { NavLink, Route, Routes, useLocation } from "react-router-dom";
import { AnimatePresence, motion } from "framer-motion";
import {
  Activity, Cpu, FileText, ShieldCheck, Database, Orbit, LayoutDashboard, Sparkles,
  Menu, Telescope, X, LogOut, PanelLeftClose, Settings as SettingsIcon, Sun, Moon } from "lucide-react";
import Dashboard from "./pages/Dashboard";
import Datasets from "./pages/Datasets";
import DatasetDetail from "./pages/DatasetDetail";
import ImageViewer from "./pages/ImageViewer";
import Jobs from "./pages/Jobs";
import Clusters from "./pages/Clusters";
import Profile from "./pages/Profile";
import Pipeline from "./pages/Pipeline";
import Validation from "./pages/Validation";
import Reports from "./pages/Reports";
import Inference from "./pages/Inference";
import Preprocessing from "./pages/Preprocessing";
import Settings from "./pages/Settings";
import { ForgotPassword, Login, Register } from "./pages/Auth";
import { RecoveryCodesGate } from "./components/RecoveryCodes";
import Landing from "./pages/Landing";
import ImmersiveExplorer from "./pages/ImmersiveExplorer";
import { useAuth } from "./auth/AuthContext";
import ErrorBoundary from "./components/ErrorBoundary";
import BackButton from "./components/BackButton";
import { ConfirmProvider } from "./components/confirm";
import { useTheme } from "./theme";

const nav = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard, end: true, group: "Workspace" },
  { to: "/datasets", label: "Datasets", icon: Database, end: false, group: "Pipeline", step: 1 },
  { to: "/pipeline", label: "Models & pipeline", icon: Cpu, end: false, group: "Pipeline", step: 2 },
  { to: "/clusters", label: "Cluster explorer", icon: Orbit, end: false, group: "Pipeline", step: 3 },
  { to: "/validation", label: "Validation", icon: ShieldCheck, end: false, group: "Pipeline", step: 4 },
  { to: "/inference", label: "New-data inference", icon: Sparkles, end: false, group: "Pipeline", step: 5 },
  { to: "/reports", label: "Reports", icon: FileText, end: false, group: "Records" },
  { to: "/jobs", label: "Analysis history", icon: Activity, end: false, group: "Records" },
  { to: "/immersive", label: "3D disk explorer", icon: Telescope, end: false, group: "Reference" },
  { to: "/settings", label: "Settings", icon: SettingsIcon, end: false, group: "Account" },
] as { to: string; label: string; icon: typeof Cpu; end: boolean; group: string; step?: number }[];

export default function App() {
  const { user, loading, logout, recoveryCodes, acknowledgeRecoveryCodes } = useAuth();
  const [open, setOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const { resolved: theme, setPreference } = useTheme();
  useEffect(() => {
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", closeOnEscape);
    return () => window.removeEventListener("keydown", closeOnEscape);
  }, []);
  const loc = useLocation();
  if (loading) return <div className="workspace-loading"><span className="loading-orbit" />Loading secure workspace…</div>;
  if (!user) return <Routes><Route path="/" element={<Landing />} /><Route path="/immersive" element={<ImmersiveExplorer />} /><Route path="/login" element={<Login />} /><Route path="/register" element={<Register />} /><Route path="/forgot-password" element={<ForgotPassword />} /><Route path="*" element={<Landing />} /></Routes>;
  if (recoveryCodes) return <RecoveryCodesGate codes={recoveryCodes} email={user.email} onDone={acknowledgeRecoveryCodes} />;

  const activePage = nav.find((item) => item.end ? loc.pathname === item.to : loc.pathname.startsWith(item.to));
  return (
    <div className={`workspace-shell theme-${theme} ${collapsed ? "sidebar-collapsed" : ""}`}>
      <ConfirmProvider>
      <a className="skip-to-content" href="#main-content">Skip to main content</a>
      <aside className={`workspace-sidebar ${open ? "mobile-open" : ""}`}>
        <div className="workspace-brand">
          <span className="workspace-brand-icon" aria-hidden="true"><svg viewBox="0 0 48 48" width="30" height="30" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"><ellipse cx="24" cy="24" rx="20" ry="8" transform="rotate(-28 24 24)"/><ellipse cx="24" cy="24" rx="13" ry="5" transform="rotate(-28 24 24)" opacity=".7"/><circle cx="24" cy="24" r="4.2" fill="currentColor" stroke="none"/></svg></span>
          {!collapsed && <span className="workspace-brand-copy"><strong>DiskWise</strong><small>FITS morphology workbench</small></span>}
          <button className="sidebar-collapse" aria-label="Collapse sidebar" onClick={() => setCollapsed(!collapsed)}><PanelLeftClose size={16}/></button>
        </div>
        <nav className="workspace-nav" aria-label="Main">
          {["Workspace", "Pipeline", "Records", "Reference", "Account"].map((group) => (
            <div className="nav-group" key={group}>
              {!collapsed && <div className="nav-group-label">{group}</div>}
              {nav.filter((item) => item.group === group).map(({ to, label, icon: Icon, end, step }) => (
                <NavLink key={to} to={to} end={end} onClick={() => setOpen(false)} title={collapsed ? label : undefined}
                  className={({ isActive }) => `workspace-nav-link ${isActive ? "active" : ""}`}>
                  <Icon size={18}/>{!collapsed && <span>{label}</span>}{!collapsed && step && <span className="nav-step" aria-hidden="true">{step}</span>}
                </NavLink>
              ))}
            </div>
          ))}
        </nav>
        {!collapsed && <div className="sidebar-research-note"><div><strong>Research integrity</strong><p>Structures are candidate morphological features, not planet detections.</p></div></div>}
        <div className="sidebar-account">
          <div className="account-avatar">{(user.email?.[0] ?? "R").toUpperCase()}</div>
          {!collapsed && <div className="account-details"><strong>Research account</strong><span title={user.email}>{user.email}</span></div>}
          <button className="account-logout" aria-label="Sign out" title="Sign out" onClick={() => void logout()}><LogOut size={16}/></button>
        </div>
      </aside>
      {open && <button aria-label="Close menu" className="workspace-backdrop" onClick={() => setOpen(false)} />}
      <div className="workspace-main">
        <header className="workspace-topbar">
          <div className="topbar-left">
            <button aria-label="Open navigation" className="mobile-menu-button" onClick={() => setOpen(!open)}>{open ? <X/> : <Menu/>}</button>
            <BackButton />
            <div className="breadcrumb"><span>DiskWise</span><b>/</b><strong>{activePage?.label ?? (loc.pathname.includes("/datasets/") ? "Dataset detail" : "Research workspace")}</strong></div>
          </div>
          <div className="topbar-tools">
            <button className="topbar-icon theme-toggle" aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"} title={theme === "dark" ? "Light theme" : "Dark theme"} onClick={() => setPreference(theme === "dark" ? "light" : "dark")}>{theme === "dark" ? <Sun size={17}/> : <Moon size={17}/>}</button>
            <div className="topbar-user"><span className="topbar-avatar">{(user.email?.[0] ?? "R").toUpperCase()}</span><span>{user.email?.split("@")[0]}</span></div>
          </div>
        </header>
        <main id="main-content" className="workspace-content" tabIndex={-1}>
          <AnimatePresence mode="wait">
            <motion.div className="page-content" key={loc.pathname} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.18 }}>
              <ErrorBoundary key={loc.pathname}><Routes location={loc}>
                <Route path="/" element={<Dashboard />} />
                <Route path="/datasets" element={<Datasets />} />
                <Route path="/datasets/:id" element={<DatasetDetail />} />
                <Route path="/images/:id" element={<ImageViewer />} />
                <Route path="/images/:id/profile" element={<Profile />} />
                <Route path="/images/:id/preprocessing" element={<Preprocessing />} />
                <Route path="/pipeline" element={<Pipeline />} />
                <Route path="/clusters" element={<Clusters />} />
                <Route path="/immersive" element={<ImmersiveExplorer />} />
                <Route path="/inference" element={<Inference />} />
                <Route path="/validation" element={<Validation />} />
                <Route path="/reports" element={<Reports />} />
                <Route path="/jobs" element={<Jobs />} />
                <Route path="/settings" element={<Settings />} />
                <Route path="*" element={<p className="text-mute">Page not found.</p>} />
              </Routes></ErrorBoundary>
            </motion.div>
          </AnimatePresence>
        </main>
      </div>
      </ConfirmProvider>
    </div>
  );
}
