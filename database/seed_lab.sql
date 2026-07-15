-- ============================================================
-- Seed data Lab Router Mapping
-- Sesuaikan dengan kondisi MikroTik dan lab di lapangan.
-- Jalankan: psql -U laravel -d maikel_bot -f database/seed_lab.sql
-- ============================================================

-- ── 1. Tambah router ──────────────────────────────────────
-- Sesuaikan host, port, username, password dengan MikroTik kamu
INSERT INTO routers (name, host, port, username, password, location, type, is_active)
VALUES
    ('mikrotik-utama', '103.182.235.42', 2112, 'admin', 'ganti_password_ini', 'Gedung Utama', 'lab', true)
ON CONFLICT (name) DO UPDATE SET
    host       = EXCLUDED.host,
    port       = EXCLUDED.port,
    username   = EXCLUDED.username,
    password   = EXCLUDED.password,
    updated_at = NOW();

-- ── 2. Mapping lab ke router ──────────────────────────────
-- lab_id HARUS sama dengan bot_lab_id di tabel mikrotik_labs Laravel
-- Sesuaikan nat_comment, dhcp_server, network, vlan_id dengan konfigurasi MikroTik

INSERT INTO lab_router (lab_id, lab_name, router_name, nat_comment, dhcp_server, network, vlan_id, interface, is_active)
VALUES
    (1, 'Lab Komputer 7', 'mikrotik-utama', 'lab 7', 'dhcp2', '192.168.70.0/24', 77, 'lab 7', true),
    (2, 'Lab Komputer 8', 'mikrotik-utama', 'lab 8', 'dhcp3', '192.168.80.0/24', 88, 'lab 8', true)
ON CONFLICT (lab_id) DO UPDATE SET
    lab_name    = EXCLUDED.lab_name,
    router_name = EXCLUDED.router_name,
    nat_comment = EXCLUDED.nat_comment,
    dhcp_server = EXCLUDED.dhcp_server,
    network     = EXCLUDED.network,
    vlan_id     = EXCLUDED.vlan_id,
    interface   = EXCLUDED.interface,
    updated_at  = NOW();

-- Cek hasil
SELECT
    lr.lab_id,
    lr.lab_name,
    lr.nat_comment,
    lr.dhcp_server,
    lr.network,
    lr.vlan_id,
    r.host,
    r.port
FROM lab_router lr
JOIN routers r ON r.name = lr.router_name
ORDER BY lr.lab_id;
