import { createContext, type ReactNode, useCallback, useContext, useEffect, useId, useRef, useState } from "react";
import { Button } from "./ui";

export type ConfirmOptions = { title: string; message: ReactNode; confirmLabel: string; tone?: "danger" | "primary" };
type ConfirmFn = (options: ConfirmOptions) => Promise<boolean>;

const Ctx = createContext<ConfirmFn | null>(null);

/** Ask before a destructive or costly action. Resolves true only when the user confirms.
 *  Falls back to window.confirm when rendered outside <ConfirmProvider> (for example in isolated tests). */
export const useConfirm = (): ConfirmFn =>
  useContext(Ctx) ?? ((o) => Promise.resolve(window.confirm(typeof o.message === "string" ? o.message : o.title)));

/** Place inside the themed shell element so the dialog inherits the colour tokens. */
export function ConfirmProvider({ children }: { children: ReactNode }) {
  const [req, setReq] = useState<{ options: ConfirmOptions; resolve: (ok: boolean) => void } | null>(null);
  const ref = useRef<HTMLDialogElement>(null);
  const id = useId();
  const confirm = useCallback<ConfirmFn>((options) => new Promise<boolean>((resolve) => setReq({ options, resolve })), []);
  const close = (ok: boolean) => { req?.resolve(ok); setReq(null); };

  useEffect(() => {
    const dialog = ref.current;
    if (!dialog || !req) return;
    if (typeof dialog.showModal === "function") { if (!dialog.open) dialog.showModal(); } else dialog.setAttribute("open", "");
  }, [req]);

  return (
    <Ctx.Provider value={confirm}>
      {children}
      {req && (
        <dialog ref={ref} className="dw-dialog" aria-labelledby={`${id}-t`} aria-describedby={`${id}-d`}
          onCancel={(e) => { e.preventDefault(); close(false); }}
          onClick={(e) => { if (e.target === e.currentTarget) close(false); }}>
          <div className="dw-dialog-body">
            <h2 id={`${id}-t`}>{req.options.title}</h2>
            <p id={`${id}-d`}>{req.options.message}</p>
            <div className="dw-dialog-actions">
              <Button variant="secondary" onClick={() => close(false)}>Cancel</Button>
              <Button variant={req.options.tone === "danger" ? "danger" : "primary"} onClick={() => close(true)}>{req.options.confirmLabel}</Button>
            </div>
          </div>
        </dialog>
      )}
    </Ctx.Provider>
  );
}
