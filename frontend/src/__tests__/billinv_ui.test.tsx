import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import App from "../App";
import { BoxDetailCard } from "../components/BoxDetailCard";
import { PosBillingView } from "../components/PosBillingView";
import { apiClient } from "../api/client";
import type { AuthUser, CompanyConfig, GemBox } from "../types/api";
import {
  calculateInvoiceTotals,
  isConsumidorFinalBlocked,
  parseBoxCodeFromQr,
  validatePosLine,
} from "../utils/tax";

const SAMPLE_CONFIG: CompanyConfig = {
  id: 1,
  company_name: "Empresa MZ Esmeraldas",
  nit: "900123456-7",
  address: "Calle 12 # 5-40, Bogotá",
  email: "facturacion@mz.local",
  phone: "6015550100",
  uvt_value_cop: 49799,
  max_uvt_consumidor_final: 5,
  consumidor_final_nit: "222222222222",
  iva_rate: 0.19,
};

const SAMPLE_BOX: GemBox = {
  id: 10,
  box_code: "EMZ-042",
  siigo_product_id: "sg-prod-42",
  initial_carats: "5.00",
  initial_stones: 2,
  sold_carats: "0.00",
  sold_stones: 0,
  stock_carats: "5.00",
  stock_stones: 2,
  shape: "Esmeralda Octagonal",
  treatment: "Aceite Cedro Menor",
  dimensions: "7.5 x 6.1 x 4.2 mm",
  price_per_carat_cop: "100000",
  status: "AVAILABLE",
  qr_payload: "MZ:EMZ-042",
};

const VENDEDOR_NO_INTAKE: AuthUser = {
  id: 3,
  username: "vendedor1",
  full_name: "Carlos Ventas",
  email: "carlos@mz.local",
  role: "Vendedor",
  recepcion_habilitada: false,
  totp_enabled: true,
};

const VENDEDOR_WITH_INTAKE: AuthUser = {
  ...VENDEDOR_NO_INTAKE,
  id: 4,
  username: "vendedor_recep",
  recepcion_habilitada: true,
};

const ADMIN_USER: AuthUser = {
  id: 1,
  username: "admin_mz",
  full_name: "Admin MZ",
  email: "admin@mz.local",
  role: "Administrador",
  recepcion_habilitada: true,
  totp_enabled: true,
};

describe("Tax, UVT & Gemstone Stock Rules (RN-CO-02, RN-CO-03, RN-02, RN-03)", () => {
  it("calculates exact 19% IVA after discount", () => {
    const totals = calculateInvoiceTotals(
      [
        {
          box: SAMPLE_BOX,
          soldStones: 1,
          soldCarats: 2.0,
          discountCop: 20000,
          unitPricePerCaratCop: 100000,
        },
      ],
      0.19
    );

    expect(totals.subtotalCop).toBe(200000);
    expect(totals.discountCop).toBe(20000);
    expect(totals.netBaseCop).toBe(180000);
    expect(totals.ivaCop).toBe(34200);
    expect(totals.totalCop).toBe(214200);
  });

  it("blocks Consumidor Final (222222222222) at or above 5 UVT threshold", () => {
    // 5 * 49799 = 248995
    expect(
      isConsumidorFinalBlocked(248995, "222222222222", SAMPLE_CONFIG)
    ).toBe(true);
    expect(
      isConsumidorFinalBlocked(248994, "222222222222", SAMPLE_CONFIG)
    ).toBe(false);
    expect(
      isConsumidorFinalBlocked(500000, "900888777", SAMPLE_CONFIG)
    ).toBe(false);
  });

  it("enforces RN-03 final stone must consume 100% of remaining carats", () => {
    const err = validatePosLine({
      box: SAMPLE_BOX,
      soldStones: 2,
      soldCarats: 4.5,
      discountCop: 0,
      unitPricePerCaratCop: 100000,
    });
    expect(err).toContain("RN-03");
  });

  it("normalizes MZ: prefix from scanned QR payloads", () => {
    expect(parseBoxCodeFromQr("MZ:EMZ-042")).toBe("EMZ-042");
    expect(parseBoxCodeFromQr("  emz-042 ")).toBe("emz-042");
  });
});

describe("Micro QR Detail Card (RN-UX-03)", () => {
  it("renders box code, gemstone details, and reproducible QR at bottom", () => {
    render(<BoxDetailCard box={SAMPLE_BOX} />);

    const card = screen.getByTestId("box-detail-card");
    expect(card).toHaveTextContent("EMZ-042");
    expect(card).toHaveTextContent("Esmeralda Octagonal");
    expect(card).toHaveTextContent("Aceite Cedro Menor");
    expect(card).toHaveTextContent("7.5 x 6.1 x 4.2 mm");
    expect(card).toHaveTextContent("5.00 ct");

    const qrSection = screen.getByTestId("reproducible-qr-section");
    expect(qrSection).toHaveTextContent("MZ:EMZ-042");
    expect(qrSection.querySelector("svg")).not.toBeNull();
  });
});

describe("RBAC Visibility for Nueva Existencia (RN-08)", () => {
  beforeEach(() => {
    vi.spyOn(apiClient, "listBoxes").mockResolvedValue([SAMPLE_BOX]);
  });

  it("hides Nueva Existencia tab when Vendedor has recepcion_habilitada=false", () => {
    render(
      <App
        initialToken="tok"
        initialUser={VENDEDOR_NO_INTAKE}
        initialConfig={SAMPLE_CONFIG}
      />
    );
    expect(screen.queryByText("Nueva Existencia")).not.toBeInTheDocument();
    expect(screen.queryByText("Admin & Fiscal")).not.toBeInTheDocument();
  });

  it("shows Nueva Existencia tab when Vendedor has recepcion_habilitada=true", () => {
    render(
      <App
        initialToken="tok"
        initialUser={VENDEDOR_WITH_INTAKE}
        initialConfig={SAMPLE_CONFIG}
      />
    );
    expect(screen.getByText("Nueva Existencia")).toBeInTheDocument();
  });

  it("shows both Nueva Existencia and Admin & Fiscal for Administrador", () => {
    render(
      <App
        initialToken="tok"
        initialUser={ADMIN_USER}
        initialConfig={SAMPLE_CONFIG}
      />
    );
    expect(screen.getByText("Nueva Existencia")).toBeInTheDocument();
    expect(screen.getByText("Admin & Fiscal")).toBeInTheDocument();
  });
});

describe("POS Explicit Confirmation Modal Gate (RN-UX-04)", () => {
  it("opens confirmation modal before calling POST /invoices", async () => {
    vi.spyOn(apiClient, "listBoxes").mockResolvedValue([SAMPLE_BOX]);
    vi.spyOn(apiClient, "listInvoices").mockResolvedValue([]);
    const createInvoiceSpy = vi
      .spyOn(apiClient, "createInvoice")
      .mockResolvedValue({
        id: 99,
        siigo_invoice_id: "sg-inv-99",
        idempotency_key: "uuid",
        customer_id: 1,
        seller_id: 1,
        subtotal_cop: "100000.00",
        discount_cop: "0.00",
        iva_cop: "19000.00",
        total_cop: "119000.00",
        status: "EMITTED",
        dian_cufe: "CUFE-TEST-99",
        created_at: "2026-12-09T20:00:00Z",
        items: [],
      });

    render(
      <PosBillingView
        token="tok"
        user={ADMIN_USER}
        config={SAMPLE_CONFIG}
        initialBox={SAMPLE_BOX}
      />
    );

    const emitBtn = screen.getByRole("button", {
      name: /Emitir Factura Electrónica DIAN/i,
    });
    fireEvent.click(emitBtn);

    // Modal must appear and API must NOT have been called yet
    expect(
      screen.getByText("Confirmar Emisión de Factura Electrónica")
    ).toBeInTheDocument();
    expect(createInvoiceSpy).not.toHaveBeenCalled();

    const confirmBtn = screen.getByRole("button", {
      name: /Confirmar y Timbrar DIAN/i,
    });
    fireEvent.click(confirmBtn);

    await waitFor(() => {
      expect(createInvoiceSpy).toHaveBeenCalledTimes(1);
    });
  });
});
