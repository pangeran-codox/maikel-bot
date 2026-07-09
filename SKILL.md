# SKILL.md — Arsitektur Tool-Calling Maikel Bot

Dokumen ini menjelaskan bagaimana Maikel Bot memutuskan "skill"/tool mana yang
dipakai untuk menjawab suatu pesan, dan cara menambah skill baru. Ini bukan
dokumentasi user-facing — ini panduan buat siapa pun (termasuk Claude di sesi
berikutnya) yang mau mengembangkan sistem ini.

## Alur singkat

```
user input
  → core/router.py          (intent kasar: mikrotik / general chat / dst, cek auth)
  → core/decision_engine.py (pilih skill/tool yang relevan, jalankan, susun jawaban)
      → _detect_followup()   apakah ini lanjutan dari pertanyaan sebelumnya?
      → _select_tools()      LLM pilih 0..n tool dari TOOLS registry
      → _execute_tools()     jalankan tool yang dipilih → tool_map → modules/services
      → _build_answer()      LLM susun jawaban HANYA dari data yang dikembalikan tool
  → jawaban ke user
```

Skill di sistem ini ada di **dua level**:
1. **Tool registry** di `core/decision_engine.py` — skill yang dipicu lewat chat AI (`/chat`, WA mode AI).
2. **Module handler** di `modules/*` — skill yang dipicu lewat channel non-chat (webhook Laravel, Netwatch Mikrotik, menu rule-based WA).

---

## 1. Tool registry (`core/decision_engine.py`)

Skill yang bisa dipanggil LLM ada di dict `TOOLS` (baris ~12). Tiap tool:

```python
"nama_tool": {
    "description": "Penjelasan singkat buat LLM milih tool ini kapan.",
    "keywords":    ["kata kunci", "yang", "memicu", "deteksi awal"],
},
```

`keywords` dipakai sebagai sinyal awal (bukan penentu mutlak) — keputusan akhir
tetap dari LLM lewat `_select_tools()`, yang mempertimbangkan histori percakapan
dan follow-up context juga.

Setelah LLM memilih tool, eksekusi sebenarnya terjadi di `_execute_tools()` lewat
`tool_map` — ini yang menghubungkan **nama tool** ke **fungsi Python asli**:

```python
tool_map = {
    "get_resource": _wrap(service.get_resource),   # modules/mikrotik/service.py
    "get_routers_list": lambda: get_all_routers(),  # services/router_manager.py
    ...
}
```

### ✅ Cara nambah tool/skill baru

1. **Tambah entri di `TOOLS`** — description + keywords.
2. **Implementasikan fungsinya** — biasanya di `modules/<nama_module>/service.py`
   atau `services/<nama>.py`. Kalau butuh router aktif (konteks Mikrotik), fungsi
   harus terima 1 parameter `router` (lihat pola di `modules/mikrotik/service.py`).
3. **Daftarkan di `tool_map`** (dalam `_execute_tools()`), pakai `_wrap(fn)` kalau
   perlu router aktif, atau `lambda: fn(...)` kalau tidak.
4. **Test lewat CLI dulu** (`make cli` atau `python main.py cmd`) sebelum dipakai
   di WA/webhook — supaya gampang lihat raw response tanpa noise channel lain.

### ⚠️ Aturan anti-halusinasi (WAJIB dijaga)

Prompt di `_build_answer()` dan persona `mikrotik_expert` di `core/config.py`
secara eksplisit melarang LLM menambahkan field yang tidak ada di JSON hasil
tool (misal: RouterOS tidak punya field "brand"/"device type", jadi bot dilarang
mengarang itu). **Kalau nambah tool baru, pastikan data yang dikembalikan sudah
lengkap/final** — jangan mengandalkan LLM buat "melengkapi" data yang kurang,
karena itu justru akan ditolak oleh instruksi anti-halusinasi atau malah
di-skip diam-diam.

### Auto-detect router aktif

Kalau user menyebut nama router tertentu di kalimatnya, `_detect_router_from_input()`
otomatis switch `active_router` untuk request itu (dan disimpan ke session lewat
`router_manager.set_active_router`). Tool apa pun yang dibungkus `_wrap()` akan
otomatis menerima router yang benar tanpa perlu logic tambahan.

---

## 2. Module handler (`modules/*`)

Beda dari tool registry di atas, module ini dipicu langsung dari channel
tertentu (bukan lewat LLM tool-selection):

| Module | Dipicu dari | Fungsi |
|---|---|---|
| `modules/mikrotik/handler.py` | `core/router.py` saat intent = mikrotik | Entry point sebelum masuk decision_engine |
| `modules/mikrotik/alert.py`   | Background thread (`start_monitor()`, jalan di `api.py` lifespan) | Polling berkala, kirim WA kalau ada kondisi kritis |
| `modules/mikrotik/netwatch.py`| `POST /api/mikrotik/netwatch` | Terima webhook Netwatch RouterOS langsung |
| `modules/wa/handler.py`       | `POST /api/webhook/fonnte` | Menu rule-based per role (guru/admin/teknisi) + mode AI |
| `modules/webhook/handler.py`  | `POST /api/webhook/lab-session` | Event dari Laravel (booking approved/pending) |
| `modules/lab/api.py`          | Router FastAPI terpisah (`include_router`) | Endpoint terkait Lab Management |

### ✅ Cara nambah module/skill baru di level ini

1. Buat folder baru di `modules/<nama>/` dengan `__init__.py` + `handler.py`.
2. Kalau butuh dipicu lewat webhook baru, tambah endpoint di `api.py` yang
   memanggil `handler.handle(...)`.
3. Kalau butuh notifikasi WA, pakai `services/fonnte.py` (`send_wa()`), jangan
   bikin client Fonnte baru.
4. Kalau perlu state per-session/per-user, simpan ke PostgreSQL lewat
   `services/database.py` — **hindari dict global in-memory** kalau skill itu
   penting untuk tetap ada setelah container restart atau kalau nanti sistem
   di-scale ke >1 replica (lihat catatan di README soal `_sessions`, `_ai_mode`,
   `_identity_cache` yang saat ini masih in-memory).

---

## 3. Persona (`core/config.py`)

Persona bukan "skill" dalam artian tool, tapi mengubah *cara* skill yang sama
dijelaskan ke user (gaya bahasa, level teknis). Kalau nambah skill baru yang
butuh penjelasan khusus per-persona, tambahkan instruksi terkait di string
persona yang relevan — jangan taruh logic kondisional di `decision_engine.py`.

---

## 4. Checklist sebelum merge skill baru

- [ ] Tool/module baru tidak mengarang data yang tidak ada di response asli.
- [ ] Kalau butuh router aktif, sudah pakai `_wrap()` atau terima param router.
- [ ] Kalau ada state baru yang perlu persist, sudah lewat PostgreSQL (bukan dict global).
- [ ] Sudah dites lewat `make cli` sebelum dites di WA/webhook.
- [ ] Kalau nambah env var baru, sudah ditambahkan ke `config/env.example` DAN `config/settings.py`.
