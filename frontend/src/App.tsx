import React, { useEffect, useState } from "react";
import {
  LogOut,
  PackagePlus,
  QrCode,
  Receipt,
  Settings,
} from "lucide-react";
import { apiClient } from "./api/client";
import { AdminPanelView } from "./components/AdminPanelView";
import { InventoryIntakeView } from "./components/InventoryIntakeView";
import { LoginAndMfaView } from "./components/LoginAndMfaView";
import { PosBillingView } from "./components/PosBillingView";
import { QrScannerView } from "./components/QrScannerView";
import { BRAND_TOKENS } from "./config/brand";
import type { AuthUser, CompanyConfig, GemBox } from "./types/api";
import { canAccessInventoryIntake } from "./utils/tax";

type TabKey = "scanner" | "pos" | "intake" | "admin";

const DEFAULT_CONFIG: CompanyConfig = {
  id: 1,
  company_name: BRAND_TOKENS.companyFullName,
  nit: "900000000-1",
  address: "Bogotá D.C.",
  email: "facturacion@mz.local",
  phone: "6010000000",
  uvt_value_cop: 49799,
  max_uvt_consumidor_final: 5,
  consumidor_final_nit: "222222222222",
  iva_rate: 0.19,
};

export interface AppProps {
  initialToken?: string | null;
  initialUser?: AuthUser | null;
  initialConfig?: CompanyConfig;
}

export const App: React.FC<AppProps> = ({
  initialToken = null,
  initialUser = null,
  initialConfig,
}) => {
  const [token, setToken] = useState<string | null>(initialToken);
  const [user, setUser] = useState<AuthUser | null>(initialUser);
  const [config, setConfig] = useState<CompanyConfig>(
    initialConfig ?? DEFAULT_CONFIG
  );
  const [activeTab, setActiveTab] = useState<TabKey>("scanner");
  const [queuedPosBox, setQueuedPosBox] = useState<GemBox | null>(null);

  useEffect(() => {
    if (!token || initialConfig) return;
    void apiClient
      .getConfig(token)
      .then(setConfig)
      .catch(() => {
        // Fallback to defaults if config fetch fails
      });
  }, [token, initialConfig]);

  if (!token || !user) {
    return (
      <LoginAndMfaView
        onAuthenticated={(newToken, authUser) => {
          setToken(newToken);
          setUser(authUser);
          setActiveTab("scanner");
        }}
      />
    );
  }

  const showIntakeTab = canAccessInventoryIntake(user);
  const showAdminTab =
    user.role === "Administrador" || user.role === "Contable";

  const handleLogout = () => {
    setToken(null);
    setUser(null);
    setQueuedPosBox(null);
  };

  return (
    <div className={`min-h-screen ${BRAND_TOKENS.palette.surfaceBg}`}>
      <header className="border-b border-emerald-950/20 bg-emerald-900 text-white shadow-sm">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-4 px-4 py-3.5 sm:px-6">
          <div className="flex items-center gap-3">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-emerald-700 font-serif text-lg font-bold tracking-wider text-white ring-1 ring-emerald-500/40">
              {BRAND_TOKENS.monogram}
            </div>
            <div>
              <h1 className="font-serif text-lg font-bold leading-tight">
                {config.company_name || BRAND_TOKENS.companyFullName}
              </h1>
              <p className="text-[11px] uppercase tracking-widest text-emerald-200">
                {BRAND_TOKENS.systemTitle} · NIT {config.nit}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-4">
            <div className="text-right text-xs">
              <p className="font-semibold text-white">{user.full_name}</p>
              <p className="text-emerald-200">
                {user.role}
                {user.role === "Vendedor" && user.recepcion_habilitada
                  ? " · Recepción"
                  : ""}
              </p>
            </div>
            <button
              type="button"
              onClick={handleLogout}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-700 bg-emerald-800/70 px-3 py-1.5 text-xs font-semibold text-emerald-50 hover:bg-emerald-800"
            >
              <LogOut className="h-3.5 w-3.5" />
              Salir
            </button>
          </div>
        </div>

        <nav
          aria-label="Navegación principal"
          className="mx-auto flex max-w-7xl gap-1 overflow-x-auto px-4 sm:px-6"
        >
          <button
            type="button"
            onClick={() => setActiveTab("scanner")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-semibold transition ${
              activeTab === "scanner"
                ? "border-emerald-300 text-white"
                : "border-transparent text-emerald-200 hover:text-white"
            }`}
          >
            <QrCode className="h-4 w-4" />
            Escáner Micro QR
          </button>

          <button
            type="button"
            onClick={() => setActiveTab("pos")}
            className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-semibold transition ${
              activeTab === "pos"
                ? "border-emerald-300 text-white"
                : "border-transparent text-emerald-200 hover:text-white"
            }`}
          >
            <Receipt className="h-4 w-4" />
            POS &amp; Facturación
          </button>

          {showIntakeTab && (
            <button
              type="button"
              onClick={() => setActiveTab("intake")}
              className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-semibold transition ${
                activeTab === "intake"
                  ? "border-emerald-300 text-white"
                  : "border-transparent text-emerald-200 hover:text-white"
              }`}
            >
              <PackagePlus className="h-4 w-4" />
              Nueva Existencia
            </button>
          )}

          {showAdminTab && (
            <button
              type="button"
              onClick={() => setActiveTab("admin")}
              className={`inline-flex items-center gap-2 border-b-2 px-4 py-2.5 text-xs font-semibold transition ${
                activeTab === "admin"
                  ? "border-emerald-300 text-white"
                  : "border-transparent text-emerald-200 hover:text-white"
              }`}
            >
              <Settings className="h-4 w-4" />
              Admin &amp; Fiscal
            </button>
          )}
        </nav>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {activeTab === "scanner" && (
          <QrScannerView
            token={token}
            onAddToPos={(box) => {
              setQueuedPosBox(box);
              setActiveTab("pos");
            }}
          />
        )}

        {activeTab === "pos" && (
          <PosBillingView
            token={token}
            user={user}
            config={config}
            initialBox={queuedPosBox}
            onConsumeInitialBox={() => setQueuedPosBox(null)}
          />
        )}

        {activeTab === "intake" && showIntakeTab && (
          <InventoryIntakeView token={token} />
        )}

        {activeTab === "admin" && showAdminTab && (
          <AdminPanelView
            token={token}
            currentUser={user}
            config={config}
            onConfigUpdated={setConfig}
          />
        )}
      </main>
    </div>
  );
};

export default App;
