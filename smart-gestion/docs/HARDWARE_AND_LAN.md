# SMART GESTION — Windows/Android LAN Communication & Hardware Integration Guide

This document explains how **Windows and Android devices communicate offline over a local network**, and how **barcode scanners and printers** operate reliably across desktop and mobile terminals.

---

## 1. How Windows and Android Communicate Without Internet

### 1.1 Network Topology (Local Wi-Fi / Ethernet LAN)
1. **Central Windows Server Host:**
   - One Windows 10/11 PC at the shop, warehouse, or agency runs the SMART GESTION stack (PostgreSQL 16 + FastAPI backend + bundled React PWA frontend).
   - The Windows PC is assigned a **fixed local LAN IP** on the Wi-Fi router (for example, `192.168.1.10`) via router DHCP Address Reservation or static Windows IPv4 configuration, and advertises mDNS hostname `smart-gestion.local`.
   - Windows Defender Firewall opens inbound TCP port `8443` (HTTPS) **strictly on the `Private` network profile** (blocking exposure on untrusted public Wi-Fi).
2. **Local HTTPS (Critical for Android PWA & Camera Access):**
   - Modern Android browsers (Chrome/Edge) enforce the W3C **Secure Context** rule: Service Workers (offline PWA installation) and `navigator.mediaDevices.getUserMedia()` (Android camera barcode scanning) are enabled on `localhost` OR `https://`, and blocked on plain `http://192.168.x.x`.
   - During Windows installation, SMART GESTION generates a local self-hosted Root Certificate Authority (`SmartGestion-Local-CA.crt`) and a server TLS certificate covering `localhost`, `192.168.1.10`, and `smart-gestion.local`.
   - Once an Android smartphone or tablet connects to the shop's Wi-Fi, the administrator downloads `SmartGestion-Local-CA.crt` once, installs it under *Android Settings -> Security -> Encryption & Credentials -> Install CA Certificate*, navigates to `https://192.168.1.10:8443`, and taps **"Install App" (Add to Home Screen)**.
3. **Zero Internet Required:**
   - Because DNS/IP routing between `192.168.1.x` devices happens entirely inside the local Wi-Fi switch/router, unplugging the fiber/ADSL WAN cable from the router does **not** interrupt traffic between Android devices, secondary Windows cashier PCs, and the Central Windows Server.

### 1.2 Offline Queue & Synchronization Lifecycle
```mermaid
sequenceDiagram
    participant Cashier as Android / Windows PWA
    participant IDB as Browser IndexedDB
    participant API as Windows FastAPI (:8443)
    participant PG as PostgreSQL 16

    Note over Cashier,PG: Normal LAN Operation (Wi-Fi Connected, Internet Optional)
    Cashier->>API: POST /api/v1/pos/sales (X-Idempotency-Key: uuid-123)
    API->>PG: BEGIN -> Lock Inventory FOR UPDATE -> Insert Sale & Stock Movement -> COMMIT
    API-->>Cashier: 201 Created (Invoice #INV-2026-0001)
    Cashier->>IDB: Update local catalog & recent sales cache

    Note over Cashier,IDB: Temporary Wi-Fi Drop (Tablet out of Wi-Fi range)
    Cashier->>IDB: Read cached Items/Barcodes & enqueue Sale (uuid-456) in sync_queue
    IDB-->>Cashier: Provisional Offline Receipt queued

    Note over Cashier,PG: Wi-Fi Restored
    Cashier->>API: POST /api/v1/sync/batch (X-Idempotency-Key: uuid-456)
    API->>PG: Check sync_operations(org_id, uuid-456) -> Apply atomically if new
    API-->>Cashier: Sync Ack (Confirmed Invoice # / Conflict Alert if stock depleted)
```

---

## 2. How Local Barcode Scanners Work

SMART GESTION supports **EAN-13** and **Code 128** across three physical scanning modalities:

### 2.1 USB Barcode Scanners (Windows PC & Android OTG)
- **Protocol:** USB HID Keyboard Wedge mode (plug-and-play, zero proprietary drivers required).
- **How SMART GESTION Captures Scans Reliably:**
  - Hardware scanners emit characters at `< 25 ms` intervals terminated by `Enter` (`\r` / `\n`), whereas human typing averages `90–200 ms` per keystroke.
  - Our POS & Barcode Listener (`useBarcodeScanner` hook) monitors keystroke cadence at the `window` level so cashiers can scan items **even when the search box is not focused**, while ignoring normal manual typing in text fields.

### 2.2 Bluetooth HID Barcode Scanners (Android Tablets & Windows Laptops)
- **Protocol:** Bluetooth Classic / BLE HID Keyboard Profile paired directly in Android or Windows Bluetooth settings.
- Operates identically to USB HID wedge scanners with sub-30ms burst detection + `Enter` suffix.

### 2.3 Android Smartphone / Tablet Rear Camera
- **Protocol:** HTML5 Media Capture (`getUserMedia` rear camera `facingMode: "environment"`) + Chromium hardware-accelerated **`BarcodeDetector` API** (with WebAssembly/JS ZXing fallback for older WebViews), configured specifically for `ean_13` and `code_128`.
- **Auditory & Haptic Feedback:** Plays a local WebAudio confirmation beep and `navigator.vibrate(60)` upon valid checksum decode so mobile staff get physical scanner-like feedback.

### 2.4 Internal Barcode Generation Policy (GS1 Compliance)
- When a product lacks a manufacturer barcode, SMART GESTION generates a unique internal code:
  - **Internal EAN-13:** Uses restricted internal circulation prefix **`200`–`299`** (specifically `200` + 9-digit zero-padded sequence + Modulo-10 GS1 check digit). Prefix `200–299` is officially reserved by GS1 for internal store/company use and will **never** collide with or falsely impersonate commercial manufacturer GS1 prefixes (such as `613` for Algeria).
  - **Internal Code 128:** Uses structured alphanumeric prefix `SG-` (e.g., `SG-0001482`) for SKUs, warehouse bins, and custom variants.
- PostgreSQL enforces `UNIQUE (organization_id, barcode_value)` on `item_barcodes` to guarantee zero duplicate assignments.

---

## 3. How Local Printers Work (A4, 80mm, 58mm & Barcode Label Printers)

SMART GESTION uses a **Dual-Path Local Printing Architecture** so every device (Windows PC or Android PWA) can print reliably without cloud print services:

### Path A: Direct OS / Browser Precision Print Templates (Windows & Android)
- **A4 Invoices, Statements & Reports:** Dedicated print-media CSS (`@page { size: A4 portrait; margin: 12mm; }`) and server-generated downloadable PDF documents with embedded Arabic (`Cairo` / `Amiri`) RTL font shaping, supporting Arabic, French, and English per document.
- **80mm & 58mm Thermal Receipt Printers:** Dedicated zero-margin thermal stylesheets (`@page { size: 80mm auto; margin: 0; }` and `@page { size: 58mm auto; margin: 0; }`) compatible with any Windows printer driver (EPSON, Xprinter, Bixolon, Star) or Android Mopria / Wi-Fi / Bluetooth thermal print service.
- **Barcode Label Printers (Zebra, Xprinter, TSC, Dymo):** Vector SVG/Canvas barcode generation (`EAN-13` and `Code 128` bars rendered at exact integer pixel boundaries for crisp thermal head transfer) with configurable label dimensions (`50mm × 30mm`, `40mm × 25mm`, `38mm × 25mm`, or A4 multi-label sticker sheets) displaying **Company/Product Name, Scannable Bars, Human-Readable Code, and Price in `دج` (`DZD`)**.

### Path B: Windows Server Local Print Bridge (Silent Counter Printing from Android/POS)
- Because cashiers using POS terminals or Android tablets on the shop floor often want **one-tap silent receipt printing** to the counter's USB or Ethernet (`TCP :9100`) 80mm thermal printer without dismissing a browser dialog on every sale:
- The FastAPI server running on the Windows host exposes an authenticated LAN endpoint (`POST /api/v1/print-jobs`) that spools ESC/POS receipts or TSPL/ZPL label jobs directly to Windows-connected USB printers or raw LAN thermal printers (`192.168.1.x:9100`).
