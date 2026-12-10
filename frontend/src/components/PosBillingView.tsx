import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  FileDown,
  FileText,
  Plus,
  Receipt,
  RotateCcw,
  Search,
  Trash2,
  UserPlus,
} from "lucide-react";
import { apiClient } from "../api/client";
import type {
  AuthUser,
  CompanyConfig,
  Customer,
  GemBox,
  Invoice,
} from "../types/api";
import {
  calculateInvoiceTotals,
  formatCop,
  generateUuidV4,
  getUvtThresholdCop,
  isConsumidorFinalBlocked,
  type PosLineInput,
  validatePosLine,
} from "../utils/tax";
import { ConfirmModal } from "./ConfirmModal";

interface PosBillingViewProps {
  token: string;
  user: AuthUser;
  config: CompanyConfig;
  initialBox?: GemBox | null;
  onConsumeInitialBox?: () => void;
}

export const PosBillingView: React.FC<PosBillingViewProps> = ({
  token,
  user,
  config,
  initialBox,
  onConsumeInitialBox,
}) => {
  const [boxes, setBoxes] = useState<GemBox[]>([]);
  const [lines, setLines] = useState<PosLineInput[]>([]);
  const [selectedBoxCode, setSelectedBoxCode] = useState("");

  // Customer state
  const cfNit = config.consumidor_final_nit || "222222222222";
  const [customerMode, setCustomerMode] = useState<"cf" | "registered">("cf");
  const [customerQuery, setCustomerQuery] = useState("");
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [selectedCustomer, setSelectedCustomer] = useState<Customer | null>(
    null
  );
  const [showNewCustomer, setShowNewCustomer] = useState(false);
  const [newCust, setNewCust] = useState({
    identification: "",
    id_type: "13",
    branch_office: 0,
    name: "",
    email: "",
  });

  const [observations, setObservations] = useState("");
  const [invoices, setInvoices] = useState<Invoice[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  // Confirmation modal state for Invoice (RN-UX-04)
  const [confirmInvoiceOpen, setConfirmInvoiceOpen] = useState(false);
  const [invoiceIdempotencyKey, setInvoiceIdempotencyKey] = useState<string>(
    () => generateUuidV4()
  );
  const [submittingInvoice, setSubmittingInvoice] = useState(false);

  // Confirmation modal state for Credit Note (RN-06, RN-UX-04)
  const [cnTargetInvoice, setCnTargetInvoice] = useState<Invoice | null>(null);
  const cnReason = "1";
  const cnObservations = "Devolución en mostrador";
  const [cnIdempotencyKey, setCnIdempotencyKey] = useState<string>(() =>
    generateUuidV4()
  );
  const [submittingCn, setSubmittingCn] = useState(false);

  const canIssueCreditNote =
    user.role === "Administrador" || user.role === "Contable";

  const addBoxToCart = useCallback((box: GemBox) => {
    setLines((prev) => {
      if (prev.some((l) => l.box.box_code === box.box_code)) {
        return prev;
      }
      return [
        ...prev,
        {
          box,
          soldStones: 1,
          soldCarats:
            Number(box.stock_stones) === 1
              ? Number(box.stock_carats)
              : Math.min(1, Number(box.stock_carats)),
          discountCop: 0,
          unitPricePerCaratCop: Number(box.price_per_carat_cop),
        },
      ];
    });
  }, []);

  const loadData = useCallback(async () => {
    try {
      const [bx, inv] = await Promise.all([
        apiClient.listBoxes(token),
        apiClient.listInvoices(token),
      ]);
      setBoxes(bx);
      setInvoices(inv);
    } catch {
      // Errors handled on action
    }
  }, [token]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  useEffect(() => {
    if (initialBox) {
      addBoxToCart(initialBox);
      onConsumeInitialBox?.();
    }
  }, [initialBox, addBoxToCart, onConsumeInitialBox]);

  const ivaRate = Number(config.iva_rate ?? 0.19);
  const totals = useMemo(
    () => calculateInvoiceTotals(lines, ivaRate),
    [lines, ivaRate]
  );

  const lineErrors = useMemo(
    () => lines.map((l) => validatePosLine(l)).filter((e): e is string => e !== null),
    [lines]
  );

  const activeCustomerIdent =
    customerMode === "cf" ? cfNit : selectedCustomer?.identification ?? "";

  const uvtBlocked =
    customerMode === "cf" &&
    isConsumidorFinalBlocked(totals.totalCop, cfNit, config);

  const uvtThreshold = getUvtThresholdCop(config);

  const handleSearchCustomers = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const res = await apiClient.listCustomers(token, customerQuery);
      setCustomers(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error buscando clientes");
    }
  };

  const handleCreateCustomer = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      const created = await apiClient.createCustomer(token, newCust);
      setSelectedCustomer(created);
      setCustomerMode("registered");
      setShowNewCustomer(false);
      setNewCust({
        identification: "",
        id_type: "13",
        branch_office: 0,
        name: "",
        email: "",
      });
      setSuccessMsg(`Cliente ${created.name} (${created.identification}) creado.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error creando cliente");
    }
  };

  const handleOpenInvoiceConfirm = () => {
    setError(null);
    setSuccessMsg(null);
    if (lines.length === 0) {
      setError("Agrega al menos una caja de esmeraldas al carrito.");
      return;
    }
    if (lineErrors.length > 0) {
      setError(lineErrors[0]);
      return;
    }
    if (customerMode === "registered" && !selectedCustomer) {
      setError("Selecciona o crea un cliente registrado.");
      return;
    }
    if (uvtBlocked) {
      setError(
        `RN-05: El total (${formatCop(totals.totalCop)}) iguala o supera el tope de ${formatCop(uvtThreshold)}. Debe identificar al comprador.`
      );
      return;
    }
    setInvoiceIdempotencyKey(generateUuidV4());
    setConfirmInvoiceOpen(true);
  };

  const handleEmitInvoice = async () => {
    setSubmittingInvoice(true);
    setError(null);
    try {
      const payload = {
        ...(customerMode === "cf"
          ? { customer_identification: cfNit }
          : { customer_id: selectedCustomer!.id }),
        items: lines.map((l) => ({
          box_code: l.box.box_code,
          sold_carats: l.soldCarats,
          sold_stones: l.soldStones,
          unit_price_per_carat_cop: l.unitPricePerCaratCop,
          discount: l.discountCop,
        })),
        observations: observations.trim() || undefined,
      };
      const created = await apiClient.createInvoice(
        token,
        payload,
        invoiceIdempotencyKey
      );
      setConfirmInvoiceOpen(false);
      setLines([]);
      setObservations("");
      setSuccessMsg(
        `Factura #${created.id} emitida ante DIAN (CUFE: ${created.dian_cufe || "timbrado"}).`
      );
      await loadData();
    } catch (err) {
      setConfirmInvoiceOpen(false);
      setError(
        err instanceof Error ? err.message : "Error al emitir factura en Siigo/DIAN"
      );
    } finally {
      setSubmittingInvoice(false);
    }
  };

  const handleDownloadPdf = async (invoiceId: number) => {
    setError(null);
    try {
      const blob = await apiClient.downloadInvoicePdf(token, invoiceId);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `factura-mz-${invoiceId}.pdf`;
      a.click();
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(err instanceof Error ? err.message : "No se pudo descargar PDF");
    }
  };

  const handleEmitCreditNote = async () => {
    if (!cnTargetInvoice) return;
    setSubmittingCn(true);
    setError(null);
    try {
      const cn = await apiClient.createCreditNote(
        token,
        {
          invoice_id: cnTargetInvoice.id,
          reason_code: cnReason,
          observations: cnObservations.trim() || undefined,
        },
        cnIdempotencyKey
      );
      setCnTargetInvoice(null);
      setSuccessMsg(
        `Nota Crédito #${cn.id} emitida (Siigo ID: ${cn.siigo_credit_note_id}). Stock reingresado.`
      );
      await loadData();
    } catch (err) {
      setCnTargetInvoice(null);
      setError(
        err instanceof Error ? err.message : "Error al emitir Nota Crédito"
      );
    } finally {
      setSubmittingCn(false);
    }
  };

  const availableBoxes = boxes.filter(
    (b) => b.status === "AVAILABLE" && Number(b.stock_stones) > 0
  );

  return (
    <div className="space-y-6">
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm font-medium text-red-800"
        >
          {error}
        </div>
      )}
      {successMsg && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm font-medium text-emerald-900"
        >
          {successMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Left 2 cols: Cart & Customer */}
        <div className="space-y-6 lg:col-span-2">
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
                <Receipt className="h-5 w-5 text-emerald-700" />
                Mostrador POS · Líneas de Venta
              </h2>
              <div className="flex gap-2">
                <select
                  aria-label="Seleccionar caja disponible"
                  value={selectedBoxCode}
                  onChange={(e) => setSelectedBoxCode(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-sm text-slate-900 focus:border-emerald-700 focus:outline-none"
                >
                  <option value="">Seleccionar caja...</option>
                  {availableBoxes.map((b) => (
                    <option key={b.box_code} value={b.box_code}>
                      {b.box_code} ({b.stock_stones} pzas / {b.stock_carats} ct)
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={!selectedBoxCode}
                  onClick={() => {
                    const found = availableBoxes.find(
                      (b) => b.box_code === selectedBoxCode
                    );
                    if (found) {
                      addBoxToCart(found);
                      setSelectedBoxCode("");
                    }
                  }}
                  className="inline-flex items-center gap-1 rounded-lg bg-emerald-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-emerald-800 disabled:opacity-40"
                >
                  <Plus className="h-4 w-4" />
                  Agregar
                </button>
              </div>
            </div>

            {lines.length === 0 ? (
              <p className="mt-6 rounded-lg border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-sm text-slate-500">
                No hay cajas en la factura. Selecciona una caja arriba o
                escanéala en el Escáner Micro QR.
              </p>
            ) : (
              <div className="mt-4 space-y-4">
                {lines.map((line, idx) => {
                  const err = validatePosLine(line);
                  const lineGross =
                    line.soldCarats * line.unitPricePerCaratCop;
                  return (
                    <div
                      key={line.box.box_code}
                      className="rounded-xl border border-slate-200 bg-stone-50/70 p-4"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <div>
                          <span className="font-mono text-sm font-bold text-slate-900">
                            {line.box.box_code}
                          </span>
                          <span className="ml-2 text-xs text-slate-500">
                            {line.box.shape} · Stock: {line.box.stock_stones}{" "}
                            pzas / {line.box.stock_carats} ct
                          </span>
                        </div>
                        <button
                          type="button"
                          onClick={() =>
                            setLines((prev) => prev.filter((_, i) => i !== idx))
                          }
                          aria-label={`Quitar ${line.box.box_code}`}
                          className="rounded p-1 text-slate-400 hover:bg-red-50 hover:text-red-600"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </div>

                      <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-4">
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600">
                            Piedras
                          </label>
                          <input
                            type="number"
                            min={1}
                            max={Number(line.box.stock_stones)}
                            value={line.soldStones}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setLines((prev) =>
                                prev.map((item, i) =>
                                  i === idx ? { ...item, soldStones: val } : item
                                )
                              );
                            }}
                            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-sm"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600">
                            Quilates (ct)
                          </label>
                          <input
                            type="number"
                            step="0.01"
                            min="0.01"
                            max={Number(line.box.stock_carats)}
                            value={line.soldCarats}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setLines((prev) =>
                                prev.map((item, i) =>
                                  i === idx ? { ...item, soldCarats: val } : item
                                )
                              );
                            }}
                            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-sm"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600">
                            Precio / ct (COP)
                          </label>
                          <input
                            type="number"
                            min={0}
                            value={line.unitPricePerCaratCop}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setLines((prev) =>
                                prev.map((item, i) =>
                                  i === idx
                                    ? { ...item, unitPricePerCaratCop: val }
                                    : item
                                )
                              );
                            }}
                            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-sm"
                          />
                        </div>
                        <div>
                          <label className="block text-[11px] font-semibold text-slate-600">
                            Descuento (COP)
                          </label>
                          <input
                            type="number"
                            min={0}
                            value={line.discountCop}
                            onChange={(e) => {
                              const val = Number(e.target.value);
                              setLines((prev) =>
                                prev.map((item, i) =>
                                  i === idx
                                    ? { ...item, discountCop: val }
                                    : item
                                )
                              );
                            }}
                            className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-mono text-sm"
                          />
                        </div>
                      </div>

                      <div className="mt-2 flex items-center justify-between text-xs">
                        <span className="text-slate-500">
                          Bruto línea: {formatCop(lineGross)}
                        </span>
                        {err && (
                          <span className="font-semibold text-red-700">
                            {err}
                          </span>
                        )}
                      </div>
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Customer Selection */}
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h2 className="text-lg font-semibold text-slate-900">
                Comprador DIAN
              </h2>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => setCustomerMode("cf")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    customerMode === "cf"
                      ? "bg-emerald-900 text-white"
                      : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  Consumidor Final ({cfNit})
                </button>
                <button
                  type="button"
                  onClick={() => setCustomerMode("registered")}
                  className={`rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                    customerMode === "registered"
                      ? "bg-emerald-900 text-white"
                      : "border border-slate-300 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  Cliente Identificado
                </button>
              </div>
            </div>

            {customerMode === "cf" ? (
              <div className="mt-4 rounded-lg border border-slate-200 bg-slate-50 p-4 text-sm">
                <p className="font-semibold text-slate-800">
                  Consumidor Final · NIT/CC {cfNit}
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Tope legal vigente: {config.max_uvt_consumidor_final} UVT (
                  {formatCop(uvtThreshold)}).
                </p>
                {uvtBlocked && (
                  <p
                    role="alert"
                    className="mt-2 rounded border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-800"
                  >
                    RN-05: El total supera o iguala {formatCop(uvtThreshold)}.
                    Cambia a &ldquo;Cliente Identificado&rdquo; para emitir esta
                    factura.
                  </p>
                )}
              </div>
            ) : (
              <div className="mt-4 space-y-4">
                <form onSubmit={handleSearchCustomers} className="flex gap-2">
                  <div className="relative flex-1">
                    <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
                    <input
                      type="text"
                      value={customerQuery}
                      onChange={(e) => setCustomerQuery(e.target.value)}
                      placeholder="Buscar por NIT, CC o nombre..."
                      className="w-full rounded-lg border border-slate-300 bg-slate-50 py-2 pl-9 pr-3 text-sm"
                    />
                  </div>
                  <button
                    type="submit"
                    className="rounded-lg border border-emerald-700 bg-emerald-50 px-3.5 py-2 text-xs font-semibold text-emerald-900 hover:bg-emerald-100"
                  >
                    Buscar
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowNewCustomer((v) => !v)}
                    className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50"
                  >
                    <UserPlus className="h-4 w-4" />
                    Nuevo
                  </button>
                </form>

                {selectedCustomer && (
                  <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 px-4 py-2.5 text-sm text-emerald-950">
                    Seleccionado:{" "}
                    <strong>
                      {selectedCustomer.name} ({selectedCustomer.identification})
                    </strong>{" "}
                    · {selectedCustomer.email}
                  </div>
                )}

                {customers.length > 0 && (
                  <div className="max-h-40 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
                    {customers.map((c) => (
                      <button
                        key={c.id}
                        type="button"
                        onClick={() => setSelectedCustomer(c)}
                        className="flex w-full items-center justify-between px-3 py-2 text-left text-xs hover:bg-emerald-50"
                      >
                        <span className="font-semibold text-slate-800">
                          {c.name}
                        </span>
                        <span className="font-mono text-slate-500">
                          {c.identification}
                        </span>
                      </button>
                    ))}
                  </div>
                )}

                {showNewCustomer && (
                  <form
                    onSubmit={handleCreateCustomer}
                    className="grid gap-3 rounded-xl border border-slate-200 bg-stone-50 p-4 sm:grid-cols-2"
                  >
                    <input
                      required
                      placeholder="NIT / Cédula"
                      value={newCust.identification}
                      onChange={(e) =>
                        setNewCust({ ...newCust, identification: e.target.value })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <select
                      value={newCust.id_type}
                      onChange={(e) =>
                        setNewCust({ ...newCust, id_type: e.target.value })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    >
                      <option value="13">13 - Cédula de Ciudadanía</option>
                      <option value="31">31 - NIT</option>
                      <option value="22">22 - Cédula Extranjería</option>
                      <option value="41">41 - Pasaporte</option>
                    </select>
                    <input
                      required
                      placeholder="Nombre o Razón Social"
                      value={newCust.name}
                      onChange={(e) =>
                        setNewCust({ ...newCust, name: e.target.value })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <input
                      required
                      type="email"
                      placeholder="Correo electrónico DIAN"
                      value={newCust.email}
                      onChange={(e) =>
                        setNewCust({ ...newCust, email: e.target.value })
                      }
                      className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                    />
                    <button
                      type="submit"
                      className="sm:col-span-2 rounded-lg bg-emerald-900 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
                    >
                      Guardar Cliente en DIAN / Siigo
                    </button>
                  </form>
                )}
              </div>
            )}
          </section>
        </div>

        {/* Right col: Live Totals & Emit */}
        <aside className="space-y-6">
          <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-slate-900">
              Resumen Fiscal DIAN
            </h2>
            <dl className="mt-4 space-y-2.5 text-sm">
              <div className="flex justify-between">
                <dt className="text-slate-600">Subtotal Bruto</dt>
                <dd className="font-mono font-semibold text-slate-900">
                  {formatCop(totals.subtotalCop)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-600">Descuento</dt>
                <dd className="font-mono text-slate-700">
                  -{formatCop(totals.discountCop)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-600">Base Gravable</dt>
                <dd className="font-mono text-slate-900">
                  {formatCop(totals.netBaseCop)}
                </dd>
              </div>
              <div className="flex justify-between">
                <dt className="text-slate-600">
                  IVA ({Math.round(ivaRate * 100)}%)
                </dt>
                <dd
                  data-testid="pos-iva-amount"
                  className="font-mono font-semibold text-emerald-800"
                >
                  {formatCop(totals.ivaCop)}
                </dd>
              </div>
              <div className="flex justify-between border-t border-slate-200 pt-3 text-base">
                <dt className="font-bold text-slate-900">Total a Pagar</dt>
                <dd
                  data-testid="pos-total-amount"
                  className="font-mono font-bold text-emerald-900"
                >
                  {formatCop(totals.totalCop)}
                </dd>
              </div>
            </dl>

            <div className="mt-4">
              <label className="block text-xs font-semibold text-slate-600">
                Observaciones (Opcional)
              </label>
              <textarea
                rows={2}
                value={observations}
                onChange={(e) => setObservations(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-xs"
                placeholder="Notas de entrega o certificación..."
              />
            </div>

            <button
              type="button"
              onClick={handleOpenInvoiceConfirm}
              disabled={lines.length === 0 || lineErrors.length > 0 || uvtBlocked}
              className="mt-5 w-full rounded-xl bg-emerald-900 px-4 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:cursor-not-allowed disabled:opacity-40"
            >
              Emitir Factura Electrónica DIAN
            </button>
          </section>
        </aside>
      </div>

      {/* Invoice History */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
          <FileText className="h-5 w-5 text-emerald-700" />
          Facturas Emitidas
        </h2>
        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">ID</th>
                <th className="px-4 py-3">Siigo ID / CUFE</th>
                <th className="px-4 py-3">Total (COP)</th>
                <th className="px-4 py-3">Estado</th>
                <th className="px-4 py-3 text-right">Acciones</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {invoices.length === 0 ? (
                <tr>
                  <td
                    colSpan={5}
                    className="px-4 py-6 text-center text-slate-500"
                  >
                    No hay facturas emitidas todavía.
                  </td>
                </tr>
              ) : (
                invoices.map((inv) => (
                  <tr key={inv.id} className="hover:bg-slate-50/70">
                    <td className="px-4 py-3 font-mono font-semibold">
                      #{inv.id}
                    </td>
                    <td className="px-4 py-3 font-mono text-xs text-slate-600">
                      <div>{inv.siigo_invoice_id}</div>
                      <div className="truncate max-w-xs text-slate-400">
                        {inv.dian_cufe}
                      </div>
                    </td>
                    <td className="px-4 py-3 font-mono font-semibold text-slate-900">
                      {formatCop(inv.total_cop)}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${
                          inv.status === "EMITTED"
                            ? "bg-emerald-50 text-emerald-800"
                            : "bg-amber-50 text-amber-800"
                        }`}
                      >
                        {inv.status}
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right">
                      <div className="inline-flex gap-2">
                        <button
                          type="button"
                          onClick={() => void handleDownloadPdf(inv.id)}
                          className="inline-flex items-center gap-1 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
                        >
                          <FileDown className="h-3.5 w-3.5" />
                          PDF
                        </button>
                        {canIssueCreditNote && inv.status === "EMITTED" && (
                          <button
                            type="button"
                            onClick={() => {
                              setCnIdempotencyKey(generateUuidV4());
                              setCnTargetInvoice(inv);
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-2.5 py-1.5 text-xs font-semibold text-red-700 hover:bg-red-100"
                          >
                            <RotateCcw className="h-3.5 w-3.5" />
                            Nota Crédito
                          </button>
                        )}
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* RN-UX-04 Invoice Confirmation Modal */}
      <ConfirmModal
        open={confirmInvoiceOpen}
        title="Confirmar Emisión de Factura Electrónica"
        description="Esta acción timbrará la factura ante DIAN/Siigo y descontará el inventario de forma atómica."
        summary={[
          {
            label: "Cliente",
            value:
              customerMode === "cf"
                ? `Consumidor Final (${cfNit})`
                : `${selectedCustomer?.name ?? ""} (${activeCustomerIdent})`,
          },
          { label: "Líneas / Cajas", value: `${lines.length}` },
          { label: "Subtotal Neto", value: formatCop(totals.netBaseCop) },
          {
            label: `IVA (${Math.round(ivaRate * 100)}%)`,
            value: formatCop(totals.ivaCop),
          },
          { label: "Total Factura", value: formatCop(totals.totalCop) },
        ]}
        confirmLabel="Confirmar y Timbrar DIAN"
        loading={submittingInvoice}
        onConfirm={() => void handleEmitInvoice()}
        onCancel={() => setConfirmInvoiceOpen(false)}
      />

      {/* RN-UX-04 Credit Note Confirmation Modal */}
      <ConfirmModal
        open={cnTargetInvoice !== null}
        title={`Confirmar Nota Crédito — Factura #${cnTargetInvoice?.id ?? ""}`}
        description="Se emitirá una Nota Crédito en Siigo/DIAN para anular la factura y reingresar las piedras y quilates al inventario."
        summary={
          cnTargetInvoice
            ? [
                { label: "Factura ID", value: `#${cnTargetInvoice.id}` },
                {
                  label: "Siigo ID",
                  value: cnTargetInvoice.siigo_invoice_id,
                },
                {
                  label: "Total a Revertir",
                  value: formatCop(cnTargetInvoice.total_cop),
                },
                { label: "Motivo DIAN", value: cnReason },
              ]
            : []
        }
        tone="red"
        confirmLabel="Emitir Nota Crédito"
        loading={submittingCn}
        onConfirm={() => void handleEmitCreditNote()}
        onCancel={() => setCnTargetInvoice(null)}
      />
    </div>
  );
};
