import React, { useCallback, useEffect, useState } from "react";
import { Building2, Settings2, UserPlus, Users } from "lucide-react";
import { apiClient } from "../api/client";
import type { AuthUser, CompanyConfig, UserRole } from "../types/api";
import { formatCop, getUvtThresholdCop } from "../utils/tax";
import { ConfirmModal, type ConfirmSummaryItem } from "./ConfirmModal";

interface AdminPanelViewProps {
  token: string;
  currentUser: AuthUser;
  config: CompanyConfig;
  onConfigUpdated: (updated: CompanyConfig) => void;
}

interface PendingConfirm {
  title: string;
  description: string;
  summary: ConfirmSummaryItem[];
  tone?: "emerald" | "amber" | "red";
  action: () => Promise<void>;
}

export const AdminPanelView: React.FC<AdminPanelViewProps> = ({
  token,
  currentUser,
  config,
  onConfigUpdated,
}) => {
  const isAdmin = currentUser.role === "Administrador";

  const [users, setUsers] = useState<AuthUser[]>([]);
  const [showCreateUser, setShowCreateUser] = useState(false);
  const [newUser, setNewUser] = useState({
    username: "",
    full_name: "",
    document_id: "",
    email: "",
    password: "",
    role: "Vendedor" as UserRole,
    recepcion_habilitada: false,
    is_active: true,
  });

  const [cfgForm, setCfgForm] = useState({
    company_name: config.company_name,
    nit: config.nit,
    address: config.address,
    email: config.email,
    phone: config.phone,
    uvt_value_cop: String(config.uvt_value_cop),
    max_uvt_consumidor_final: String(config.max_uvt_consumidor_final),
    consumidor_final_nit: config.consumidor_final_nit,
    iva_rate: String(config.iva_rate),
    siigo_username: config.siigo_username ?? "",
    siigo_partner_id: config.siigo_partner_id ?? "",
    siigo_access_key: "",
  });

  const [pendingConfirm, setPendingConfirm] = useState<PendingConfirm | null>(
    null
  );
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);

  const loadUsers = useCallback(async () => {
    try {
      const list = await apiClient.listUsers(token);
      setUsers(list);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Error cargando usuarios");
    }
  }, [token]);

  useEffect(() => {
    void loadUsers();
  }, [loadUsers]);

  const handleConfirmExecute = async () => {
    if (!pendingConfirm) return;
    setLoading(true);
    setError(null);
    setSuccessMsg(null);
    try {
      await pendingConfirm.action();
      setPendingConfirm(null);
    } catch (err) {
      setPendingConfirm(null);
      setError(err instanceof Error ? err.message : "Error ejecutando acción");
    } finally {
      setLoading(false);
    }
  };

  const requestCreateUser = (e: React.FormEvent) => {
    e.preventDefault();
    setPendingConfirm({
      title: "Confirmar Creación de Usuario",
      description:
        "Se creará un nuevo usuario interno de MZ. En su primer ingreso deberá configurar 2FA Google Authenticator.",
      summary: [
        { label: "Usuario", value: newUser.username },
        { label: "Nombre", value: newUser.full_name },
        { label: "Rol", value: newUser.role },
        {
          label: "Recepción Inventario",
          value: newUser.recepcion_habilitada ? "Habilitada" : "No",
        },
      ],
      action: async () => {
        const created = await apiClient.createUser(token, newUser);
        setShowCreateUser(false);
        setNewUser({
          username: "",
          full_name: "",
          document_id: "",
          email: "",
          password: "",
          role: "Vendedor",
          recepcion_habilitada: false,
          is_active: true,
        });
        setSuccessMsg(`Usuario '${created.username}' creado.`);
        await loadUsers();
      },
    });
  };

  const requestToggleRecepcion = (target: AuthUser) => {
    const nextVal = !target.recepcion_habilitada;
    setPendingConfirm({
      title: "Confirmar Cambio de Permiso RN-08",
      description: `Se ${nextVal ? "habilitará" : "deshabilitará"} el acceso a Nueva Existencia para ${target.username}.`,
      summary: [
        { label: "Usuario", value: target.username },
        { label: "Rol", value: target.role },
        {
          label: "recepcion_habilitada",
          value: nextVal ? "true (Habilitada)" : "false (Bloqueada)",
        },
      ],
      tone: "amber",
      action: async () => {
        await apiClient.updateUser(token, target.id, {
          recepcion_habilitada: nextVal,
        });
        setSuccessMsg(
          `Permiso recepcion_habilitada actualizado para ${target.username}.`
        );
        await loadUsers();
      },
    });
  };

  const requestToggleActive = (target: AuthUser) => {
    const nextVal = !(target.is_active ?? true);
    setPendingConfirm({
      title: nextVal ? "Reactivar Usuario" : "Desactivar Usuario",
      description: `Se cambiará el estado de acceso del usuario ${target.username}.`,
      summary: [
        { label: "Usuario", value: target.username },
        { label: "Nuevo Estado", value: nextVal ? "Activo" : "Inactivo" },
      ],
      tone: nextVal ? "emerald" : "red",
      action: async () => {
        await apiClient.updateUser(token, target.id, { is_active: nextVal });
        setSuccessMsg(`Estado actualizado para ${target.username}.`);
        await loadUsers();
      },
    });
  };

  const requestRoleChange = (target: AuthUser, nextRole: UserRole) => {
    if (nextRole === target.role) return;
    setPendingConfirm({
      title: "Confirmar Cambio de Rol",
      description: `Se modificará el rol RBAC de ${target.username}.`,
      summary: [
        { label: "Usuario", value: target.username },
        { label: "Rol Anterior", value: target.role },
        { label: "Nuevo Rol", value: nextRole },
      ],
      tone: "amber",
      action: async () => {
        await apiClient.updateUser(token, target.id, { role: nextRole });
        setSuccessMsg(`Rol de ${target.username} cambiado a ${nextRole}.`);
        await loadUsers();
      },
    });
  };

  const requestConfigSave = (e: React.FormEvent) => {
    e.preventDefault();
    const uvtNum = Number(cfgForm.uvt_value_cop);
    const maxUvtNum = Number(cfgForm.max_uvt_consumidor_final);

    // RBAC partial payload: Contable may ONLY send uvt_value_cop & max_uvt_consumidor_final
    const payload = isAdmin
      ? {
          company_name: cfgForm.company_name,
          nit: cfgForm.nit,
          address: cfgForm.address,
          email: cfgForm.email,
          phone: cfgForm.phone,
          uvt_value_cop: uvtNum,
          max_uvt_consumidor_final: maxUvtNum,
          consumidor_final_nit: cfgForm.consumidor_final_nit,
          iva_rate: Number(cfgForm.iva_rate),
          ...(cfgForm.siigo_username
            ? { siigo_username: cfgForm.siigo_username }
            : {}),
          ...(cfgForm.siigo_partner_id
            ? { siigo_partner_id: cfgForm.siigo_partner_id }
            : {}),
          ...(cfgForm.siigo_access_key.trim()
            ? { siigo_access_key: cfgForm.siigo_access_key.trim() }
            : {}),
        }
      : {
          uvt_value_cop: uvtNum,
          max_uvt_consumidor_final: maxUvtNum,
        };

    const newThreshold = getUvtThresholdCop({
      uvt_value_cop: uvtNum,
      max_uvt_consumidor_final: maxUvtNum,
    });

    setPendingConfirm({
      title: "Confirmar Actualización de Configuración Fiscal",
      description:
        "Los cambios aplican inmediatamente a la validación de topes UVT y facturación DIAN.",
      summary: [
        { label: "Valor UVT (COP)", value: formatCop(uvtNum) },
        { label: "Tope UVT Consumidor Final", value: `${maxUvtNum} UVT` },
        { label: "Tope Equivalente (COP)", value: formatCop(newThreshold) },
        ...(isAdmin
          ? [
              {
                label: "Tasa IVA",
                value: `${Math.round(Number(cfgForm.iva_rate) * 100)}%`,
              },
            ]
          : []),
      ],
      tone: "amber",
      action: async () => {
        const updated = await apiClient.updateConfig(token, payload);
        onConfigUpdated(updated);
        setCfgForm((prev) => ({ ...prev, siigo_access_key: "" }));
        setSuccessMsg("Configuración fiscal y de empresa actualizada.");
      },
    });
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

      {/* Users Management */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900">
              <Users className="h-5 w-5 text-emerald-700" />
              Gestión de Usuarios y Permisos
            </h2>
            <p className="mt-0.5 text-xs text-slate-500">
              {isAdmin
                ? "Control de roles RBAC, estado activo y habilitación de recepción (RN-08)."
                : "Vista de solo lectura para rol Contable."}
            </p>
          </div>
          {isAdmin && (
            <button
              type="button"
              onClick={() => setShowCreateUser((v) => !v)}
              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-900 px-3.5 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              <UserPlus className="h-4 w-4" />
              Nuevo Usuario
            </button>
          )}
        </div>

        {isAdmin && showCreateUser && (
          <form
            onSubmit={requestCreateUser}
            className="mt-4 grid gap-3 rounded-xl border border-slate-200 bg-stone-50 p-4 sm:grid-cols-3"
          >
            <input
              required
              placeholder="Usuario (username)"
              value={newUser.username}
              onChange={(e) =>
                setNewUser({ ...newUser, username: e.target.value })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Nombre completo"
              value={newUser.full_name}
              onChange={(e) =>
                setNewUser({ ...newUser, full_name: e.target.value })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              placeholder="Documento ID"
              value={newUser.document_id}
              onChange={(e) =>
                setNewUser({ ...newUser, document_id: e.target.value })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="email"
              placeholder="Correo electrónico"
              value={newUser.email}
              onChange={(e) =>
                setNewUser({ ...newUser, email: e.target.value })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <input
              required
              type="password"
              minLength={8}
              placeholder="Contraseña (mín. 8)"
              value={newUser.password}
              onChange={(e) =>
                setNewUser({ ...newUser, password: e.target.value })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            />
            <select
              value={newUser.role}
              onChange={(e) =>
                setNewUser({ ...newUser, role: e.target.value as UserRole })
              }
              className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
            >
              <option value="Vendedor">Vendedor</option>
              <option value="Contable">Contable</option>
              <option value="Administrador">Administrador</option>
            </select>
            <label className="flex items-center gap-2 text-xs font-medium text-slate-700 sm:col-span-2">
              <input
                type="checkbox"
                checked={newUser.recepcion_habilitada}
                onChange={(e) =>
                  setNewUser({
                    ...newUser,
                    recepcion_habilitada: e.target.checked,
                  })
                }
                className="h-4 w-4 rounded border-slate-300 text-emerald-700"
              />
              Habilitar Nueva Existencia (recepcion_habilitada)
            </label>
            <button
              type="submit"
              className="rounded-lg bg-emerald-900 px-4 py-2 text-xs font-semibold text-white hover:bg-emerald-800"
            >
              Crear Usuario
            </button>
          </form>
        )}

        <div className="mt-4 overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="border-b border-slate-200 bg-slate-50 text-xs uppercase text-slate-500">
              <tr>
                <th className="px-4 py-3">Usuario</th>
                <th className="px-4 py-3">Nombre</th>
                <th className="px-4 py-3">Rol</th>
                <th className="px-4 py-3">Recepción (RN-08)</th>
                <th className="px-4 py-3">2FA</th>
                <th className="px-4 py-3">Estado</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {users.map((u) => (
                <tr key={u.id} className="hover:bg-slate-50/70">
                  <td className="px-4 py-3 font-mono font-semibold text-slate-900">
                    {u.username}
                  </td>
                  <td className="px-4 py-3 text-slate-700">
                    <div>{u.full_name}</div>
                    <div className="text-xs text-slate-400">{u.email}</div>
                  </td>
                  <td className="px-4 py-3">
                    {isAdmin ? (
                      <select
                        aria-label={`Rol de ${u.username}`}
                        value={u.role}
                        onChange={(e) =>
                          requestRoleChange(u, e.target.value as UserRole)
                        }
                        className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium"
                      >
                        <option value="Administrador">Administrador</option>
                        <option value="Contable">Contable</option>
                        <option value="Vendedor">Vendedor</option>
                      </select>
                    ) : (
                      <span className="font-medium text-slate-800">{u.role}</span>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    {isAdmin ? (
                      <button
                        type="button"
                        onClick={() => requestToggleRecepcion(u)}
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                          u.recepcion_habilitada
                            ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                            : "bg-stone-100 text-stone-600 border border-stone-200"
                        }`}
                      >
                        {u.recepcion_habilitada ? "Habilitada" : "Deshabilitada"}
                      </button>
                    ) : (
                      <span>{u.recepcion_habilitada ? "Sí" : "No"}</span>
                    )}
                  </td>
                  <td className="px-4 py-3 text-xs">
                    {u.totp_enabled ? "Activo" : "Pendiente"}
                  </td>
                  <td className="px-4 py-3">
                    {isAdmin ? (
                      <button
                        type="button"
                        onClick={() => requestToggleActive(u)}
                        className={`rounded-full px-2.5 py-1 text-xs font-semibold ${
                          u.is_active !== false
                            ? "bg-emerald-50 text-emerald-800"
                            : "bg-red-50 text-red-700"
                        }`}
                      >
                        {u.is_active !== false ? "Activo" : "Inactivo"}
                      </button>
                    ) : (
                      <span>{u.is_active !== false ? "Activo" : "Inactivo"}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* CompanyConfig & Fiscal UVT */}
      <section className="rounded-xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-2">
          {isAdmin ? (
            <Building2 className="h-5 w-5 text-emerald-700" />
          ) : (
            <Settings2 className="h-5 w-5 text-emerald-700" />
          )}
          <div>
            <h2 className="text-lg font-semibold text-slate-900">
              Configuración Fiscal &amp; Empresa MZ
            </h2>
            <p className="text-xs text-slate-500">
              {isAdmin
                ? "Parámetros tributarios DIAN/UVT, datos de empresa y credenciales Siigo."
                : "Como Contable puedes actualizar el valor UVT y el tope de Consumidor Final."}
            </p>
          </div>
        </div>

        <form onSubmit={requestConfigSave} className="grid gap-4 sm:grid-cols-3">
          <div>
            <label className="block text-xs font-semibold text-slate-600">
              Valor UVT (COP)
            </label>
            <input
              type="number"
              min={1}
              required
              value={cfgForm.uvt_value_cop}
              onChange={(e) =>
                setCfgForm({ ...cfgForm, uvt_value_cop: e.target.value })
              }
              className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600">
              Máx. UVT Consumidor Final
            </label>
            <input
              type="number"
              min={0}
              step="0.01"
              required
              value={cfgForm.max_uvt_consumidor_final}
              onChange={(e) =>
                setCfgForm({
                  ...cfgForm,
                  max_uvt_consumidor_final: e.target.value,
                })
              }
              className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
            />
          </div>
          <div>
            <label className="block text-xs font-semibold text-slate-600">
              Tope Calculado (COP)
            </label>
            <div className="mt-1 rounded-lg border border-slate-200 bg-stone-50 px-3 py-2 font-mono text-sm font-bold text-emerald-900">
              {formatCop(
                Number(cfgForm.uvt_value_cop) *
                  Number(cfgForm.max_uvt_consumidor_final)
              )}
            </div>
          </div>

          {isAdmin && (
            <>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Razón Social
                </label>
                <input
                  required
                  value={cfgForm.company_name}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, company_name: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  NIT Empresa
                </label>
                <input
                  required
                  value={cfgForm.nit}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, nit: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Tasa IVA (ej. 0.19)
                </label>
                <input
                  type="number"
                  step="0.01"
                  min={0}
                  max={1}
                  required
                  value={cfgForm.iva_rate}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, iva_rate: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Dirección
                </label>
                <input
                  required
                  value={cfgForm.address}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, address: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Email Corporativo
                </label>
                <input
                  type="email"
                  required
                  value={cfgForm.email}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, email: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Teléfono
                </label>
                <input
                  required
                  value={cfgForm.phone}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, phone: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Usuario Siigo
                </label>
                <input
                  value={cfgForm.siigo_username}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, siigo_username: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Partner ID Siigo
                </label>
                <input
                  value={cfgForm.siigo_partner_id}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, siigo_partner_id: e.target.value })
                  }
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 font-mono text-sm"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-600">
                  Nueva Access Key Siigo (opcional)
                </label>
                <input
                  type="password"
                  value={cfgForm.siigo_access_key}
                  onChange={(e) =>
                    setCfgForm({ ...cfgForm, siigo_access_key: e.target.value })
                  }
                  placeholder="Solo si deseas rotarla"
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm"
                />
              </div>
            </>
          )}

          <div className="sm:col-span-3 flex justify-end pt-2">
            <button
              type="submit"
              className="rounded-lg bg-emerald-900 px-5 py-2.5 text-sm font-semibold text-white hover:bg-emerald-800"
            >
              Guardar Configuración Fiscal
            </button>
          </div>
        </form>
      </section>

      <ConfirmModal
        open={pendingConfirm !== null}
        title={pendingConfirm?.title ?? ""}
        description={pendingConfirm?.description ?? ""}
        summary={pendingConfirm?.summary ?? []}
        tone={pendingConfirm?.tone ?? "emerald"}
        loading={loading}
        onConfirm={() => void handleConfirmExecute()}
        onCancel={() => setPendingConfirm(null)}
      />
    </div>
  );
};
