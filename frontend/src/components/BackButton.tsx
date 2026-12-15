import { ArrowLeft } from "lucide-react";
import { useLocation, useNavigate } from "react-router-dom";

/** Where "Back" goes when the app has no earlier page to return to (opened from a bookmark, a new tab or after a reload). */
export function parentOf(pathname: string): { to: string; label: string } | null {
  const p = pathname.replace(/\/+$/, "") || "/";
  if (p === "/") return null;                                                     // the dashboard is the top of the app
  if (/^\/images\/[^/]+\/(profile|preprocessing)$/.test(p)) return { to: p.replace(/\/[^/]+$/, ""), label: "Image" };
  if (/^\/images\/[^/]+$/.test(p)) return { to: "/datasets", label: "Datasets" };
  if (/^\/datasets\/[^/]+$/.test(p)) return { to: "/datasets", label: "Datasets" };
  return { to: "/", label: "Dashboard" };
}

/** React Router numbers the pages it has pushed in this tab (history.state.idx); above 0 there is an earlier page inside the app. */
export const hasEarlierAppPage = () => typeof window !== "undefined" && typeof window.history.state?.idx === "number" && window.history.state.idx > 0;

/** One Back control for every page: returns to the previous page when the app has one, otherwise goes to the parent page. */
export default function BackButton() {
  const { pathname } = useLocation();
  const navigate = useNavigate();
  const parent = parentOf(pathname);
  if (!parent) return null;
  const earlier = hasEarlierAppPage();
  const label = earlier ? "Go back to the previous page" : `Back to ${parent.label}`;
  return (
    <button type="button" className="topbar-back" aria-label={label} title={label} onClick={() => (earlier ? navigate(-1) : navigate(parent.to))}>
      <ArrowLeft size={16} aria-hidden="true" /><span>Back</span>
    </button>
  );
}
