import React from "react";
import { QRCodeSVG } from "qrcode.react";
import { Gem, PlusCircle } from "lucide-react";
import type { GemBox } from "../types/api";
import { formatCop } from "../utils/tax";

interface BoxDetailCardProps {
  box: GemBox;
  onAddToPos?: (box: GemBox) => void;
}

/**
 * RN-UX-03: Immediate scan-to-detail output:
 * 1) Box/label code & status at top
 * 2) Complete gemstone details below
 * 3) Reproducible QR at the bottom of the card
 */
export const BoxDetailCard: React.FC<BoxDetailCardProps> = ({
  box,
  onAddToPos,
}) => {
  const isAvailable = box.status === "AVAILABLE" && Number(box.stock_stones) > 0;

  return (
    <article
      data-testid="box-detail-card"
      className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm"
    >
      {/* 1. Code / Label Header */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-900 text-emerald-50">
            <Gem className="h-5 w-5" />
          </div>
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-widest text-slate-500">
              Código / Etiqueta de Caja
            </p>
            <h3 className="font-mono text-xl font-bold text-slate-900">
              {box.box_code}
            </h3>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <span
            className={`rounded-full px-3 py-1 text-xs font-semibold ${
              isAvailable
                ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                : "bg-stone-100 text-stone-600 border border-stone-200"
            }`}
          >
            {box.status === "AVAILABLE" ? "DISPONIBLE" : box.status}
          </span>
          {onAddToPos && isAvailable && (
            <button
              type="button"
              onClick={() => onAddToPos(box)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-900 px-3.5 py-2 text-xs font-semibold text-white shadow-sm hover:bg-emerald-800"
            >
              <PlusCircle className="h-4 w-4" />
              Agregar a POS
            </button>
          )}
        </div>
      </div>

      {/* 2. Gemstone Details */}
      <dl className="mt-4 grid grid-cols-2 gap-x-6 gap-y-3 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-xs font-medium text-slate-500">Forma / Talla</dt>
          <dd className="font-semibold text-slate-900">{box.shape}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">Tratamiento</dt>
          <dd className="font-semibold text-slate-900">{box.treatment}</dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">Dimensiones</dt>
          <dd className="font-semibold text-slate-900">
            {box.dimensions || "No especificadas"}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">
            Quilates Disponibles
          </dt>
          <dd className="font-mono font-bold text-emerald-800">
            {box.stock_carats} ct{" "}
            <span className="text-xs font-normal text-slate-400">
              / {box.initial_carats} ct
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">
            Piedras Disponibles
          </dt>
          <dd className="font-mono font-bold text-emerald-800">
            {box.stock_stones}{" "}
            <span className="text-xs font-normal text-slate-400">
              / {box.initial_stones}
            </span>
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">
            Precio / Quilate (COP)
          </dt>
          <dd className="font-mono font-bold text-slate-900">
            {formatCop(box.price_per_carat_cop)}
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">
            Vendido Acumulado
          </dt>
          <dd className="font-mono text-slate-700">
            {box.sold_stones} pzas · {box.sold_carats} ct
          </dd>
        </div>
        <div>
          <dt className="text-xs font-medium text-slate-500">SKU Siigo</dt>
          <dd className="font-mono text-slate-700">
            {box.siigo_product_id ?? "Pendiente sync"}
          </dd>
        </div>
      </dl>

      {/* 3. Reproducible QR at bottom of text */}
      <div
        data-testid="reproducible-qr-section"
        className="mt-6 flex flex-col items-center justify-between gap-4 rounded-xl border border-slate-200 bg-stone-50 p-4 sm:flex-row"
      >
        <div>
          <p className="text-xs font-semibold uppercase tracking-wider text-slate-600">
            Etiqueta QR Reproducible
          </p>
          <p className="mt-0.5 font-mono text-sm font-medium text-slate-800">
            {box.qr_payload || `MZ:${box.box_code}`}
          </p>
          <p className="mt-1 text-xs text-slate-500">
            Listo para reimpresión o verificación en mostrador.
          </p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white p-2.5 shadow-sm">
          <QRCodeSVG
            value={box.qr_payload || `MZ:${box.box_code}`}
            size={112}
            level="M"
          />
        </div>
      </div>
    </article>
  );
};
