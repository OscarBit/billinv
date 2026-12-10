import type { AuthUser, CompanyConfig, GemBox } from "../types/api";

export function roundMoney(value: number): number {
  return Math.round((value + Number.EPSILON) * 100) / 100;
}

export function formatCop(value: number | string): string {
  const num = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(num)) return "$0";
  return new Intl.NumberFormat("es-CO", {
    style: "currency",
    currency: "COP",
    minimumFractionDigits: 0,
    maximumFractionDigits: 2,
  }).format(num);
}

export interface PosLineInput {
  box: GemBox;
  soldStones: number;
  soldCarats: number;
  discountCop: number;
  unitPricePerCaratCop: number;
}

export interface InvoiceTotals {
  subtotalCop: number;
  discountCop: number;
  netBaseCop: number;
  ivaCop: number;
  totalCop: number;
  ivaRate: number;
}

/**
 * Computes exact Colombian IVA 19% (or configured iva_rate) and net totals (RN-CO-02, RN-CO-04).
 */
export function calculateInvoiceTotals(
  lines: PosLineInput[],
  ivaRate = 0.19
): InvoiceTotals {
  let subtotal = 0;
  let discount = 0;

  for (const line of lines) {
    const lineGross = roundMoney(line.soldCarats * line.unitPricePerCaratCop);
    subtotal = roundMoney(subtotal + lineGross);
    discount = roundMoney(discount + line.discountCop);
  }

  const netBase = roundMoney(Math.max(0, subtotal - discount));
  const iva = roundMoney(netBase * ivaRate);
  const total = roundMoney(netBase + iva);

  return {
    subtotalCop: subtotal,
    discountCop: discount,
    netBaseCop: netBase,
    ivaCop: iva,
    totalCop: total,
    ivaRate,
  };
}

/**
 * Validates RN-02 (stock limits) and RN-03 (final stone must consume 100% of remaining carats).
 */
export function validatePosLine(line: PosLineInput): string | null {
  const availStones = Number(line.box.stock_stones);
  const availCarats = Number(line.box.stock_carats);

  if (!Number.isInteger(line.soldStones) || line.soldStones < 1) {
    return `RN-02: Debe vender al menos 1 piedra en ${line.box.box_code}.`;
  }
  if (line.soldStones > availStones) {
    return `RN-02: Piedras solicitadas (${line.soldStones}) superan el stock disponible (${availStones}) en ${line.box.box_code}.`;
  }
  if (!Number.isFinite(line.soldCarats) || line.soldCarats <= 0) {
    return `RN-02: Los quilates vendidos deben ser mayores a 0 en ${line.box.box_code}.`;
  }
  if (line.soldCarats > availCarats) {
    return `RN-02: Quilates solicitados (${line.soldCarats} ct) superan el stock disponible (${availCarats} ct) en ${line.box.box_code}.`;
  }

  const remStones = availStones - line.soldStones;
  const remCarats = roundMoney(availCarats - line.soldCarats);

  if (remStones === 0 && Math.abs(remCarats) > 0.0001) {
    return `RN-03: Al vender la última piedra de ${line.box.box_code}, debe consumir el 100% de los quilates restantes (${availCarats} ct).`;
  }
  if (remStones > 0 && remCarats <= 0) {
    return `RN-03: Si quedan ${remStones} piedras en ${line.box.box_code}, deben quedar quilates positivos en la caja.`;
  }

  const lineGross = roundMoney(line.soldCarats * line.unitPricePerCaratCop);
  if (line.discountCop < 0 || line.discountCop > lineGross) {
    return `El descuento no puede ser negativo ni superar el bruto de la línea (${formatCop(lineGross)}) en ${line.box.box_code}.`;
  }

  return null;
}

/**
 * Validates RN-05 / RN-CO-03 UVT threshold for Consumidor Final (222222222222).
 */
export function getUvtThresholdCop(config: Pick<CompanyConfig, "uvt_value_cop" | "max_uvt_consumidor_final">): number {
  return roundMoney(Number(config.uvt_value_cop) * Number(config.max_uvt_consumidor_final));
}

export function isConsumidorFinalBlocked(
  totalCop: number,
  customerIdentification: string,
  config: Pick<CompanyConfig, "uvt_value_cop" | "max_uvt_consumidor_final" | "consumidor_final_nit">
): boolean {
  const cfNit = config.consumidor_final_nit || "222222222222";
  if (customerIdentification.trim() !== cfNit) {
    return false;
  }
  return totalCop >= getUvtThresholdCop(config);
}

/**
 * RN-08: Only Administrador or Vendedor with recepcion_habilitada=true can access Nueva Existencia.
 */
export function canAccessInventoryIntake(user: Pick<AuthUser, "role" | "recepcion_habilitada"> | null): boolean {
  if (!user) return false;
  if (user.role === "Administrador") return true;
  return user.role === "Vendedor" && user.recepcion_habilitada === true;
}

/**
 * Normalizes scanned QR payload ("MZ:EMZ-001" -> "EMZ-001") or raw box_code.
 */
export function parseBoxCodeFromQr(raw: string): string {
  const trimmed = raw.trim();
  if (trimmed.toUpperCase().startsWith("MZ:")) {
    return trimmed.slice(3).trim();
  }
  return trimmed;
}

/**
 * Generates a RFC 4122 UUID v4 for Idempotency-Key headers (RN-07, RN-CO-05).
 */
export function generateUuidV4(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0;
    const v = c === "x" ? r : (r & 0x3) | 0x8;
    return v.toString(16);
  });
}
