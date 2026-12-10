import React, { useCallback, useEffect, useRef, useState } from "react";
import { BrowserMultiFormatReader, type IScannerControls } from "@zxing/browser";
import { BarcodeFormat, DecodeHintType } from "@zxing/library";
import { Camera, CameraOff, QrCode, Search } from "lucide-react";
import { apiClient } from "../api/client";
import type { GemBox } from "../types/api";
import { parseBoxCodeFromQr } from "../utils/tax";
import { BoxDetailCard } from "./BoxDetailCard";

interface QrScannerViewProps {
  token: string;
  onAddToPos: (box: GemBox) => void;
}

export const QrScannerView: React.FC<QrScannerViewProps> = ({
  token,
  onAddToPos,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const controlsRef = useRef<IScannerControls | null>(null);

  const [cameraActive, setCameraActive] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const [manualCode, setManualCode] = useState("");
  const [selectedBox, setSelectedBox] = useState<GemBox | null>(null);
  const [boxes, setBoxes] = useState<GemBox[]>([]);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);

  const stopCamera = useCallback(() => {
    if (controlsRef.current) {
      controlsRef.current.stop();
      controlsRef.current = null;
    }
    setCameraActive(false);
  }, []);

  const lookupBox = useCallback(
    async (rawCode: string) => {
      const code = parseBoxCodeFromQr(rawCode);
      if (!code) return;
      setLookupError(null);
      setLoading(true);
      try {
        const box = await apiClient.getBox(token, code);
        setSelectedBox(box);
        setManualCode(code);
      } catch (err) {
        setLookupError(
          err instanceof Error
            ? err.message
            : `No se encontró la caja '${code}'.`
        );
      } finally {
        setLoading(false);
      }
    },
    [token]
  );

  const startCamera = useCallback(async () => {
    setCameraError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setCameraError(
        "El navegador no soporta acceso a cámara (getUserMedia). Use el ingreso manual."
      );
      return;
    }

    try {
      const hints = new Map();
      hints.set(DecodeHintType.POSSIBLE_FORMATS, [BarcodeFormat.QR_CODE]);
      hints.set(DecodeHintType.TRY_HARDER, true);

      const reader = new BrowserMultiFormatReader(hints);
      setCameraActive(true);

      // Wait a tick for video element to mount
      await new Promise((r) => setTimeout(r, 50));
      if (!videoRef.current) return;

      const controls = await reader.decodeFromConstraints(
        {
          video: {
            facingMode: { ideal: "environment" },
            width: { ideal: 1280 },
            height: { ideal: 720 },
          },
        },
        videoRef.current,
        (result, _err) => {
          if (result) {
            const text = result.getText();
            if (text) {
              void lookupBox(text);
            }
          }
        }
      );
      controlsRef.current = controls;
    } catch (err) {
      setCameraActive(false);
      setCameraError(
        err instanceof Error
          ? `No se pudo iniciar la cámara: ${err.message}`
          : "Error al acceder a la cámara."
      );
    }
  }, [lookupBox]);

  useEffect(() => {
    void apiClient
      .listBoxes(token)
      .then(setBoxes)
      .catch(() => {
        // Non-blocking catalog load
      });
    return () => {
      stopCamera();
    };
  }, [token, stopCamera]);

  const handleManualSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void lookupBox(manualCode);
  };

  return (
    <div className="space-y-6">
      <div className="grid gap-6 lg:grid-cols-2">
        {/* Live Micro QR Camera Panel */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <div className="flex items-center justify-between gap-3">
            <div>
              <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
                <QrCode className="h-5 w-5 text-emerald-700" />
                Escáner Micro QR en Vivo
              </h2>
              <p className="mt-0.5 text-xs text-slate-500">
                Lectura continua de video sin captura manual de foto (RN-UX-02).
              </p>
            </div>
            {cameraActive ? (
              <button
                type="button"
                onClick={stopCamera}
                className="inline-flex items-center gap-1.5 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs font-semibold text-red-700 hover:bg-red-100"
              >
                <CameraOff className="h-4 w-4" />
                Detener Cámara
              </button>
            ) : (
              <button
                type="button"
                onClick={() => void startCamera()}
                className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
              >
                <Camera className="h-4 w-4" />
                Activar Cámara
              </button>
            )}
          </div>

          <div className="mt-4 overflow-hidden rounded-xl border border-slate-200 bg-slate-900">
            {cameraActive ? (
              <div className="relative aspect-video w-full">
                <video
                  ref={videoRef}
                  className="h-full w-full object-cover"
                  muted
                  playsInline
                />
                <div className="pointer-events-none absolute inset-0 flex items-center justify-center">
                  <div className="h-40 w-40 rounded-2xl border-2 border-emerald-400/80 shadow-[0_0_0_9999px_rgba(15,23,42,0.35)]" />
                </div>
              </div>
            ) : (
              <div className="flex aspect-video flex-col items-center justify-center p-6 text-center text-slate-400">
                <Camera className="mb-2 h-8 w-8 text-slate-500" />
                <p className="text-sm font-medium text-slate-300">
                  Cámara en espera
                </p>
                <p className="mt-1 text-xs text-slate-500">
                  Presiona &ldquo;Activar Cámara&rdquo; para enfocar la etiqueta
                  Micro QR de la caja.
                </p>
              </div>
            )}
          </div>

          {cameraError && (
            <p className="mt-3 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">
              {cameraError}
            </p>
          )}

          {/* Manual fallback */}
          <form onSubmit={handleManualSubmit} className="mt-4 flex gap-2">
            <div className="relative flex-1">
              <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
              <input
                type="text"
                value={manualCode}
                onChange={(e) => setManualCode(e.target.value)}
                placeholder="Buscar por código (ej. EMZ-001 o MZ:EMZ-001)"
                aria-label="Código de caja"
                className="w-full rounded-lg border border-slate-300 bg-slate-50 py-2 pl-9 pr-3 font-mono text-sm text-slate-900 focus:border-emerald-700 focus:bg-white focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={loading || !manualCode.trim()}
              className="rounded-lg border border-emerald-700 bg-emerald-50 px-4 py-2 text-sm font-semibold text-emerald-900 hover:bg-emerald-100 disabled:opacity-50"
            >
              {loading ? "Buscando..." : "Consultar"}
            </button>
          </form>

          {lookupError && (
            <p
              role="alert"
              className="mt-3 rounded-lg border border-red-200 bg-red-50 px-3 py-2 text-xs text-red-800"
            >
              {lookupError}
            </p>
          )}
        </section>

        {/* Quick Inventory Selector */}
        <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
          <h2 className="text-lg font-semibold text-slate-900">
            Catálogo Rápido de Cajas
          </h2>
          <p className="mt-0.5 text-xs text-slate-500">
            Selecciona una caja para inspeccionar su detalle y etiqueta QR.
          </p>
          <div className="mt-4 max-h-80 divide-y divide-slate-100 overflow-y-auto rounded-lg border border-slate-200">
            {boxes.length === 0 ? (
              <p className="p-4 text-center text-sm text-slate-500">
                No hay cajas registradas en inventario.
              </p>
            ) : (
              boxes.map((b) => (
                <button
                  key={b.box_code}
                  type="button"
                  onClick={() => setSelectedBox(b)}
                  className={`flex w-full items-center justify-between px-4 py-3 text-left text-sm transition hover:bg-emerald-50/50 ${
                    selectedBox?.box_code === b.box_code
                      ? "bg-emerald-50 font-semibold"
                      : ""
                  }`}
                >
                  <div>
                    <span className="font-mono font-bold text-slate-900">
                      {b.box_code}
                    </span>
                    <span className="ml-2 text-xs text-slate-500">
                      {b.shape} · {b.treatment}
                    </span>
                  </div>
                  <div className="text-right font-mono text-xs">
                    <span className="font-semibold text-emerald-800">
                      {b.stock_stones} pzas / {b.stock_carats} ct
                    </span>
                  </div>
                </button>
              ))
            )}
          </div>
        </section>
      </div>

      {selectedBox && (
        <BoxDetailCard box={selectedBox} onAddToPos={onAddToPos} />
      )}
    </div>
  );
};
