export type UserRole = "Administrador" | "Contable" | "Vendedor";

export interface AuthUser {
  id: number;
  username: string;
  full_name: string;
  document_id?: string;
  email: string;
  role: UserRole;
  recepcion_habilitada: boolean;
  is_active?: boolean;
  totp_enabled: boolean;
}

export interface LoginResponse {
  access_token: string;
  token_type: string;
  mfa_verified: boolean;
  totp_enabled: boolean;
  user: AuthUser;
}

export interface TotpSetupResponse {
  secret: string;
  otpauth_url: string;
}

export interface TotpVerifyResponse {
  access_token: string;
  token_type: string;
  mfa_verified: boolean;
  totp_enabled: boolean;
}

export interface CompanyConfig {
  id: number;
  company_name: string;
  nit: string;
  address: string;
  email: string;
  phone: string;
  uvt_value_cop: string | number;
  max_uvt_consumidor_final: string | number;
  consumidor_final_nit: string;
  iva_rate: string | number;
  siigo_username?: string;
  siigo_partner_id?: string;
}

export interface GemBox {
  id: number;
  box_code: string;
  siigo_product_id: string | null;
  initial_carats: string | number;
  initial_stones: number;
  sold_carats: string | number;
  sold_stones: number;
  stock_carats: string | number;
  stock_stones: number;
  shape: string;
  treatment: string;
  dimensions: string;
  price_per_carat_cop: string | number;
  status: "AVAILABLE" | "SOLD_OUT" | string;
  qr_payload: string;
}

export interface Customer {
  id: number;
  identification: string;
  id_type: string;
  branch_office: number;
  name: string;
  email: string;
  siigo_customer_id: string | null;
}

export interface InvoiceItem {
  id: number;
  invoice_id: number;
  box_code: string;
  sold_carats: string | number;
  sold_stones: number;
  unit_price_per_carat_cop: string | number;
  discount_cop: string | number;
  line_total_cop: string | number;
}

export interface Invoice {
  id: number;
  siigo_invoice_id: string;
  idempotency_key: string;
  customer_id: number;
  seller_id: number;
  subtotal_cop: string | number;
  discount_cop: string | number;
  iva_cop: string | number;
  total_cop: string | number;
  status: "EMITTED" | "REVERSED" | string;
  dian_cufe: string;
  created_at: string;
  items: InvoiceItem[];
}

export interface CreditNote {
  id: number;
  invoice_id: number;
  siigo_credit_note_id: string;
  idempotency_key: string;
  reason_code: string;
  total_cop: string | number;
  created_by: number;
}

export interface InventoryReceiptResponse {
  receipt: {
    id: number;
    box_code: string;
    added_carats: string | number;
    added_stones: number;
    created_by: number;
    created_at: string;
  };
  box: GemBox;
}

export interface CsvAnomaly {
  row: number;
  box_code: string;
  reason: string;
}

export interface CsvImportResponse {
  imported_count: number;
  corrected_iva_count: number;
  effective_iva_rate: string;
  anomalies: CsvAnomaly[];
  boxes: GemBox[];
}
