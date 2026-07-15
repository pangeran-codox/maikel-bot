/**
 * Baileys WhatsApp Gateway
 * HTTP server yang wrap @whiskeysockets/baileys.
 *
 * Endpoints:
 *   GET  /           → status koneksi + QR code (kalau belum connect)
 *   GET  /qr         → QR code sebagai PNG image (untuk di-scan)
 *   POST /send        → kirim pesan ke nomor / grup
 *   POST /disconnect  → logout dari WA
 */

import express from "express";
import {
  makeWASocket,
  useMultiFileAuthState,
  DisconnectReason,
  fetchLatestBaileysVersion,
  makeCacheableSignalKeyStore,
} from "@whiskeysockets/baileys";
import pino from "pino";
import QRCode from "qrcode";
import { readFileSync, existsSync } from "fs";

const PORT       = parseInt(process.env.PORT || "3002", 10);
const AUTH_DIR   = process.env.AUTH_DIR || "./auth_info";
const LOG_LEVEL  = process.env.LOG_LEVEL || "silent"; // silent | info | debug

const logger = pino({ level: LOG_LEVEL });
const app    = express();
app.use(express.json());

// ── State ─────────────────────────────────────────────────
let sock        = null;
let qrCodeData  = null;   // base64 QR PNG
let qrCodeRaw   = null;   // raw QR string (untuk terminal)
let isConnected = false;
let reconnectTimer = null;

// ── Connect ───────────────────────────────────────────────

async function connect() {
  const { state, saveCreds } = await useMultiFileAuthState(AUTH_DIR);
  const { version }          = await fetchLatestBaileysVersion();

  console.log(`[baileys] Menggunakan Baileys v${version.join(".")}`);

  sock = makeWASocket({
    version,
    logger,
    auth: {
      creds: state.creds,
      keys:  makeCacheableSignalKeyStore(state.keys, logger),
    },
    generateHighQualityLinkPreview: false,
    // Browser name yang muncul di WA Web session list
    browser: ["Maikel Bot", "Chrome", "1.0.0"],
  });

  // ── Event: credentials di-update → simpan ─────────────
  sock.ev.on("creds.update", saveCreds);

  // ── Event: connection update ───────────────────────────
  sock.ev.on("connection.update", async (update) => {
    const { connection, lastDisconnect, qr } = update;

    if (qr) {
      console.log("[baileys] QR diterima, buka GET /qr untuk scan.");
      qrCodeRaw  = qr;
      qrCodeData = await QRCode.toDataURL(qr);
    }

    if (connection === "open") {
      console.log("[baileys] ✅ Terhubung ke WhatsApp!");
      isConnected = true;
      qrCodeData  = null;
      qrCodeRaw   = null;
      if (reconnectTimer) {
        clearTimeout(reconnectTimer);
        reconnectTimer = null;
      }
    }

    if (connection === "close") {
      isConnected = false;
      const statusCode = lastDisconnect?.error?.output?.statusCode;
      const reason     = DisconnectReason;

      console.log(`[baileys] Koneksi terputus (${statusCode})`);

      // Logout → jangan reconnect otomatis
      if (statusCode === reason.loggedOut) {
        console.log("[baileys] Logged out — hapus auth lalu restart container untuk scan ulang.");
        return;
      }

      // Reconnect setelah 5 detik untuk error lain
      console.log("[baileys] Reconnect dalam 5 detik...");
      reconnectTimer = setTimeout(connect, 5000);
    }
  });
}

// ── Routes ────────────────────────────────────────────────

/**
 * GET /
 * Status koneksi. Kalau belum connect dan QR sudah ada, sertakan QR base64.
 */
app.get("/", (req, res) => {
  res.json({
    service:   "baileys-gateway",
    connected: isConnected,
    qr:        isConnected ? null : (qrCodeData || null),
  });
});

/**
 * GET /qr
 * Tampilkan QR sebagai gambar PNG langsung di browser.
 * Buka http://localhost:3002/qr lalu scan dengan WA.
 */
app.get("/qr", async (req, res) => {
  if (isConnected) {
    return res.status(200).send("<h2>✅ WhatsApp sudah terhubung!</h2>");
  }
  if (!qrCodeData) {
    return res.status(503).send("<h2>⏳ QR belum tersedia, tunggu beberapa detik lalu refresh.</h2>");
  }
  // Kirim HTML dengan gambar QR
  res.send(`
    <!DOCTYPE html>
    <html>
    <head>
      <meta charset="UTF-8">
      <meta http-equiv="refresh" content="10">
      <title>Baileys QR</title>
      <style>
        body { font-family: sans-serif; text-align: center; padding: 40px; }
        img  { border: 1px solid #ddd; padding: 10px; border-radius: 8px; }
        p    { color: #666; font-size: 14px; }
      </style>
    </head>
    <body>
      <h2>Scan QR Code dengan WhatsApp</h2>
      <img src="${qrCodeData}" width="280" height="280" alt="QR Code" />
      <p>Halaman ini auto-refresh tiap 10 detik.</p>
    </body>
    </html>
  `);
});

/**
 * POST /send
 * Body JSON:
 *   { "target": "628xxx", "message": "teks pesan" }   ← ke nomor HP
 *   { "groupId": "120363xxx@g.us", "message": "..." } ← ke grup
 */
app.post("/send", async (req, res) => {
  if (!isConnected || !sock) {
    return res.status(503).json({ success: false, error: "WhatsApp belum terhubung" });
  }

  const { target, groupId, message } = req.body;

  if (!message) {
    return res.status(400).json({ success: false, error: "Field 'message' wajib diisi" });
  }

  try {
    let jid;

    if (groupId) {
      // Kirim ke grup — gunakan groupId langsung
      jid = groupId.includes("@") ? groupId : `${groupId}@g.us`;
    } else if (target) {
      // Kirim ke nomor — normalisasi ke format JID
      let phone = target.toString().trim().replace(/\D/g, "");
      if (phone.startsWith("0")) phone = "62" + phone.slice(1);
      if (!phone.startsWith("62")) phone = "62" + phone;
      jid = `${phone}@s.whatsapp.net`;
    } else {
      return res.status(400).json({ success: false, error: "Field 'target' atau 'groupId' wajib diisi" });
    }

    await sock.sendMessage(jid, { text: message });
    console.log(`[baileys] ✅ Pesan terkirim ke ${jid}`);
    return res.json({ success: true, to: jid });

  } catch (err) {
    console.error(`[baileys] ❌ Gagal kirim: ${err.message}`);
    return res.status(500).json({ success: false, error: err.message });
  }
});

/**
 * POST /disconnect
 * Logout dari WA dan hapus sesi.
 */
app.post("/disconnect", async (req, res) => {
  if (!sock) {
    return res.status(400).json({ success: false, error: "Tidak ada koneksi aktif" });
  }
  try {
    await sock.logout();
    isConnected = false;
    return res.json({ success: true, message: "Logged out dari WhatsApp" });
  } catch (err) {
    return res.status(500).json({ success: false, error: err.message });
  }
});

// ── Start ─────────────────────────────────────────────────
app.listen(PORT, () => {
  console.log(`[baileys] HTTP server jalan di http://0.0.0.0:${PORT}`);
  console.log(`[baileys] Scan QR: http://localhost:${PORT}/qr`);
  connect().catch((err) => console.error("[baileys] connect() error:", err));
});
