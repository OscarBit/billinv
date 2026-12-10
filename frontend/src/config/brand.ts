/**
 * Decoupled Brand, Typography & Emerald Palette Tokens (RN-UX-01).
 * Swap company name, monogram, tagline, or font tokens here without touching UI logic.
 */
export interface BrandTokens {
  companyShortName: string;
  companyFullName: string;
  systemTitle: string;
  tagline: string;
  monogram: string;
  fonts: {
    sans: string;
    serif: string;
    mono: string;
  };
  palette: {
    primaryBg: string;
    primaryBgHover: string;
    primaryText: string;
    primaryBorder: string;
    accentBadge: string;
    surfaceBg: string;
    surfaceMuted: string;
    cardBg: string;
  };
}

export const BRAND_TOKENS: BrandTokens = {
  companyShortName: "MZ",
  companyFullName: "Empresa MZ Esmeraldas",
  systemTitle: "Billinv · POS & DIAN",
  tagline: "Esmeraldas Colombianas · Control Micro QR & Siigo Nube",
  monogram: "MZ",
  fonts: {
    sans: "font-sans",
    serif: "font-serif",
    mono: "font-mono",
  },
  palette: {
    primaryBg: "bg-emerald-900",
    primaryBgHover: "hover:bg-emerald-800",
    primaryText: "text-emerald-900",
    primaryBorder: "border-emerald-700",
    accentBadge: "bg-emerald-50 text-emerald-800 border border-emerald-200",
    surfaceBg: "bg-slate-50",
    surfaceMuted: "bg-stone-100",
    cardBg: "bg-white",
  },
};
