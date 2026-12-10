import React, { useState } from "react";
import { AlertCircle, FileSpreadsheet, PackagePlus } from "lucide-react";
import { apiClient } from "../api/client";
import type { CsvImportResponse } from "../types/api";
import { formatCop } from "../utils/tax";
import { ConfirmModal } from "./ConfirmModal";

interface InventoryIntakeViewProps {
  token: string;
}

export const InventoryIntakeView: React.FC<InventoryIntakeViewProps> = ({
  token,
}) => {
  const [boxCode, setBoxCode] = useState("");
  const [addedCarats, setAddedCarats] = useState("1.00");
  const [addedStones, setAddedStones] = useState("1");
  const [pricePerCarat, setPricePerCarat] = useState("0");
  const [shape, setShape] = useState("Esmeralda");
  const [treatment, setTreatment] = useState("Natural");
  const [dimensions, setDimensions] = useState("");

  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvResult, setCsvResult] = useState<CsvImportResponse | null>(null);

  const [confirmReceiptOpen, setConfirmReceiptOpen] = useState(false);
  const [confirmCsvOpen, setConfirmCsvOpen] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const handleReceiptSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setSuccessMsg(null);
    setConfirmReceiptOpen(true);
  };

  const executeReceipt = async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.createReceipt(token, {
        box_code: boxCode.trim(),
        added_carats: Number(addedCarats),
        added_stones: Number(addedStones),
        price_per_carat_cop: Number(pricePerCarat),
        shape: shape.trim() || "Esmeralda",
        treatment: treatment.trim() || "Natural",
        dimensions: dimensions.trim(),
      });
      setConfirmReceiptOpen(false);
      setSuccessMsg(
        `Ingreso registrado en ${res.box.box_code}: stock actual ${res.box.stock_stones} pzas / ${res.box.stock_carats} ct.`
      );
      setBoxCode("");
      setDimensions("");
    } catch (err) {
      setConfirmReceiptOpen(false);
      setError(err instanceof Error ? err.message : "Error registrando ingreso");
    } finally {
      setLoading(false);
    }
  };

  const handleCsvSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!csvFile) return;
    setError(null);
    setSuccessMsg(null);
    setConfirmCsvOpen(true);
  };

  const executeCsvImport = async () => {
    if (!csvFile) return;
    setLoading(true);
    setError(null);
    try {
      const res = await apiClient.importCsv(token, csvFile);
      setCsvResult(res);
      setConfirmCsvOpen(false);
      setSuccessMsg(
        `Importación completada: ${res.imported_count} cajas cargadas, ${res.corrected_iva_count} factores IVA 1.2 corregidos a 19%.`
      );
    } catch (err) {
      setConfirmCsvOpen(false);
      setError(err instanceof Error ? err.message : "Error importando CSV");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="space-y-6">
      {error && (
        <div
          role="alert"
          className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
        >
          {error}
        </div>
      )}
      {successMsg && (
        <div
          role="status"
          className="rounded-xl border border-emerald-200 bg-emerald-50 px-4 py-3 text-sm text-emerald-900"
        >
          {successMsg}
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        {/* Manual Receipt (RN-08) */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <PackagePlus className="h-5 w-5 text-emerald-700" />
            Registrar Nueva Existencia (RN-08)
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Crea o incrementa una caja de esmeraldas y sincroniza el SKU con
            Siigo.
          </p>

          <form onSubmit={handleReceiptSubmit} className="mt-4 space-y-4">
            <div className="grid gap-3 sm:grid-cols-2">
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Código de Caja
                </label>
                <input
                  required
                  value={boxCode}
                  onChange={(e) => setBoxCode(e.target.value)}
                  placeholder="EMZ-101"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Precio / Quilate (COP)
                </label>
                <input
                  type="number"
                  min={0}
                  required
                  value={pricePerCarat}
                  onChange={(e) => setPricePerCarat(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Quilates Ingresados (ct)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min="0.01"
                  required
                  value={addedCarats}
                  onChange={(e) => setAddedCarats(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Piedras Ingresadas
                </label>
                <input
                  type="number"
                  min={1}
                  required
                  value={addedStones}
                  onChange={(e) => setAddedStones(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Forma / Talla
                </label>
                <input
                  value={shape}
                  onChange={(e) => setShape(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Tratamiento
                </label>
                <input
                  value={treatment}
                  onChange={(e) => setTreatment(e.target.value)}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
            </div>

            <div>
              <label className="block text-xs font-semibold text-slate-600">
                Dimensiones
              </label>
              <input
                value={dimensions}
                onChange={(e) => setDimensions(e.target.value)}
                placeholder="ej. 6.2 x 5.1 x 3.8 mm"
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
              />
            </div>

            <button
              type="submit"
              className="w-full rounded-lg bg-emerald-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Registrar Ingreso de Existencia
            </button>
          </form>
        </section>

        {/* CSV Importer */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
            <FileSpreadsheet className="h-5 w-5 text-emerald-700" />
            Importación Masiva CSV (224_data)
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Normaliza automáticamente factores heredados IVA 1.2 a 19% (RN-CO-02)
            y reporta anomalías de stock.
          </p>

          <form onSubmit={handleCsvSubmit} className="mt-4 space-y-4">
            <div className="rounded-xl border border-dashed border-slate-300 bg-stone-50 p-6 text-center">
              <input
                type="file"
                accept=".csv,text/csv"
                aria-label="Archivo CSV de inventario"
                onChange={(e) => setCsvFile(e.target.files?.[0] ?? null)}
                className="mx-auto block text-sm text-slate-600 file:mr-4 file:rounded-lg file:border-0 file:bg-emerald-900 file:px-4 file:py-2 file:text-xs file:font-semibold file:text-white hover:file:bg-emerald-800"
              />
              {csvFile && (
                <p className="mt-2 font-mono text-xs text-emerald-800">
                  Archivo seleccionado: {csvFile.name}
                </p>
              )}
            </div>

            <button
              type="submit"
              disabled={!csvFile}
              className="w-full rounded-lg border border-emerald-800 bg-emerald-50 px-4 py-2.5 text-sm font-semibold text-emerald-900 hover:bg-emerald-100 disabled:opacity-40"
            >
              Importar CSV a Inventario
            </button>
          </form>

          {csvResult && (
            <div className="mt-6 space-y-3">
              <div className="grid grid-cols-3 gap-2 rounded-lg bg-slate-50 p-3 text-center text-xs">
                <div>
                  <span className="block text-slate-500">Importadas</span>
                  <strong className="font-mono text-base text-emerald-800">
                    {csvResult.imported_count}
                  </strong>
                </div>
                <div>
                  <span className="block text-slate-500">IVA 1.2 → 19%</span>
                  <strong className="font-mono text-base text-slate-900">
                    {csvResult.corrected_iva_count}
                  </strong>
                </div>
                <div>
                  <span className="block text-slate-500">Anomalías</span>
                  <strong className="font-mono text-base text-amber-700">
                    {csvResult.anomalies.length}
                  </strong>
                </div>
              </div>

              {csvResult.anomalies.length > 0 && (
                <div className="max-h-56 overflow-y-auto rounded-lg border border-amber-200">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-amber-50 text-amber-900">
                      <tr>
                        <th className="px-3 py-2">Fila</th>
                        <th className="px-3 py-2">Caja</th>
                        <th className="px-3 py-2">Motivo</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-amber-100">
                      {csvResult.anomalies.map((a, i) => (
                        <tr key={`${a.row}-${i}`}>
                          <td className="px-3 py-2 font-mono">{a.row}</td>
                          <td className="px-3 py-2 font-mono">
                            {a.box_code || "—"}
                          </td>
                          <td className="px-3 py-2 flex items-center gap-1 text-amber-900">
                            <AlertCircle className="h-3.5 w-3.5 shrink-0" />
                            {a.reason}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </section>
      </div>

      {/* RN-UX-04 Confirmation Modals */}
      <ConfirmModal
        open={confirmReceiptOpen}
        title="Confirmar Ingreso de Nueva Existencia"
        description="Se registrará el ingreso de inventario y se creará/actualizará el producto en Siigo."
        summary={[
          { label: "Código Caja", value: boxCode },
          { label: "Quilates", value: `${addedCarats} ct` },
          { label: "Piedras", value: addedStones },
          { label: "Precio / ct", value: formatCop(pricePerCarat) },
        ]}
        confirmLabel="Confirmar Ingreso"
        loading={loading}
        onConfirm={() => void executeReceipt()}
        onCancel={() => setConfirmReceiptOpen(false)}
      />

      <ConfirmModal
        open={confirmCsvOpen}
        title="Confirmar Importación Masiva CSV"
        description="Se procesará el archivo CSV, corrigiendo factores IVA 1.2 a 19% y registrando las cajas válidas."
        summary={[
          { label: "Archivo", value: csvFile?.name ?? "" },
          {
            label: "Tamaño",
            value: csvFile ? `${Math.ceil(csvFile.size / 1024)} KB` : "0 KB",
          },
        ]}
        confirmLabel="Procesar CSV"
        loading={loading}
        onConfirm={() => void executeCsvImport()}
        onCancel={() => setConfirmCsvOpen(false)}
      />
    </div>
  );
};
