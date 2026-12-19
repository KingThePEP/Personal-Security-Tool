# Personal Security Tool

Tool Python sederhana untuk identifikasi perangkat dan pemeriksaan keamanan defensif. Satu file, tanpa dependensi pihak ketiga.

## Fitur

### Scan identitas perangkat
Menampilkan hostname, FQDN, user, OS/kernel, CPU, RAM, disk, IP/MAC, machine ID, product UUID, uptime, dan versi Python.

### Mode defensif (read-only)
Melakukan 12 pemeriksaan keamanan dengan tingkat keparahan dan rekomendasi tindakan:
- proses dengan indikator risiko
- koneksi/port listen publik
- file SUID/SGID berisiko (Linux)
- file kritis world-writable (Linux)
- persistensi user (cron/systemd/autostart Linux, scheduled task/startup Windows)
- persistensi sistem (cron/systemd Linux, Run keys Windows)
- file startup shell (Linux)
- konfigurasi SSH & authorized_keys
- konfigurasi `sshd_config`
- file eksekusi mencurigakan di direktori sementara
- integritas akun/login
- indikator rootkit sederhana (Linux)

Mode defensif **tidak mengubah sistem** (read-only).

## Dukungan platform
- **Linux**: pemeriksaan penuh.
- **Windows**: scan identitas + pemeriksaan defensif yang relevan (proses, port, persistensi startup/task/run key, SSH, file sementara, akun). Pemeriksaan khusus Linux akan dilewati dengan catatan informasi.

## Persyaratan
- Python 3.8+ (disarankan Python 3.10+)
- Tidak perlu paket eksternal

## Cara menjalankan

### Linux / macOS
```bash
python3 "pst 1.0.py"           # scan identitas, lalu menu
python3 "pst 1.0.py" --menu    # langsung menu
python3 "pst 1.0.py" --json    # scan defensif, output JSON
```

### Windows (PowerShell / CMD)
```powershell
python "pst 1.0.py"
python "pst 1.0.py" --menu
python "pst 1.0.py" --json
```

## Kode exit mode `--json`
- `0`: bersih
- `1`: ada temuan (rendah/sedang)
- `2`: ada temuan kritis/tinggi
- `3`: pemeriksaan gagal total

## Struktur
```text
.
├── pst 1.0.py
├── README.md
├── .gitattributes
└── .gitignore
```
