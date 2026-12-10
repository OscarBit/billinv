---
name: profile-ux-ui
description: Enforces emerald-inspired sober UI, live camera Micro QR POS ergonomics, and explicit confirmation modals for critical actions.
---
# UX/UI & POS Ergonomics Profile (`billinv` / MZ)

## Mandatory Invariants (`RN-UX`)
1. **Emerald Sober & Elegant Palette (`RN-UX-01`):** Use a restrained emerald-inspired design system (deep emerald primary, neutral slate/stone surfaces, high-contrast typography) with swappable brand logo/font tokens.
2. **Live Camera Micro QR First (`RN-UX-02`):** QR scanning must use live video stream (`getUserMedia` + ZXing/html5-qrcode) optimized for small, high-density Micro QR labels without requiring manual photo capture/upload.
3. **Immediate Scan-to-Detail Output (`RN-UX-03`):** Scanning a box QR immediately renders the box/label code, all gemstone details (carats, stone count, shape, treatment, dimensions, price/ct, status) below, and a reproducible QR at the bottom.
4. **Explicit Confirmation Gates (`RN-UX-04`):** Every state-mutating or irreversible workflow (invoicing DIAN, adding new inventory, creating/modifying users, toggling `recepcion_habilitada`, or issuing credit notes) MUST present a summary confirmation modal before execution.
5. **Low-Friction Counter Flow (`RN-UX-05`):** Salespeople must complete a standard lookup-to-invoice flow in minimal steps with clear, human-readable Spanish feedback for stock limits and Siigo/DIAN validation errors.
