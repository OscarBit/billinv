import React, { useState } from "react";
import { QRCodeSVG } from "qrcode.react";
import { KeyRound, Lock, ShieldCheck, Smartphone } from "lucide-react";
import { apiClient, ApiError } from "../api/client";
import { BRAND_TOKENS } from "../config/brand";
import type { AuthUser, TotpSetupResponse } from "../types/api";

interface LoginAndMfaViewProps {
  onAuthenticated: (token: string, user: AuthUser) => void;
}

export const LoginAndMfaView: React.FC<LoginAndMfaViewProps> = ({
  onAuthenticated,
}) => {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [totpCode, setTotpCode] = useState("");
  const [needsTotpInput, setNeedsTotpInput] = useState(false);

  const [mfaPendingToken, setMfaPendingToken] = useState<string | null>(null);
  const [pendingUser, setPendingUser] = useState<AuthUser | null>(null);
  const [setupData, setSetupData] = useState<TotpSetupResponse | null>(null);
  const [verifyCode, setVerifyCode] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleLoginSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.login(username, password, totpCode);
      if (res.mfa_verified) {
        onAuthenticated(res.access_token, res.user);
        return;
      }

      // mfa_pending: user has not enabled TOTP yet -> trigger /auth/2fa/setup
      setMfaPendingToken(res.access_token);
      setPendingUser(res.user);
      const setup = await apiClient.setup2fa(res.access_token);
      setSetupData(setup);
    } catch (err) {
      if (err instanceof ApiError && err.status === 401 && err.detail.toLowerCase().includes("totp")) {
        setNeedsTotpInput(true);
        setError("Ingrese el código de 6 dígitos de Google Authenticator.");
      } else {
        setError(err instanceof Error ? err.message : "Error al iniciar sesión");
      }
    } finally {
      setLoading(false);
    }
  };

  const handleVerifySetup = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!mfaPendingToken || !pendingUser) return;
    setError(null);
    setLoading(true);
    try {
      const res = await apiClient.verify2fa(mfaPendingToken, verifyCode);
      const me = await apiClient.getMe(res.access_token);
      onAuthenticated(res.access_token, me);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Código TOTP inválido");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 px-4 py-12">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-8 shadow-xl">
        <div className="mb-6 text-center">
          <div className="mx-auto mb-3 flex h-14 w-14 items-center justify-center rounded-xl bg-emerald-900 font-serif text-2xl font-bold tracking-wider text-emerald-50 shadow-md">
            {BRAND_TOKENS.monogram}
          </div>
          <h1 className="font-serif text-2xl font-bold text-slate-900">
            {BRAND_TOKENS.companyFullName}
          </h1>
          <p className="mt-1 text-xs font-medium uppercase tracking-widest text-emerald-700">
            {BRAND_TOKENS.systemTitle}
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mb-4 rounded-lg border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-800"
          >
            {error}
          </div>
        )}

        {!mfaPendingToken ? (
          <form onSubmit={handleLoginSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="login-username"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                Usuario
              </label>
              <div className="relative mt-1">
                <input
                  id="login-username"
                  type="text"
                  required
                  autoComplete="username"
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3.5 py-2.5 text-sm text-slate-900 focus:border-emerald-700 focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-700/20"
                  placeholder="ej. admin_mz"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="login-password"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                Contraseña
              </label>
              <div className="relative mt-1">
                <Lock className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                <input
                  id="login-password"
                  type="password"
                  required
                  autoComplete="current-password"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 py-2.5 pl-10 pr-3.5 text-sm text-slate-900 focus:border-emerald-700 focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-700/20"
                  placeholder="••••••••••••"
                />
              </div>
            </div>

            <div>
              <label
                htmlFor="login-totp"
                className="flex items-center justify-between text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                <span>Código Google Authenticator (2FA)</span>
                {!needsTotpInput && (
                  <span className="font-normal normal-case text-slate-400">
                    Si ya está activo
                  </span>
                )}
              </label>
              <div className="relative mt-1">
                <KeyRound className="pointer-events-none absolute left-3 top-3 h-4 w-4 text-slate-400" />
                <input
                  id="login-totp"
                  type="text"
                  inputMode="numeric"
                  maxLength={12}
                  value={totpCode}
                  onChange={(e) => setTotpCode(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 py-2.5 pl-10 pr-3.5 font-mono text-sm tracking-widest text-slate-900 focus:border-emerald-700 focus:bg-white focus:outline-none focus:ring-2 focus:ring-emerald-700/20"
                  placeholder="000000"
                />
              </div>
            </div>

            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-lg bg-emerald-900 px-4 py-2.5 text-sm font-semibold text-white shadow-sm transition hover:bg-emerald-800 disabled:opacity-50"
            >
              {loading ? "Verificando..." : "Ingresar al Sistema"}
            </button>
          </form>
        ) : (
          <form onSubmit={handleVerifySetup} className="space-y-5">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50/70 p-4 text-sm text-emerald-950">
              <div className="flex items-center gap-2 font-semibold">
                <Smartphone className="h-4 w-4 text-emerald-700" />
                <span>Configuración obligatoria 2FA (Google Authenticator)</span>
              </div>
              <p className="mt-1 text-xs text-emerald-800">
                Escanea este código QR con Google Authenticator e ingresa el
                código de 6 dígitos para activar tu sesión segura.
              </p>
            </div>

            {setupData && (
              <div className="flex flex-col items-center space-y-3 rounded-xl border border-slate-200 bg-stone-50 p-4">
                <div className="rounded-lg bg-white p-3 shadow-sm">
                  <QRCodeSVG value={setupData.otpauth_url} size={176} />
                </div>
                <div className="text-center">
                  <p className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                    Clave manual TOTP
                  </p>
                  <code className="mt-1 block rounded bg-white px-2.5 py-1 font-mono text-xs font-semibold text-slate-800 border border-slate-200">
                    {setupData.secret}
                  </code>
                </div>
              </div>
            )}

            <div>
              <label
                htmlFor="setup-totp-code"
                className="block text-xs font-semibold uppercase tracking-wider text-slate-600"
              >
                Código de Verificación (6 dígitos)
              </label>
              <input
                id="setup-totp-code"
                type="text"
                inputMode="numeric"
                required
                minLength={6}
                maxLength={12}
                value={verifyCode}
                onChange={(e) => setVerifyCode(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-4 py-2.5 text-center font-mono text-lg tracking-[0.35em] text-slate-900 focus:border-emerald-700 focus:bg-white focus:outline-none"
                placeholder="123456"
              />
            </div>

            <div className="flex gap-3">
              <button
                type="button"
                onClick={() => {
                  setMfaPendingToken(null);
                  setSetupData(null);
                  setVerifyCode("");
                  setError(null);
                }}
                className="w-1/3 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm font-medium text-slate-700 hover:bg-slate-50"
              >
                Volver
              </button>
              <button
                type="submit"
                disabled={loading}
                className="flex w-2/3 items-center justify-center gap-2 rounded-lg bg-emerald-900 px-4 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800 disabled:opacity-50"
              >
                <ShieldCheck className="h-4 w-4" />
                {loading ? "Activando..." : "Activar 2FA y Entrar"}
              </button>
            </div>
          </form>
        )}
      </div>
    </div>
  );
};
