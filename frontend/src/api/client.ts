import type {
  AuthUser,
  CompanyConfig,
  CreditNote,
  CsvImportResponse,
  Customer,
  GemBox,
  InventoryReceiptResponse,
  Invoice,
  LoginResponse,
  TotpSetupResponse,
  TotpVerifyResponse,
  UserRole,
} from "../types/api";

const API_BASE_URL = (import.meta.env.VITE_API_BASE_URL as string | undefined) || "/api";

export class ApiError extends Error {
  status: number;
  detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.status = status;
    this.detail = detail;
  }
}

async function request<T>(
  path: string,
  options: {
    method?: string;
    token?: string | null;
    body?: unknown;
    formData?: FormData;
    headers?: Record<string, string>;
    timeoutMs?: number;
  } = {}
): Promise<T> {
  const {
    method = "GET",
    token,
    body,
    formData,
    headers = {},
    timeoutMs = 30_000,
  } = options;

  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const reqHeaders: Record<string, string> = { ...headers };
  if (token) {
    reqHeaders["Authorization"] = `Bearer ${token}`;
  }
  if (body !== undefined && !formData) {
    reqHeaders["Content-Type"] = "application/json";
  }

  try {
    const res = await fetch(`${API_BASE_URL}${path}`, {
      method,
      headers: reqHeaders,
      body: formData ?? (body !== undefined ? JSON.stringify(body) : undefined),
      signal: controller.signal,
    });

    if (!res.ok) {
      let detail = `Error HTTP ${res.status}`;
      try {
        const errJson = (await res.json()) as { detail?: unknown };
        if (typeof errJson.detail === "string") {
          detail = errJson.detail;
        } else if (Array.isArray(errJson.detail)) {
          detail = errJson.detail
            .map((e: { msg?: string }) => e.msg ?? JSON.stringify(e))
            .join("; ");
        }
      } catch {
        // Fallback to HTTP status message
      }
      throw new ApiError(res.status, detail);
    }

    if (res.status === 204) {
      return undefined as T;
    }
    return (await res.json()) as T;
  } catch (err) {
    if (err instanceof ApiError) throw err;
    if (err instanceof DOMException && err.name === "AbortError") {
      throw new ApiError(504, "Tiempo de espera agotado al comunicar con el servidor / DIAN.");
    }
    throw new ApiError(0, err instanceof Error ? err.message : "Error de red inesperado");
  } finally {
    clearTimeout(timer);
  }
}

export const apiClient = {
  login(username: string, password: string, totpCode?: string): Promise<LoginResponse> {
    return request<LoginResponse>("/auth/login", {
      method: "POST",
      body: {
        username,
        password,
        totp_code: totpCode && totpCode.trim() ? totpCode.trim() : null,
      },
    });
  },

  setup2fa(mfaPendingToken: string): Promise<TotpSetupResponse> {
    return request<TotpSetupResponse>("/auth/2fa/setup", {
      method: "POST",
      token: mfaPendingToken,
    });
  },

  verify2fa(mfaPendingToken: string, totpCode: string): Promise<TotpVerifyResponse> {
    return request<TotpVerifyResponse>("/auth/2fa/verify", {
      method: "POST",
      token: mfaPendingToken,
      body: { totp_code: totpCode.trim() },
    });
  },

  getMe(token: string): Promise<AuthUser> {
    return request<AuthUser>("/auth/me", { token });
  },

  listBoxes(token: string, boxCode?: string): Promise<GemBox[]> {
    const q = boxCode ? `?box_code=${encodeURIComponent(boxCode)}` : "";
    return request<GemBox[]>(`/inventory/boxes${q}`, { token });
  },

  getBox(token: string, boxCode: string): Promise<GemBox> {
    return request<GemBox>(`/inventory/boxes/${encodeURIComponent(boxCode)}`, { token });
  },

  updateBox(
    token: string,
    boxCode: string,
    payload: {
      price_per_carat_cop?: number;
      shape?: string;
      treatment?: string;
      dimensions?: string;
    }
  ): Promise<GemBox> {
    return request<GemBox>(`/inventory/boxes/${encodeURIComponent(boxCode)}`, {
      method: "PATCH",
      token,
      body: payload,
    });
  },

  createReceipt(
    token: string,
    payload: {
      box_code: string;
      added_carats: number;
      added_stones: number;
      price_per_carat_cop: number;
      shape: string;
      treatment: string;
      dimensions: string;
    }
  ): Promise<InventoryReceiptResponse> {
    return request<InventoryReceiptResponse>("/inventory/receipts", {
      method: "POST",
      token,
      body: payload,
    });
  },

  importCsv(token: string, file: File): Promise<CsvImportResponse> {
    const formData = new FormData();
    formData.append("file", file);
    return request<CsvImportResponse>("/inventory/import-csv", {
      method: "POST",
      token,
      formData,
      timeoutMs: 120_000,
    });
  },

  listCustomers(token: string, query?: string): Promise<Customer[]> {
    const q = query && query.trim() ? `?q=${encodeURIComponent(query.trim())}` : "";
    return request<Customer[]>(`/customers${q}`, { token });
  },

  createCustomer(
    token: string,
    payload: {
      identification: string;
      id_type: string;
      branch_office: number;
      name: string;
      email: string;
    }
  ): Promise<Customer> {
    return request<Customer>("/customers", {
      method: "POST",
      token,
      body: payload,
    });
  },

  listInvoices(token: string): Promise<Invoice[]> {
    return request<Invoice[]>("/invoices", { token });
  },

  createInvoice(
    token: string,
    payload: {
      customer_id?: number;
      customer_identification?: string;
      items: Array<{
        box_code: string;
        sold_carats: number;
        sold_stones: number;
        unit_price_per_carat_cop?: number;
        discount: number;
      }>;
      observations?: string;
    },
    idempotencyKey: string
  ): Promise<Invoice> {
    return request<Invoice>("/invoices", {
      method: "POST",
      token,
      body: payload,
      headers: { "Idempotency-Key": idempotencyKey },
      timeoutMs: 135_000,
    });
  },

  async downloadInvoicePdf(token: string, invoiceId: number): Promise<Blob> {
    const res = await fetch(`${API_BASE_URL}/invoices/${invoiceId}/pdf`, {
      headers: { Authorization: `Bearer ${token}` },
    });
    if (!res.ok) {
      throw new ApiError(res.status, `No se pudo descargar el PDF (HTTP ${res.status})`);
    }
    return res.blob();
  },

  createCreditNote(
    token: string,
    payload: {
      invoice_id: number;
      reason_code: string;
      observations?: string;
    },
    idempotencyKey: string
  ): Promise<CreditNote> {
    return request<CreditNote>("/credit-notes", {
      method: "POST",
      token,
      body: payload,
      headers: { "Idempotency-Key": idempotencyKey },
      timeoutMs: 135_000,
    });
  },

  listUsers(token: string): Promise<AuthUser[]> {
    return request<AuthUser[]>("/admin/users", { token });
  },

  createUser(
    token: string,
    payload: {
      username: string;
      full_name: string;
      document_id: string;
      email: string;
      password: string;
      role: UserRole;
      recepcion_habilitada: boolean;
      is_active: boolean;
    }
  ): Promise<AuthUser> {
    return request<AuthUser>("/admin/users", {
      method: "POST",
      token,
      body: payload,
    });
  },

  updateUser(
    token: string,
    userId: number,
    payload: {
      full_name?: string;
      document_id?: string;
      email?: string;
      role?: UserRole;
      recepcion_habilitada?: boolean;
      is_active?: boolean;
    }
  ): Promise<AuthUser> {
    return request<AuthUser>(`/admin/users/${userId}`, {
      method: "PATCH",
      token,
      body: payload,
    });
  },

  getConfig(token: string): Promise<CompanyConfig> {
    return request<CompanyConfig>("/admin/config", { token });
  },

  updateConfig(
    token: string,
    payload: Partial<
      Omit<CompanyConfig, "id"> & {
        siigo_access_key?: string;
      }
    >
  ): Promise<CompanyConfig> {
    return request<CompanyConfig>("/admin/config", {
      method: "PATCH",
      token,
      body: payload,
    });
  },
};
