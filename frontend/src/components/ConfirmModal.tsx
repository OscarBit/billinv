import React, { useEffect } from "react";
import { AlertTriangle, ShieldCheck, X } from "lucide-react";

export interface ConfirmSummaryItem {
  label: string;
  value: string;
}

interface ConfirmModalProps {
  open: boolean;
  title: string;
  description: string;
  summary?: ConfirmSummaryItem[];
  confirmLabel?: string;
  cancelLabel?: string;
  tone?: "emerald" | "amber" | "red";
  loading?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export const ConfirmModal: React.FC<ConfirmModalProps> = ({
  open,
  title,
  description,
  summary = [],
  confirmLabel = "Confirmar y Ejecutar",
  cancelLabel = "Cancelar",
  tone = "emerald",
  loading = false,
  onConfirm,
  onCancel,
}) => {
  useEffect(() => {
    if (!open) return;
    const handleKey = (e: KeyboardEvent) => {
      if (e.key === "Escape" && !loading) {
        onCancel();
      }
    };
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [open, loading, onCancel]);

  if (!open) return null;

  const confirmBtnClass =
    tone === "red"
      ? "bg-red-700 hover:bg-red-800 text-white"
      : tone === "amber"
      ? "bg-amber-700 hover:bg-amber-800 text-white"
      : "bg-emerald-900 hover:bg-emerald-800 text-white";

  const iconBgClass =
    tone === "red"
      ? "bg-red-50 text-red-700"
      : tone === "amber"
      ? "bg-amber-50 text-amber-700"
      : "bg-emerald-50 text-emerald-800";

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/60 p-4 backdrop-blur-sm"
      role="dialog"
      aria-modal="true"
      aria-labelledby="confirm-modal-title"
    >
      <div className="w-full max-w-lg rounded-xl border border-slate-200 bg-white shadow-2xl">
        <div className="flex items-start justify-between border-b border-slate-100 px-6 py-4">
          <div className="flex items-center gap-3">
            <div className={`rounded-lg p-2 ${iconBgClass}`}>
              {tone === "red" || tone === "amber" ? (
                <AlertTriangle className="h-5 w-5" />
              ) : (
                <ShieldCheck className="h-5 w-5" />
              )}
            </div>
            <h2
              id="confirm-modal-title"
              className="text-lg font-semibold text-slate-900"
            >
              {title}
            </h2>
          </div>
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            aria-label="Cerrar modal"
            className="rounded-lg p-1 text-slate-400 hover:bg-slate-100 hover:text-slate-600 disabled:opacity-50"
          >
            <X className="h-5 w-5" />
          </button>
        </div>

        <div className="space-y-4 px-6 py-4">
          <p className="text-sm text-slate-600">{description}</p>

          {summary.length > 0 && (
            <dl className="divide-y divide-slate-100 rounded-lg border border-slate-200 bg-slate-50 px-4 py-2 text-sm">
              {summary.map((item) => (
                <div
                  key={item.label}
                  className="flex items-center justify-between gap-4 py-2"
                >
                  <dt className="font-medium text-slate-600">{item.label}</dt>
                  <dd className="text-right font-mono font-semibold text-slate-900">
                    {item.value}
                  </dd>
                </div>
              ))}
            </dl>
          )}
        </div>

        <div className="flex items-center justify-end gap-3 border-t border-slate-100 bg-stone-50 px-6 py-4 rounded-b-xl">
          <button
            type="button"
            onClick={onCancel}
            disabled={loading}
            className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50 disabled:opacity-50"
          >
            {cancelLabel}
          </button>
          <button
            type="button"
            onClick={onConfirm}
            disabled={loading}
            className={`rounded-lg px-4 py-2 text-sm font-semibold shadow-sm transition disabled:opacity-50 ${confirmBtnClass}`}
          >
            {loading ? "Procesando..." : confirmLabel}
          </button>
        </div>
      </div>
    </div>
  );
};
