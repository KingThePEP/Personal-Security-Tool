#!/usr/bin/env python3
import getpass
import glob
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import uuid
from datetime import datetime, timedelta
from pathlib import Path

IS_WINDOWS = os.name == "nt"
IS_LINUX = platform.system() == "Linux"


def _aktifkan_warna_windows():
    if not IS_WINDOWS:
        return
    try:
        import ctypes
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)
        mode = ctypes.c_uint32()
        if kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            kernel32.SetConsoleMode(handle, mode.value | 0x0004)
    except Exception:
        pass


_aktifkan_warna_windows()

BIRU = "\033[94m"
MERAH = "\033[91m"
HIJAU = "\033[92m"
KUNING = "\033[93m"
TEBAL = "\033[1m"
RESET = "\033[0m"


def dapatkan_ip_lokal():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("8.8.8.8", 80))
            return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "Tidak diketahui"


def dapatkan_daftar_ip():
    hasil = []
    if IS_WINDOWS:
        try:
            proc = subprocess.run(
                ["ipconfig"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                iface = None
                for baris in proc.stdout.splitlines():
                    line = baris.rstrip()
                    if line and not line.startswith(" "):
                        iface = line.rstrip(":")
                    m = re.search(r"IPv4.*?:\s*([0-9.]+)", line)
                    if m and iface:
                        hasil.append(f"{iface}: {m.group(1)}")
        except (OSError, subprocess.SubprocessError):
            pass
    else:
        try:
            proc = subprocess.run(
                ["ip", "-br", "addr"],
                capture_output=True,
                text=True,
                timeout=3,
            )
            if proc.returncode == 0:
                for baris in proc.stdout.splitlines():
                    bagian = baris.split()
                    if len(bagian) >= 3:
                        iface = bagian[0]
                        alamat = [a for a in bagian[2:] if not a.startswith("fe80:")]
                        if alamat:
                            hasil.append(f"{iface}: {', '.join(alamat)}")
        except (OSError, subprocess.SubprocessError):
            pass
    if not hasil:
        hasil.append(dapatkan_ip_lokal())
    return hasil


def dapatkan_mac():
    node = uuid.getnode()
    mac = ":".join(f"{(node >> ele) & 0xff:02x}" for ele in range(40, -1, -8))
    return mac


def dapatkan_os():
    if hasattr(platform, "freedesktop_os_release"):
        try:
            info = platform.freedesktop_os_release()
            nama = info.get("PRETTY_NAME")
            if nama:
                return nama
        except OSError:
            pass
    sistem = platform.system()
    rilis = platform.release()
    return f"{sistem} {rilis}".strip()


def dapatkan_model_cpu():
    cpuinfo = Path("/proc/cpuinfo")
    if cpuinfo.exists():
        try:
            for baris in cpuinfo.read_text(errors="ignore").splitlines():
                if ":" in baris:
                    kunci, nilai = baris.split(":", 1)
                    if kunci.strip().lower() in ("model name", "hardware", "processor"):
                        nilai = nilai.strip()
                        if nilai and nilai != "0":
                            return nilai
        except OSError:
            pass
    if IS_WINDOWS:
        nama = os.environ.get("PROCESSOR_IDENTIFIER", "").strip()
        if nama:
            return nama
        try:
            proc = subprocess.run(
                ["wmic", "cpu", "get", "Name"],
                capture_output=True,
                text=True,
                timeout=4,
            )
            if proc.returncode == 0:
                lines = [l.strip() for l in proc.stdout.splitlines() if l.strip() and l.strip().lower() != "name"]
                if lines:
                    return lines[0]
        except (OSError, subprocess.SubprocessError):
            pass
    proc_name = platform.processor().strip()
    return proc_name or "Tidak diketahui"


def format_bytes(jumlah):
    try:
        jumlah = int(jumlah)
    except (TypeError, ValueError):
        return "Tidak diketahui"
    satuan = ["B", "KB", "MB", "GB", "TB"]
    nilai = float(jumlah)
    for s in satuan:
        if nilai < 1024 or s == satuan[-1]:
            if s == "B":
                return f"{int(nilai)} {s}"
            return f"{nilai:.2f} {s}"
        nilai /= 1024
    return f"{jumlah} B"


def dapatkan_memori():
    meminfo = Path("/proc/meminfo")
    total = tersedia = None
    if meminfo.exists():
        try:
            data = {}
            for baris in meminfo.read_text(errors="ignore").splitlines():
                if ":" in baris:
                    kunci, nilai = baris.split(":", 1)
                    data[kunci.strip()] = nilai.strip()
            if "MemTotal" in data:
                total = int(data["MemTotal"].split()[0]) * 1024
            if "MemAvailable" in data:
                tersedia = int(data["MemAvailable"].split()[0]) * 1024
        except (OSError, ValueError, IndexError):
            pass
    elif IS_WINDOWS:
        try:
            proc = subprocess.run(
                ["wmic", "OS", "get", "TotalVisibleMemorySize,FreePhysicalMemory", "/Value"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                data = {}
                for baris in proc.stdout.splitlines():
                    if "=" in baris:
                        k, v = baris.split("=", 1)
                        data[k.strip()] = v.strip()
                if data.get("TotalVisibleMemorySize"):
                    total = int(data["TotalVisibleMemorySize"]) * 1024
                if data.get("FreePhysicalMemory"):
                    tersedia = int(data["FreePhysicalMemory"]) * 1024
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return (
        format_bytes(total) if total is not None else "Tidak diketahui",
        format_bytes(tersedia) if tersedia is not None else "Tidak diketahui",
    )


def dapatkan_disk():
    path = Path.home().anchor or (os.environ.get("SystemDrive", "C:") + "\\" if IS_WINDOWS else "/")
    try:
        total, terpakai, bebas = shutil.disk_usage(path)
        persen = (terpakai / total * 100) if total else 0
        return f"{format_bytes(total)} (terpakai {format_bytes(terpakai)}, bebas {format_bytes(bebas)}, {persen:.1f}%)"
    except OSError:
        return "Tidak diketahui"


def dapatkan_machine_id():
    if IS_WINDOWS:
        try:
            proc = subprocess.run(
                ["reg", "query", r"HKLM\SOFTWARE\Microsoft\Cryptography", "/v", "MachineGuid"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                m = re.search(r"MachineGuid\s+REG_\w+\s+(\S+)", proc.stdout)
                if m:
                    return m.group(1)
        except (OSError, subprocess.SubprocessError):
            pass
        return "Tidak diketahui"
    for path in ("/etc/machine-id", "/var/lib/dbus/machine-id"):
        p = Path(path)
        if p.exists():
            try:
                nilai = p.read_text(errors="ignore").strip()
                if nilai:
                    return nilai
            except OSError:
                continue
    return "Tidak diketahui"


def dapatkan_product_uuid():
    if IS_WINDOWS:
        try:
            proc = subprocess.run(
                ["wmic", "csproduct", "get", "UUID"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                lines = [l.strip() for l in proc.stdout.splitlines() if l.strip() and l.strip().lower() != "uuid"]
                if lines:
                    return lines[0]
        except (OSError, subprocess.SubprocessError):
            pass
        return "Tidak tersedia"
    p = Path("/sys/class/dmi/id/product_uuid")
    if p.exists():
        try:
            nilai = p.read_text(errors="ignore").strip()
            if nilai:
                return nilai
        except OSError:
            return "Tidak dapat dibaca (butuh izin)"
    return "Tidak tersedia"


def dapatkan_uptime():
    p = Path("/proc/uptime")
    if p.exists():
        try:
            detik = float(p.read_text().split()[0])
            uptime = str(timedelta(seconds=int(detik)))
            boot = datetime.now() - timedelta(seconds=detik)
            return f"{uptime} (boot: {boot.strftime('%Y-%m-%d %H:%M:%S')})"
        except (OSError, ValueError, IndexError):
            pass
    if IS_WINDOWS:
        try:
            proc = subprocess.run(
                ["wmic", "os", "get", "LastBootUpTime", "/Value"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            if proc.returncode == 0:
                m = re.search(r"LastBootUpTime=(\d{14})", proc.stdout)
                if m:
                    boot = datetime.strptime(m.group(1), "%Y%m%d%H%M%S")
                    uptime = str(timedelta(seconds=int((datetime.now() - boot).total_seconds())))
                    return f"{uptime} (boot: {boot.strftime('%Y-%m-%d %H:%M:%S')})"
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    return "Tidak diketahui"


def dapatkan_info_lengkap():
    total_ram, ram_tersedia = dapatkan_memori()
    daftar_ip = dapatkan_daftar_ip()
    disk_label = f"Disk Root ({Path.home().anchor or '/'})"
    info = [
        ("Nama Host", socket.gethostname()),
        ("FQDN", socket.getfqdn()),
        ("Nama Pengguna", getpass.getuser()),
        ("UID", str(os.getuid()) if hasattr(os, "getuid") else "N/A (Windows)"),
        ("Direktori Home", str(Path.home())),
        ("Direktori Kerja", os.getcwd()),
        ("Sistem Operasi", dapatkan_os()),
        ("Nama Kernel", platform.system()),
        ("Rilis Kernel", platform.release()),
        ("Versi Kernel", platform.version()),
        ("Arsitektur", platform.machine()),
        ("Platform", platform.platform()),
        ("Model CPU", dapatkan_model_cpu()),
        ("Jumlah Inti CPU", str(os.cpu_count() or "Tidak diketahui")),
        ("Total RAM", total_ram),
        ("RAM Tersedia", ram_tersedia),
        (disk_label, dapatkan_disk()),
        ("Alamat IP Lokal", dapatkan_ip_lokal()),
        ("Daftar IP Interface", " | ".join(daftar_ip)),
        ("Alamat MAC", dapatkan_mac()),
        ("Machine ID", dapatkan_machine_id()),
        ("Product UUID", dapatkan_product_uuid()),
        ("Uptime", dapatkan_uptime()),
        ("Waktu Scan", datetime.now().strftime("%Y-%m-%d %H:%M:%S")),
        ("Versi Python", platform.python_version()),
    ]
    return info


def tampilkan(info):
    print("=" * 60)
    print("      IDENTITAS PERANGKAT (SCAN LENGKAP)")
    print("=" * 60)
    lebar = max(len(label) for label, _ in info)
    for label, nilai in info:
        print(f"{label:<{lebar}} : {nilai}")
    print("=" * 60)
    print(f"Total data: {len(info)} field")


def simpan_json(info):
    data = {label: nilai for label, nilai in info}
    data["_waktu_simpan"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    nama_file = Path.cwd() / "hasil_identitas.json"
    nama_file.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return nama_file


def bersihkan_layar():
    os.system("clear" if os.name != "nt" else "cls")


def tampilkan_tameng():
    tameng = r"""
          ____________________
         /                    \
        /      .--------.      \
       /      /  .----.  \      \
      /      /  / .--. \  \      \
     |      |  | / /\ \ |  |      |
     |      |  |/ /  \ \|  |      |
     |      |  |\ \  / /|  |      |
     |      |  | \ \/ / |  |      |
      \      \  \ '--' /  /      /
       \      \  '----'  /      /
        \      '--------'      /
         \        SAFE        /
          \__________________/
"""
    for baris in tameng.splitlines():
        print(f"{BIRU}{TEBAL}{baris}{RESET}")
    print(f"{BIRU}{TEBAL}        MODE DEFENSIF - PERLINDUNGAN PERANGKAT{RESET}")
    print(f"{BIRU}{'-' * 60}{RESET}")


def _jalankan(cmd, timeout=5):
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout.strip(), p.stderr.strip()
    except (OSError, subprocess.SubprocessError):
        return 1, "", ""


def _stat_proses(pid):
    try:
        isi = Path(f"/proc/{pid}/stat").read_text(errors="ignore")
        kanan = isi.rsplit(")", 1)[1].split()
        return kanan[0], int(kanan[1])
    except (OSError, ValueError, IndexError):
        return None, None


def _nama_binary(path):
    return str(path).split(" (deleted)")[0].rsplit("/", 1)[-1].lower()


def _iter_proses():
    sendiri = os.getpid()
    if IS_LINUX:
        leluhur = set()
        pid = os.getppid()
        while pid and pid > 0 and pid not in leluhur:
            leluhur.add(pid)
            _, pid = _stat_proses(pid)
        proc_root = Path("/proc")
        if not proc_root.exists():
            return
        for entri in proc_root.iterdir():
            if not entri.name.isdigit():
                continue
            pid = int(entri.name)
            if pid == sendiri or pid in leluhur:
                continue
            state, _ = _stat_proses(pid)
            if state == "Z":
                continue
            try:
                mentah = (entri / "cmdline").read_bytes()
            except OSError:
                continue
            argv = [b.decode("utf-8", "ignore") for b in mentah.split(b"\0") if b]
            if not argv:
                continue
            try:
                exe = os.readlink(entri / "exe")
            except OSError:
                exe = argv[0]
            yield pid, argv, exe
        return

    if IS_WINDOWS:
        rc, out, _ = _jalankan(["tasklist", "/fo", "csv", "/nh"], timeout=8)
        if rc != 0 or not out:
            return
        for baris in out.splitlines():
            baris = baris.strip()
            if not baris:
                continue
            # "Image Name","PID","Session Name","Session#","Mem Usage"
            bagian = [p.strip('"') for p in baris.split('","')]
            if len(bagian) < 2:
                continue
            nama = bagian[0]
            try:
                pid = int(bagian[1])
            except ValueError:
                continue
            if pid == sendiri:
                continue
            yield pid, [nama], nama


LEVEL_URUT = ["KRITIS", "TINGGI", "SEDANG", "RENDAH", "INFORMASI"]
LEVEL_WARNA = {
    "KRITIS": "\033[95m",
    "TINGGI": MERAH,
    "SEDANG": KUNING,
    "RENDAH": "\033[96m",
    "INFORMASI": HIJAU,
}


def _tambah_temuan(temuan, tingkat, kategori, detail, rekomendasi):
    temuan.append({
        "tingkat": tingkat,
        "kategori": kategori,
        "detail": detail,
        "rekomendasi": rekomendasi,
    })


def _warna_level(tingkat):
    return LEVEL_WARNA.get(tingkat, RESET)


def scan_proses_mencurigakan(temuan):
    indikator = {
        "xmrig": "KRITIS", "minerd": "KRITIS", "cryptominer": "KRITIS",
        "kdevtmpfsi": "KRITIS", "kinsing": "KRITIS", "msfconsole": "KRITIS",
        "meterpreter": "KRITIS", "reverse_shell": "KRITIS", "backdoor": "KRITIS",
        "keylogger": "KRITIS", "hydra": "TINGGI", "sqlmap": "TINGGI",
        "nc": "TINGGI", "ncat": "TINGGI", "netcat": "TINGGI", "socat": "TINGGI",
        "nmap": "SEDANG", "masscan": "SEDANG", "nikto": "SEDANG",
    }
    pembuka_shell = {"sh", "bash", "dash", "zsh", "python", "python3", "perl",
                     "ruby", "php", "curl", "wget", "base64", "nc", "ncat", "socat", "env"}
    pola_token = [
        (("nc", "-l"), "TINGGI", "listener netcat"),
        (("ncat", "-l"), "TINGGI", "listener ncat"),
        (("socat", "tcp-listen"), "TINGGI", "listener socat"),
        (("bash", "-i"), "TINGGI", "shell interaktif"),
        (("/dev/tcp/",), "KRITIS", "koneksi reverse shell /dev/tcp"),
    ]
    pola_shell = re.compile(r"(curl|wget|base64)\b.*\|\s*(ba)?sh\b")
    ditemukan = 0
    for pid, argv, exe in _iter_proses():
        dasar = _nama_binary(exe)
        argv0 = _nama_binary(argv[0])
        tingkat = indikator.get(dasar) or indikator.get(argv0)
        alasan = f"binary '{dasar or argv0}' masuk daftar indikator"
        if " (deleted)" in str(exe) and tingkat is None:
            tingkat = "SEDANG"
            alasan = "executable terhapus"
        if tingkat is None:
            for token in argv[1:]:
                nama = _nama_binary(token)
                if Path(nama).stem in indikator and nama.endswith((".py", ".sh", ".pl", ".rb", ".php")):
                    tingkat = indikator[Path(nama).stem]
                    alasan = f"skrip '{nama}' masuk daftar indikator"
                    break
        if tingkat is None and argv0 in pembuka_shell:
            token = [a.lower() for a in argv]
            for pola, level, label in pola_token:
                if any(list(pola) == token[i:i + len(pola)] for i in range(len(token) - len(pola) + 1)):
                    tingkat = level
                    alasan = label
                    break
            if tingkat is None and pola_shell.search(" ".join(token)):
                tingkat = "TINGGI"
                alasan = "unduhan/base64 diteruskan ke shell"
        if tingkat is None:
            continue
        ringkas = " ".join(argv)[:180]
        _tambah_temuan(temuan, tingkat, "Proses dengan indikator risiko",
                       f"PID {pid}: {alasan}: {ringkas}",
                       "Verifikasi proses dan asal binary/command, hentikan jika tidak sah, lalu periksa persistensi terkait.")
        ditemukan += 1
    if ditemukan == 0:
        _tambah_temuan(temuan, "INFORMASI", "Proses", "Tidak ditemukan proses dengan indikator risiko tinggi.",
                       "Tetap pantau proses secara berkala.")


def scan_koneksi_jaringan(temuan):
    cmd = ["ss", "-tulpn"] if not IS_WINDOWS else ["netstat", "-ano"]
    rc, out, _ = _jalankan(cmd, timeout=8)
    if rc != 0 or not out:
        pesan = "Tidak dapat membaca koneksi/port (ss tidak tersedia)." if not IS_WINDOWS else "Tidak dapat membaca koneksi/port (netstat tidak tersedia)."
        saran = "Pastikan paket 'iproute2' terpasang untuk pemeriksaan jaringan." if not IS_WINDOWS else "Pastikan perintah netstat tersedia di Windows."
        _tambah_temuan(temuan, "INFORMASI", "Jaringan", pesan, saran)
        return
    port_kritis = {"4444", "5555", "6666", "1337", "31337", "12345", "27374"}
    port_tinggi = {"23", "2323", "3389", "5900", "6667", "6697", "9001", "9050"}
    ada = 0
    port_wajar = {"22", "53", "80", "443", "631", "5353", "135", "445"}
    for baris in out.splitlines():
        raw = baris.strip()
        if not raw:
            continue
        if IS_WINDOWS:
            if "LISTENING" not in raw.upper():
                continue
            bagian = raw.split()
            if len(bagian) < 4:
                continue
            lokal_token = bagian[1]
            m = re.match(r"^(.*):(\d+)$", lokal_token)
            if not m:
                continue
            lokal, port = m.group(1), m.group(2)
            pid_info = bagian[-1]
            layanan_raw = raw.lower()
            raw_tampil = f"{raw} (PID {pid_info})"
        else:
            if not re.search(r"\bLISTEN\b", raw):
                continue
            lokal = None
            port = None
            for token in raw.split():
                m = re.match(r"^(.*):(\d+)$", token)
                if m and not m.group(2).endswith("*"):
                    lokal = m.group(1)
                    port = m.group(2)
                    break
            if port is None or lokal is None:
                continue
            layanan_raw = raw.lower()
            raw_tampil = raw[:180]
        publik = lokal in ("0.0.0.0", "*", "::", "[::]", "") or not lokal.startswith(("127.", "::1", "[::1]"))
        if not publik:
            continue
        if port in port_kritis or re.search(r"(backdoor|reverse)", layanan_raw):
            _tambah_temuan(temuan, "KRITIS", "Port/listener berbahaya",
                           f"Layanan listen publik pada port sensitif ({port}): {raw_tampil[:180]}",
                           "Tutup port segera, hentikan layanan sumber, periksa backdoor/reverse shell, dan blokir dengan firewall.")
            ada += 1
        elif port in port_tinggi or re.search(r"(nc|netcat|socat|ncat)", layanan_raw):
            _tambah_temuan(temuan, "TINGGI", "Port/listener berisiko",
                           f"Layanan listen publik pada port berisiko ({port}): {raw_tampil[:180]}",
                           "Batasi ke localhost/firewall, verifikasi layanan memang diperlukan, dan matikan jika tidak dikenal.")
            ada += 1
        elif port not in port_wajar:
            _tambah_temuan(temuan, "SEDANG", "Port publik non-standar",
                           f"Layanan listen di publik (port {port}, alamat {lokal}): {raw_tampil[:180]}",
                           "Pastikan layanan sah; bila tidak perlu, bind ke 127.0.0.1 atau tutup port.")
            ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Jaringan", "Tidak ditemukan port publik berisiko tinggi/kritis.",
                       "Pertahankan konfigurasi firewall dan audit port secara berkala.")


def scan_file_suid_sgid(temuan):
    if IS_WINDOWS:
        _tambah_temuan(temuan, "INFORMASI", "SUID/SGID",
                       "Pemeriksaan SUID/SGID tidak berlaku di Windows.",
                       "Gunakan audit izin NTFS/ACL jika diperlukan.")
        return
    rumah = str(Path.home())
    direktori = ["/tmp", "/var/tmp", "/dev/shm", rumah]
    ada = 0
    for d in direktori:
        if not os.path.isdir(d):
            continue
        rc, out, _ = _jalankan(["find", d, "-xdev", "-maxdepth", "4",
                                "-type", "f", "(", "-perm", "-4000", "-o", "-perm", "-2000", ")"],
                               timeout=8)
        if rc != 0:
            continue
        for path in out.splitlines()[:20]:
            path = path.strip()
            if not path:
                continue
            try:
                st = os.stat(path)
            except OSError:
                continue
            tulis = bool(st.st_mode & 0o022)
            eksekusi_dunia = bool(st.st_mode & 0o001)
            if d != rumah:
                tingkat = "TINGGI"
                alasan = "bit SUID/SGID di direktori sementara"
            elif (st.st_uid == 0 and eksekusi_dunia) or tulis:
                tingkat = "TINGGI"
                alasan = "file root/world-executable atau dapat ditulis pihak lain di home"
            else:
                tingkat = "INFORMASI"
                alasan = "bit SUID/SGID di home dengan konteks risiko rendah"
            _tambah_temuan(temuan, tingkat, "File SUID/SGID",
                           f"{path} (uid={st.st_uid}, mode={oct(st.st_mode & 0o7777)[-4:]}, alasan: {alasan})",
                           "Verifikasi kepemilikan dan kebutuhan bit SUID/SGID; hapus bit jika tidak sah.")
            if tingkat != "INFORMASI":
                ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "SUID/SGID", "Tidak ditemukan file SUID/SGID berisiko tinggi.",
                       "Pertahankan kebijakan izin file yang ketat.")


def scan_file_world_writable(temuan):
    if IS_WINDOWS:
        _tambah_temuan(temuan, "INFORMASI", "Izin file kritis",
                       "Pemeriksaan izin world-writable berbasis Unix tidak berlaku di Windows.",
                       "Tinjau izin NTFS pada folder sistem/startup secara berkala.")
        return
    target = ["/etc/cron.d", "/etc/cron.daily", "/etc/cron.hourly", "/etc/profile.d", "/etc/init.d"]
    ada = 0
    for d in target:
        if not os.path.isdir(d):
            continue
        rc, out, _ = _jalankan(["find", d, "-xdev", "-maxdepth", "2", "-type", "f", "-perm", "-0002"], timeout=5)
        if rc == 0 and out:
            for path in out.splitlines()[:20]:
                path = path.strip()
                if path:
                    _tambah_temuan(temuan, "KRITIS", "File kritis world-writable",
                                   f"File sistem bisa ditulis siapa saja: {path}",
                                   "Perbaiki izin segera (mis. chmod o-w), periksa perubahan isi file, dan audit integritas sistem.")
                    ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Izin file kritis", "Tidak ditemukan file kritis yang world-writable.",
                       "Lanjutkan audit izin berkala pada direktori sistem.")


def scan_autorun_persistensi(temuan):
    ada = 0
    pola = ["curl ", "wget ", "http://", "https://", "/tmp/", "/dev/shm", "base64", "nc ", "bash -c", "socat", "reverse",
            "powershell", "frombase64string", "-enc ", "iex", "downloadstring", "rundll32", "regsvr32", "mshta", "bitsadmin"]
    if IS_WINDOWS:
        rc, out, _ = _jalankan(["schtasks", "/query", "/fo", "LIST", "/v"], timeout=10)
        if rc == 0 and out:
            for baris in out.splitlines():
                s = baris.strip()
                if not s.lower().startswith(("task to run:", "taskname:")):
                    continue
                if any(p in s.lower() for p in pola):
                    _tambah_temuan(temuan, "TINGGI", "Persistensi Scheduled Task mencurigakan",
                                   f"Entri scheduled task mengandung pola berisiko: {s[:200]}",
                                   "Verifikasi task tersebut; hapus/nonaktifkan jika tidak sah.")
                    ada += 1
        startup_dirs = []
        appdata = os.environ.get("APPDATA")
        progdata = os.environ.get("ProgramData", r"C:\ProgramData")
        if appdata:
            startup_dirs.append(Path(appdata) / "Microsoft/Windows/Start Menu/Programs/Startup")
        startup_dirs.append(Path(progdata) / "Microsoft/Windows/Start Menu/Programs/Startup")
        for d in startup_dirs:
            if not d.is_dir():
                continue
            for item in d.iterdir():
                if not item.is_file():
                    continue
                nama = item.name.lower()
                if nama.endswith((".lnk", ".url", ".bat", ".cmd", ".vbs", ".js", ".ps1", ".exe", ".scr")):
                    _tambah_temuan(temuan, "SEDANG", "Item startup Windows",
                                   f"Item startup ditemukan: {item}",
                                   "Pastikan item startup ini memang sah; hapus jika tidak dikenal.")
                    ada += 1
        if ada == 0:
            _tambah_temuan(temuan, "INFORMASI", "Persistensi", "Tidak ditemukan indikator persistensi mencurigakan pada scheduled task/startup user.",
                           "Periksa juga Run keys dan scheduled task sistem secara berkala.")
        return

    rc, out, _ = _jalankan(["crontab", "-l"], timeout=4)
    if rc == 0 and out:
        for baris in out.splitlines():
            s = baris.strip()
            if not s or s.startswith("#"):
                continue
            if any(p in s.lower() for p in pola):
                _tambah_temuan(temuan, "KRITIS", "Persistensi cron mencurigakan",
                               f"Entri cron user berisi pola berisiko: {s[:180]}",
                               "Hapus entri cron berbahaya, periksa skrip yang dipanggil, dan ganti kredensial jika perlu.")
                ada += 1
    user_systemd = Path.home() / ".config" / "systemd" / "user"
    if user_systemd.is_dir():
        for svc in user_systemd.rglob("*.service"):
            try:
                teks = svc.read_text(errors="ignore").lower()
            except OSError:
                continue
            if any(p in teks for p in pola):
                _tambah_temuan(temuan, "KRITIS", "Persistensi systemd user mencurigakan",
                               f"Unit systemd user mengandung pola berisiko: {svc}",
                               "Nonaktifkan unit (systemctl --user disable --now), hapus file service, dan telusuri sumbernya.")
                ada += 1
    autostart = Path.home() / ".config" / "autostart"
    if autostart.is_dir():
        for item in autostart.glob("*.desktop"):
            try:
                teks = item.read_text(errors="ignore").lower()
            except OSError:
                continue
            if any(p in teks for p in pola):
                _tambah_temuan(temuan, "TINGGI", "Autostart mencurigakan",
                               f"Entry autostart mengandung pola berisiko: {item}",
                               "Hapus/disable entry autostart dan verifikasi executable yang dijalankan.")
                ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Persistensi", "Tidak ditemukan indikator persistensi mencurigakan pada cron/systemd/autostart user.",
                       "Periksa juga cron sistem secara berkala.")


POLA_EKSEKUSI_RISIKO = [
    (re.compile(r"\b(curl|wget)\b[^\n|]*\|\s*(ba)?sh\b"), "TINGGI", "unduhan diteruskan ke shell"),
    (re.compile(r"\bbase64\b[^\n|]*\|\s*(ba)?sh\b"), "TINGGI", "base64 diteruskan ke shell"),
    (re.compile(r"/dev/tcp/"), "KRITIS", "reverse shell /dev/tcp"),
    (re.compile(r"\bnc\.exe\b|\bnetcat\b[^\n]*\s-e\b|\bnc\b[^\n]*\s-e\b"), "KRITIS", "netcat dengan opsi -e"),
]


def _deteksi_baris_berisiko(baris):
    s = baris.strip().lower()
    if not s or s.startswith("#"):
        return None
    for pola, level, label in POLA_EKSEKUSI_RISIKO:
        if pola.search(s):
            return level, label
    m = re.search(r"(?:^|[\s;|&])(/tmp/\S+|/var/tmp/\S+|/dev/shm/\S+)", s)
    if m and re.search(r"\b(exec|source|bash|sh|python\d*|perl|ruby|php|nohup|xargs)\b", s):
        return "TINGGI", f"eksekusi dari direktori sementara ({m.group(1)})"
    return None


def scan_persistensi_sistem(temuan):
    if IS_WINDOWS:
        ada = 0
        pola = ["powershell", "frombase64string", "-enc ", "iex", "downloadstring", "rundll32", "regsvr32", "mshta", "bitsadmin",
                "http://", "https://", "\\temp\\", "\\appdata\\local\\temp"]
        run_keys = [
            r"HKCU\Software\Microsoft\Windows\CurrentVersion\Run",
            r"HKCU\Software\Microsoft\Windows\CurrentVersion\RunOnce",
            r"HKLM\Software\Microsoft\Windows\CurrentVersion\Run",
            r"HKLM\Software\Microsoft\Windows\CurrentVersion\RunOnce",
        ]
        for key in run_keys:
            rc, out, _ = _jalankan(["reg", "query", key], timeout=6)
            if rc != 0 or not out:
                continue
            for baris in out.splitlines():
                s = baris.strip()
                if not s or s.lower().startswith("hkey_"):
                    continue
                if any(p in s.lower() for p in pola):
                    _tambah_temuan(temuan, "TINGGI", "Run key Windows mencurigakan",
                                   f"{key}: {s[:200]}",
                                   "Verifikasi entri registry Run/RunOnce dan hapus jika tidak sah.")
                    ada += 1
        if ada == 0:
            _tambah_temuan(temuan, "INFORMASI", "Persistensi sistem",
                           "Tidak ditemukan pola berisiko pada Run keys umum Windows.",
                           "Pertahankan audit berkala pada registry Run keys dan scheduled task.")
        return

    berkas = [Path("/etc/crontab")]
    gagal = 0
    for d in ("/etc/cron.d", "/etc/cron.daily", "/etc/cron.hourly",
              "/etc/cron.weekly", "/etc/cron.monthly", "/var/spool/cron/crontabs"):
        dp = Path(d)
        try:
            if dp.is_dir():
                berkas.extend(p for p in dp.iterdir() if p.is_file())
        except OSError:
            gagal += 1
    sd = Path("/etc/systemd/system")
    try:
        if sd.is_dir():
            berkas.extend(p for p in sd.rglob("*.service") if p.is_file())
    except OSError:
        gagal += 1
    ada = 0
    for p in berkas:
        try:
            isi = p.read_text(errors="ignore")
        except OSError:
            gagal += 1
            continue
        for nomor, baris in enumerate(isi.splitlines(), 1):
            if p.suffix == ".service":
                if re.match(r"^\s*Environment\s*=.*LD_PRELOAD", baris, re.I):
                    hasil = ("TINGGI", "LD_PRELOAD pada unit systemd")
                elif re.match(r"^\s*Exec(Start|StartPre|StartPost|Reload|Stop|StopPost)\s*=", baris, re.I):
                    hasil = _deteksi_baris_berisiko(baris.split("=", 1)[1])
                else:
                    continue
            else:
                hasil = _deteksi_baris_berisiko(baris)
            if hasil:
                level, label = hasil
                _tambah_temuan(temuan, level, "Persistensi sistem mencurigakan",
                               f"{p}:{nomor}: {label}: {baris.strip()[:180]}",
                               "Periksa file/entri, verifikasi pemilik dan kebutuhannya, lalu hapus atau nonaktifkan jika tidak sah.")
                ada += 1
    if gagal:
        _tambah_temuan(temuan, "INFORMASI", "Persistensi sistem",
                       f"{gagal} file cron/systemd tidak dapat dibaca (kemungkinan butuh izin root).",
                       "Jalankan dengan izin root untuk audit menyeluruh.")
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Persistensi sistem",
                       "Tidak ditemukan pola berisiko pada cron/systemd sistem.",
                       "Pertahankan audit berkala pada konfigurasi sistem.")


def scan_shell_startup(temuan):
    if IS_WINDOWS:
        _tambah_temuan(temuan, "INFORMASI", "File startup shell",
                       "Pemeriksaan file startup shell Unix tidak berlaku di Windows.",
                       "Gunakan audit startup task/registry untuk persistensi di Windows.")
        return
    rumah = Path.home()
    berkas = [rumah / n for n in (".bashrc", ".bash_profile", ".profile", ".zshrc")]
    berkas += [Path("/etc/bash.bashrc"), Path("/etc/profile")]
    pd = Path("/etc/profile.d")
    try:
        if pd.is_dir():
            berkas.extend(p for p in pd.glob("*.sh") if p.is_file())
    except OSError:
        pass
    ada = 0
    for p in berkas:
        if not p.is_file():
            continue
        try:
            st = p.stat()
            if st.st_mode & 0o022:
                level = "KRITIS" if st.st_mode & 0o002 else "TINGGI"
                _tambah_temuan(temuan, level, "Izin file startup shell lemah",
                               f"File startup dapat ditulis pihak lain ({oct(st.st_mode)[-3:]}): {p}",
                               "Perketat izin file startup dan periksa isinya.")
                ada += 1
            isi = p.read_text(errors="ignore")
        except OSError:
            continue
        for nomor, baris in enumerate(isi.splitlines(), 1):
            hasil = _deteksi_baris_berisiko(baris)
            if hasil:
                level, label = hasil
                _tambah_temuan(temuan, level, "Baris startup shell mencurigakan",
                               f"{p}:{nomor}: {label}: {baris.strip()[:180]}",
                               "Hapus baris tersebut bila tidak sah dan periksa asalnya.")
                ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "File startup shell",
                       "Tidak ditemukan pola berisiko pada file startup shell.",
                       "Periksa file startup secara berkala.")


def _baris_sshd(path, kedalaman=0):
    if kedalaman > 3:
        return
    try:
        for baris in path.read_text(errors="ignore").splitlines():
            s = baris.strip()
            if not s or s.startswith("#"):
                continue
            bagian = s.split(None, 1)
            if len(bagian) < 2:
                continue
            kunci = bagian[0].lower()
            if kunci == "match":
                break
            if kunci == "include":
                pola = bagian[1].split()[0]
                target = Path(pola)
                if not target.is_absolute():
                    target = path.parent / target
                for p in sorted(glob.glob(str(target))):
                    if Path(p).is_file():
                        yield from _baris_sshd(Path(p), kedalaman + 1)
                continue
            yield kunci, bagian[1].strip().lower(), str(path), baris.strip()
    except OSError:
        return


def scan_sshd_config(temuan, config_path=None):
    if IS_WINDOWS and config_path is None:
        progdata = os.environ.get("ProgramData", r"C:\ProgramData")
        utama = Path(progdata) / "ssh" / "sshd_config"
    else:
        utama = Path(config_path) if config_path else Path("/etc/ssh/sshd_config")
    if not utama.is_file():
        _tambah_temuan(temuan, "INFORMASI", "Konfigurasi sshd",
                       "File konfigurasi sshd tidak ditemukan.", "Tidak ada tindakan bila layanan SSH tidak digunakan.")
        return
    d = utama.parent / "sshd_config.d"
    nilai = {}
    for kunci, val, sumber, baris in _baris_sshd(utama):
        if kunci not in nilai:
            nilai[kunci] = (val, sumber, baris)
    ada = 0

    def catat(level, kunci, pesan, saran):
        nonlocal ada
        val, sumber, baris = nilai[kunci]
        _tambah_temuan(temuan, level, "Konfigurasi sshd berisiko",
                       f"{sumber}: {kunci} = {val} — {pesan}: {baris[:180]}", saran)
        ada += 1

    if nilai.get("permitemptypasswords", ("",))[0] == "yes":
        catat("KRITIS", "permitemptypasswords", "login tanpa sandi diizinkan", "Set PermitEmptyPasswords no.")
    if nilai.get("permitrootlogin", ("",))[0] == "yes":
        catat("KRITIS", "permitrootlogin", "login root langsung diizinkan", "Set PermitRootLogin prohibit-password atau no.")
    if "authorizedkeyscommand" in nilai and "authorizedkeyscommanduser" not in nilai:
        catat("TINGGI", "authorizedkeyscommand", "perintah kunci tanpa user khusus", "Tentukan AuthorizedKeysCommandUser non-root.")
    akf = nilai.get("authorizedkeysfile", ("",))[0]
    for akf_path in akf.split():
        if akf_path.startswith(("/tmp/", "/var/tmp/", "/dev/shm/")) or akf_path in ("/tmp", "/dev/shm"):
            catat("TINGGI", "authorizedkeysfile", f"lokasi kunci di direktori sementara ({akf_path})", "Pindahkan path kunci ke direktori home user.")
    if nilai.get("permituserenvironment", ("",))[0] == "yes":
        catat("TINGGI", "permituserenvironment", "user dapat menyuntik variabel lingkungan", "Set PermitUserEnvironment no.")
    if nilai.get("strictmodes", ("",))[0] == "no":
        catat("TINGGI", "strictmodes", "pemeriksaan izin home dinonaktifkan", "Set StrictModes yes.")
    for kunci in ("gatewayports", "allowtcpforwarding", "permittunnel"):
        if nilai.get(kunci, ("",))[0] == "yes":
            catat("SEDANG", kunci, "fitur forwarding aktif", "Nonaktifkan bila tidak diperlukan.")
    try:
        if d.is_dir() and os.stat(d).st_mode & 0o022:
            _tambah_temuan(temuan, "TINGGI", "Direktori Include sshd lemah",
                           f"Direktori {d} dapat ditulis pihak lain.",
                           "Perketat izin direktori dan periksa file konfigurasi di dalamnya.")
            ada += 1
    except OSError:
        pass
    catatan = []
    for kunci in ("x11forwarding", "passwordauthentication", "kbdinteractiveauthentication"):
        if nilai.get(kunci, ("",))[0] == "yes":
            catatan.append(f"{kunci} = yes")
    if nilai.get("usepam", ("",))[0] == "no":
        catatan.append("usepam = no")
    if "port" in nilai and nilai["port"][0] != "22":
        catatan.append(f"port = {nilai['port'][0]}")
    if catatan:
        _tambah_temuan(temuan, "INFORMASI", "Konfigurasi sshd",
                       f"Opsi tidak kritis terdeteksi: {', '.join(catatan)}",
                       "Tinjau sesuai kebijakan akses Anda.")
    elif ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Konfigurasi sshd",
                       "Tidak ditemukan opsi sshd dengan indikator risiko.",
                       "Pertahankan konfigurasi SSH yang aman.")


def scan_ssh_otorisasi(temuan):
    ssh_dir = Path.home() / ".ssh"
    win_auth = None
    if IS_WINDOWS:
        progdata = os.environ.get("ProgramData", r"C:\ProgramData")
        win_auth = Path(progdata) / "ssh" / "administrators_authorized_keys"
        if not ssh_dir.exists() and not (win_auth and win_auth.exists()):
            _tambah_temuan(temuan, "INFORMASI", "SSH", "Direktori SSH user/sistem tidak ditemukan.",
                           "Tidak ada tindakan; pastikan SSH dikonfigurasi aman jika digunakan.")
            return
    auth = ssh_dir / "authorized_keys"
    ada = 0
    if not ssh_dir.exists() and not IS_WINDOWS:
        _tambah_temuan(temuan, "INFORMASI", "SSH", "Direktori ~/.ssh tidak ditemukan.",
                       "Tidak ada tindakan; pastikan SSH dikonfigurasi aman jika digunakan.")
        return
    if IS_WINDOWS and not auth.exists() and win_auth and win_auth.exists():
        auth = win_auth
    if auth.exists():
        try:
            baris_isi = [b.strip() for b in auth.read_text(errors="ignore").splitlines() if b.strip() and not b.strip().startswith("#")]
            st = auth.stat()
        except OSError:
            baris_isi, st = [], None
        if baris_isi:
            _tambah_temuan(temuan, "INFORMASI", "Kunci SSH terdaftar",
                           f"Ditemukan {len(baris_isi)} kunci di authorized_keys: {auth}",
                           "Kunci terdaftar adalah kondisi normal; periksa hanya jika ada kunci yang tidak dikenal.")
        if st is not None and not IS_WINDOWS:
            mode = oct(st.st_mode)[-3:]
            if st.st_mode & 0o002:
                _tambah_temuan(temuan, "KRITIS", "Izin authorized_keys sangat lemah",
                               f"File dapat ditulis siapa saja ({mode}): {auth}",
                               "Perketat izin segera: chmod 600 ~/.ssh/authorized_keys.")
                ada += 1
            elif st.st_mode & 0o020 or mode not in ("600", "400"):
                _tambah_temuan(temuan, "TINGGI", "Izin SSH lemah",
                               f"Izin authorized_keys terlalu longgar ({mode}): {auth}",
                               "Perketat izin dengan: chmod 600 ~/.ssh/authorized_keys && chmod 700 ~/.ssh.")
                ada += 1
            uid_user = os.getuid() if hasattr(os, "getuid") else st.st_uid
            if st.st_uid not in (0, uid_user):
                _tambah_temuan(temuan, "TINGGI", "Pemilik authorized_keys tidak wajar",
                               f"File dimiliki UID {st.st_uid}: {auth}",
                               "Ubah kepemilikan ke user yang sah dan periksa asal file.")
                ada += 1
        if auth.is_symlink():
            try:
                if ssh_dir not in auth.resolve().parents:
                    _tambah_temuan(temuan, "TINGGI", "Symlink authorized_keys mencurigakan",
                                   f"{auth} mengarah ke {auth.resolve()}",
                                   "Pastikan target symlink berada di dalam ~/.ssh dan dimiliki user yang sah.")
                    ada += 1
            except OSError:
                pass
        for baris in baris_isi:
            bagian = baris.split()
            if not bagian:
                continue
            opsi = bagian[0].lower()
            if any(p in opsi for p in ("command=", "permitlisten=", "permitopen=")):
                _tambah_temuan(temuan, "SEDANG", "Opsi kunci SSH dengan pembatasan/forwarding",
                               f"Entri kunci memuat opsi khusus: {baris[:180]}",
                               "Verifikasi apakah opsi tersebut memang diperlukan; hapus kunci bila tidak sah.")
                ada += 1
    else:
        _tambah_temuan(temuan, "INFORMASI", "SSH", "File authorized_keys tidak ditemukan (tidak ada akses remote via key).",
                       "Tidak ada tindakan; pastikan tidak ada mekanisme login jarak jauh tak dikenal.")
        ada += 1

    for nama in ("id_rsa", "id_ed25519", "id_ecdsa"):
        k = ssh_dir / nama
        if k.exists() and not IS_WINDOWS:
            try:
                mode = oct(k.stat().st_mode)[-3:]
                if mode not in ("600", "400"):
                    _tambah_temuan(temuan, "SEDANG", "Izin kunci privat SSH lemah",
                                   f"Izin kunci privat longgar ({mode}): {k}",
                                   "Perketat izin dengan: chmod 600 pada file kunci privat.")
                    ada += 1
            except OSError:
                pass
    rc = ssh_dir / "rc"
    if rc.is_file():
        try:
            isi_rc = rc.read_text(errors="ignore")
        except OSError:
            isi_rc = ""
        for nomor, baris in enumerate(isi_rc.splitlines(), 1):
            hasil = _deteksi_baris_berisiko(baris)
            if hasil and hasil[0] != "INFORMASI":
                _tambah_temuan(temuan, hasil[0], "File ~/.ssh/rc mencurigakan",
                               f"{rc}:{nomor}: {hasil[1]}: {baris.strip()[:180]}",
                               "Periksa isi ~/.ssh/rc dan hapus bila tidak sah.")
                ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "SSH", "Tidak ditemukan indikator risiko tinggi pada konfigurasi SSH user.",
                       "Gunakan autentikasi kunci dan nonaktifkan password login bila memungkinkan.")


def scan_file_eksekusi_tmp(temuan):
    if IS_WINDOWS:
        lokasi = [os.environ.get("TEMP"), os.environ.get("TMP"), str(Path.home() / "AppData/Local/Temp")]
        lokasi = [d for d in dict.fromkeys([x for x in lokasi if x])]
        pola_nama_berisiko = ["xmrig", "kdevtmp", "kinsing", "rshell", "backdoor", "reverse", "miner", "payload", "exploit", "bot", "malware", "mimikatz"]
        ekstensi_berisiko = (".exe", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".dll", ".jar", ".com")
    else:
        lokasi = ["/tmp", "/var/tmp", "/dev/shm"]
        pola_nama_berisiko = ["xmrig", "kdevtmp", "kinsing", "rshell", "backdoor", "reverse", "miner", "payload", "exploit", "bot", "malware"]
        ekstensi_berisiko = (".sh", ".elf", ".run", ".out", ".py", ".pl", ".rb", ".php", ".so")
    ada = 0
    for d in lokasi:
        if not os.path.isdir(d):
            continue
        try:
            for entry in os.scandir(d):
                try:
                    st = entry.stat(follow_symlinks=False)
                except OSError:
                    continue
                if not entry.is_file(follow_symlinks=False):
                    continue
                nama = entry.name.lower()
                path = entry.path
                executable = bool(st.st_mode & 0o111)
                if not IS_WINDOWS:
                    if nama.startswith(".x") and nama.endswith("-lock"):
                        continue
                    if nama.startswith(".xfsm-ice-") or nama.startswith(".ice-unix"):
                        continue
                    if nama.startswith(".font-unix") or nama.startswith(".x11-unix"):
                        continue

                alasan = None
                tingkat = "SEDANG"
                if any(p in nama for p in pola_nama_berisiko):
                    alasan = "nama cocok dengan indikator risiko"
                    tingkat = "KRITIS"
                elif executable and nama.endswith(ekstensi_berisiko):
                    alasan = "file executable dengan ekstensi skrip/biner mencurigakan"
                    tingkat = "TINGGI"
                elif executable and nama.startswith("."):
                    alasan = "file tersembunyi yang executable"
                    tingkat = "TINGGI"
                else:
                    try:
                        with open(path, "rb") as f:
                            magic = f.read(4)
                        if (not IS_WINDOWS) and magic == b"\x7fELF" and (executable or d in ("/dev/shm",)):
                            alasan = "file ELF/biner ditemukan di direktori sementara"
                            tingkat = "KRITIS" if d == "/dev/shm" else "TINGGI"
                        elif IS_WINDOWS and magic[:2] == b"MZ":
                            alasan = "file executable PE ditemukan di direktori sementara"
                            tingkat = "TINGGI"
                    except OSError:
                        pass

                if alasan:
                    _tambah_temuan(temuan, tingkat, "File mencurigakan di direktori sementara",
                                   f"{path} (alasan: {alasan}, exec={executable}, size={st.st_size}B)",
                                   "Jangan jalankan file; periksa hash/proses asal, karantina atau hapus jika tidak dikenal, dan scan dengan AV.")
                    ada += 1
        except OSError:
            continue
    if ada == 0:
        lokasi_str = ", ".join(lokasi) if lokasi else "direktori sementara"
        _tambah_temuan(temuan, "INFORMASI", "Direktori sementara", f"Tidak ditemukan file eksekusi/biner mencurigakan di {lokasi_str}.",
                       "Bersihkan direktori sementara secara berkala.")


def scan_integritas_login(temuan):
    ada = 0
    if IS_WINDOWS:
        rc, out, _ = _jalankan(["net", "user"], timeout=8)
        if rc == 0 and out:
            # cek akun aktif sederhana (best-effort)
            rc2, out2, _ = _jalankan(["net", "user", "Guest"], timeout=6)
            if rc2 == 0 and re.search(r"Account active\s+Yes", out2, re.I):
                _tambah_temuan(temuan, "SEDANG", "Akun Guest aktif",
                               "Akun Guest Windows dalam keadaan aktif.",
                               "Nonaktifkan akun Guest jika tidak diperlukan (net user Guest /active:no).")
                ada += 1
        if ada == 0:
            _tambah_temuan(temuan, "INFORMASI", "Integritas akun", "Tidak ditemukan indikator akun berisiko sederhana pada Windows.",
                           "Terapkan kebijakan password kuat dan audit akun lokal secara berkala.")
        return

    passwd = Path("/etc/passwd")
    if passwd.exists():
        try:
            for baris in passwd.read_text(errors="ignore").splitlines():
                bagian = baris.split(":")
                if len(bagian) >= 3 and bagian[2] == "0" and bagian[0] != "root":
                    _tambah_temuan(temuan, "KRITIS", "Akun UID 0 tidak wajar",
                                   f"Akun memiliki hak root (UID 0): {bagian[0]}",
                                   "Segera audit akun ini; kunci/hapus jika tidak sah dan periksa riwayat login.")
                    ada += 1
                if len(bagian) >= 2 and bagian[1] == "":
                    _tambah_temuan(temuan, "KRITIS", "Akun tanpa sandi",
                                   f"Field password kosong di /etc/passwd: {bagian[0]}",
                                   "Kunci akun atau set password kuat segera (passwd/usermod -L).")
                    ada += 1
        except OSError:
            pass
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Integritas akun", "Tidak ditemukan akun UID 0 ganda atau akun tanpa sandi di /etc/passwd.",
                       "Terapkan kebijakan password kuat dan audit akun berkala.")


def scan_rootkit_sederhana(temuan):
    if IS_WINDOWS:
        _tambah_temuan(temuan, "INFORMASI", "Rootkit (indikator dasar)",
                       "Pemeriksaan modul kernel/LD_PRELOAD tidak berlaku di Windows.",
                       "Gunakan Microsoft Defender/EDR dan pemeriksaan driver/kernel Windows untuk analisis lebih dalam.")
        return
    ada = 0
    pola_modul = ["reptile", "diamorphine", "rootkit", "sniffer", "hideproc"]
    rc, out, _ = _jalankan(["lsmod"], timeout=4)
    if rc == 0 and out:
        for baris in out.splitlines()[1:]:
            nama = baris.split()[0].lower() if baris.split() else ""
            if any(p in nama for p in pola_modul):
                _tambah_temuan(temuan, "KRITIS", "Modul kernel mencurigakan",
                               f"Modul kernel terdeteksi: {baris.strip()[:180]}",
                               "Isolasi sistem, kumpulkan bukti, pertimbangkan reinstall/boot dari media bersih; jangan percaya sistem terkompromi.")
                ada += 1
    p = Path("/etc/ld.so.preload")
    if p.exists():
        try:
            isi = p.read_text(errors="ignore").strip()
        except OSError:
            isi = ""
        if isi:
            _tambah_temuan(temuan, "KRITIS", "LD_PRELOAD global terdeteksi",
                           f"File {p} berisi entri (indikasi hooking/rootkit): {isi[:180]}",
                           "Periksa file yang direferensikan, validasi paket, dan pulihkan dari backup tepercaya jika terkonfirmasi.")
            ada += 1
    # cek env LD_PRELOAD pada proses sendiri
    if os.environ.get("LD_PRELOAD"):
        _tambah_temuan(temuan, "TINGGI", "LD_PRELOAD aktif di lingkungan",
                       f"Variabel LD_PRELOAD terdeteksi: {os.environ.get('LD_PRELOAD')}",
                       "Periksa sumber LD_PRELOAD; unset jika tidak sah dan investigasi proses terkait.")
        ada += 1
    if ada == 0:
        _tambah_temuan(temuan, "INFORMASI", "Rootkit (indikator dasar)", "Tidak ditemukan indikator rootkit sederhana (modul/ld.so.preload).",
                       "Gunakan tool khusus (rkhunter/chkrootkit) untuk pemeriksaan lebih mendalam.")


LANGKAH_PEMERIKSAAN = [
    ("Proses dengan indikator risiko", scan_proses_mencurigakan),
    ("Koneksi/port jaringan terbuka", scan_koneksi_jaringan),
    ("File SUID/SGID", scan_file_suid_sgid),
    ("File kritis world-writable", scan_file_world_writable),
    ("Persistensi user (cron/systemd/autostart)", scan_autorun_persistensi),
    ("Persistensi cron/systemd sistem", scan_persistensi_sistem),
    ("File startup shell (.bashrc/dsb.)", scan_shell_startup),
    ("Konfigurasi SSH & authorized_keys", scan_ssh_otorisasi),
    ("Konfigurasi sshd", scan_sshd_config),
    ("File eksekusi di direktori sementara", scan_file_eksekusi_tmp),
    ("Integritas akun/login", scan_integritas_login),
    ("Indikasi rootkit (sederhana)", scan_rootkit_sederhana),
]


def jalankan_pemeriksaan(saat_mulai=None, saat_selesai=None):
    waktu = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    temuan = []
    hasil_langkah = []
    for nama, fn in LANGKAH_PEMERIKSAAN:
        if saat_mulai:
            saat_mulai(nama)
        sebelum = len(temuan)
        ok = True
        try:
            fn(temuan)
        except Exception as e:
            ok = False
            _tambah_temuan(temuan, "RENDAH", "Pemeriksaan gagal",
                           f"Pemeriksaan '{nama}' gagal: {e}",
                           "Periksa dependensi/perintah sistem lalu jalankan ulang scan.")
        sesudah = len(temuan)
        baru = temuan[sebelum:sesudah]
        jumlah_nyata = sum(1 for t in baru if t["tingkat"] != "INFORMASI")
        hasil_langkah.append({"nama": nama, "ok": ok, "jumlah": jumlah_nyata, "baru": baru})
        if saat_selesai:
            saat_selesai(nama, baru, ok)
    rekap = {lvl: 0 for lvl in LEVEL_URUT}
    for t in temuan:
        rekap[t["tingkat"]] = rekap.get(t["tingkat"], 0) + 1
    sukses = sum(1 for h in hasil_langkah if h["ok"])
    gagal = len(hasil_langkah) - sukses
    if sukses == 0:
        kode, status = 3, "error"
    elif rekap.get("KRITIS", 0) + rekap.get("TINGGI", 0) > 0:
        kode, status = 2, "kritis"
    elif any(rekap.get(lvl, 0) for lvl in LEVEL_URUT[:-1]):
        kode, status = 1, "temuan"
    else:
        kode, status = 0, "bersih"
    return {
        "waktu": waktu,
        "host": socket.gethostname(),
        "status": status,
        "exit_code": kode,
        "pemeriksaan_gagal": gagal,
        "rekap": rekap,
        "temuan": temuan,
        "langkah": hasil_langkah,
    }


def payload_json(hasil):
    return {
        "waktu": hasil["waktu"],
        "host": hasil["host"],
        "status": hasil["status"],
        "exit_code": hasil["exit_code"],
        "pemeriksaan_gagal": hasil["pemeriksaan_gagal"],
        "rekap": hasil["rekap"],
        "pemeriksaan": [
            {"nama": h["nama"], "ok": h["ok"], "temuan_prioritas": h["jumlah"]}
            for h in hasil["langkah"]
        ],
        "temuan": [
            {"tingkat": t["tingkat"], "kategori": t["kategori"],
             "detail": t["detail"], "rekomendasi": t["rekomendasi"]}
            for t in hasil["temuan"]
        ],
    }


def _cetak_hasil_pemeriksaan(nama, baru, ok):
    tanda = f"{HIJAU}[✓]{RESET}" if ok else f"{KUNING}[!]{RESET}"
    nyata = [t for t in baru if t["tingkat"] != "INFORMASI"]
    info = [t for t in baru if t["tingkat"] == "INFORMASI"]
    if nyata:
        urut = {lvl: i for i, lvl in enumerate(LEVEL_URUT)}
        tertinggi = min((t["tingkat"] for t in nyata), key=lambda x: urut.get(x, 99))
        warna = _warna_level(tertinggi)
        status = f"{warna}{len(nyata)} temuan (tertinggi: {tertinggi}){RESET}"
    elif info:
        status = f"{HIJAU}bersih (catatan informasi: {len(info)}){RESET}"
    else:
        status = f"{HIJAU}bersih{RESET}"
    print(f"  {tanda} {nama}: {status}")
    return len(nyata)


def jalankan_mode_defens():
    bersihkan_layar()
    tampilkan_tameng()
    print(f"{TEBAL}Memulai scanning keamanan perangkat ({len(LANGKAH_PEMERIKSAAN)} pemeriksaan)...{RESET}")
    print(f"{BIRU}Kategori: KRITIS | TINGGI | SEDANG | RENDAH | INFORMASI{RESET}")
    print("")
    hasil = jalankan_pemeriksaan(
        lambda nama: print(f"{BIRU}[*]{RESET} Memeriksa: {nama} ..."),
        _cetak_hasil_pemeriksaan,
    )
    temuan = hasil["temuan"]
    hasil_langkah = hasil["langkah"]
    rekap = hasil["rekap"]

    print("")
    print(f"{BIRU}{TEBAL}{'=' * 64}{RESET}")
    print(f"{BIRU}{TEBAL}                    RINGKASAN LAPORAN{RESET}")
    print(f"{BIRU}{TEBAL}{'=' * 64}{RESET}")
    print(f"Waktu scan       : {hasil['waktu']}")
    print(f"Host             : {hasil['host']}")
    print(f"Total pemeriksaan: {len(LANGKAH_PEMERIKSAAN)}")
    sukses = sum(1 for h in hasil_langkah if h["ok"])
    print(f"Pemeriksaan OK   : {sukses}/{len(LANGKAH_PEMERIKSAAN)}")
    print(f"Pemeriksaan gagal: {hasil['pemeriksaan_gagal']}")
    print("")
    print("Rekap temuan per kategori:")
    for lvl in LEVEL_URUT:
        warna = _warna_level(lvl)
        print(f"  - {warna}{lvl:<10}{RESET}: {rekap.get(lvl, 0)}")

    temuan_aksi = [t for t in temuan if t["tingkat"] != "INFORMASI"]
    print("")
    if not temuan_aksi:
        print(f"{HIJAU}{TEBAL}[AMAN] Tidak ditemukan indikator risiko yang perlu ditindaklanjuti.{RESET}")
        print(f"{HIJAU}Semua pemeriksaan selesai dan tidak ada temuan risiko (KRITIS/TINGGI/SEDANG/RENDAH).{RESET}")
    else:
        kritis_tinggi = rekap.get("KRITIS", 0) + rekap.get("TINGGI", 0)
        if kritis_tinggi > 0:
            print(f"{MERAH}{TEBAL}[PERINGATAN] Ditemukan {len(temuan_aksi)} temuan (termasuk {kritis_tinggi} KRITIS/TINGGI).{RESET}")
        else:
            print(f"{KUNING}{TEBAL}[PERHATIAN] Ditemukan {len(temuan_aksi)} temuan yang perlu ditinjau.{RESET}")

    print("")
    print(f"{BIRU}{TEBAL}{'=' * 64}{RESET}")
    print(f"{BIRU}{TEBAL}              DAFTAR TEMUAN ({len(temuan)}){RESET}")
    print(f"{BIRU}{TEBAL}{'=' * 64}{RESET}")
    if not temuan:
        print(f"{HIJAU}Tidak ada temuan sama sekali.{RESET}")
    else:
        urut_index = {lvl: i for i, lvl in enumerate(LEVEL_URUT)}
        temuan_urut = sorted(temuan, key=lambda x: urut_index.get(x["tingkat"], 99))
        for i, t in enumerate(temuan_urut, 1):
            warna = _warna_level(t["tingkat"])
            label = "INFORMASI" if t["tingkat"] == "INFORMASI" else "TEMUAN"
            print(f"{warna}{TEBAL}{i}. [{label}][{t['tingkat']}] {t['kategori']}{RESET}")
            print(f"   - Informasi temuan : {t['detail']}")
            print(f"   - Rekomendasi tindakan : {t['rekomendasi']}")
            print("")

    print(f"{BIRU}{TEBAL}Detail pemeriksaan:{RESET}")
    for h in hasil_langkah:
        tanda = f"{HIJAU}✓{RESET}" if h["ok"] else f"{KUNING}!{RESET}"
        print(f"  {tanda} {h['nama']} (temuan prioritas: {h['jumlah']})")

    print(f"{BIRU}{TEBAL}{'=' * 64}{RESET}")
    try:
        input(f"\n{BIRU}Tekan Enter untuk kembali ke menu...{RESET}")
    except (EOFError, KeyboardInterrupt):
        print()
    return hasil["exit_code"]


def cari_terminal():
    if IS_WINDOWS:
        for nama in ("wt.exe", "cmd.exe", "powershell.exe"):
            path = shutil.which(nama)
            if path:
                return nama
        return None
    kandidat = [
        "x-terminal-emulator",
        "qterminal",
        "xfce4-terminal",
        "gnome-terminal",
        "konsole",
        "mate-terminal",
        "lxterminal",
        "xterm",
    ]
    for nama in kandidat:
        path = shutil.which(nama)
        if path:
            return nama
    return None


def buka_terminal_menu():
    script = Path(__file__).resolve()
    python = sys.executable or ("python" if IS_WINDOWS else "python3")
    terminal = cari_terminal()
    if not terminal:
        print("\n[!] Terminal emulator tidak ditemukan. Menu dibuka di terminal ini.")
        menu_interaktif()
        return False

    perintah = None
    if IS_WINDOWS:
        if terminal == "wt.exe":
            perintah = [terminal, "new-tab", python, str(script), "--menu"]
        elif terminal == "cmd.exe":
            perintah = [terminal, "/c", "start", "PersonalSecurityTool", python, str(script), "--menu"]
        elif terminal == "powershell.exe":
            perintah = [terminal, "-NoExit", "-Command", f"& '{python}' '{script}' --menu"]
        else:
            perintah = [terminal, python, str(script), "--menu"]
    else:
        if terminal in ("gnome-terminal", "mate-terminal"):
            perintah = [terminal, "--", python, str(script), "--menu"]
        elif terminal == "konsole":
            perintah = [terminal, "-e", python, str(script), "--menu"]
        elif terminal == "xfce4-terminal":
            perintah = [terminal, "-e", f"{python} {script} --menu"]
        else:
            perintah = [terminal, "-e", python, str(script), "--menu"]

    try:
        kwargs = {}
        if IS_WINDOWS:
            kwargs["creationflags"] = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)
        else:
            kwargs["start_new_session"] = True
        subprocess.Popen(
            perintah,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            **kwargs,
        )
        print(f"\n[+] Terminal baru dibuka ({terminal}) untuk pemilihan mode.")
        return True
    except OSError as e:
        print(f"\n[!] Gagal membuka terminal baru: {e}")
        print("[!] Menu dibuka di terminal ini.")
        menu_interaktif()
        return False


def menu_interaktif():
    while True:
        print("")
        print("=" * 45)
        print("             MENU UTAMA")
        print("=" * 45)
        print("1. Scan identitas perangkat")
        print("2. Mode defens (scan keamanan)")
        print("0. Keluar")
        print("=" * 45)
        try:
            pilihan = input("Pilih mode [1/2/0]: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nKeluar.")
            break

        if pilihan == "1":
            print("")
            info = dapatkan_info_lengkap()
            tampilkan(info)
        elif pilihan == "2":
            jalankan_mode_defens()
        elif pilihan == "0":
            print("Keluar dari menu.")
            break
        else:
            print("Pilihan tidak valid. Masukkan 1, 2, atau 0.")


def main():
    args = sys.argv[1:]

    if "--json" in args:
        hasil = jalankan_pemeriksaan()
        print(json.dumps(payload_json(hasil), indent=2, ensure_ascii=False))
        return hasil["exit_code"]

    if "--menu" in args:
        menu_interaktif()
        return 0

    # Mode default: langsung scan saat file dijalankan
    info = dapatkan_info_lengkap()
    tampilkan(info)

    # Buka terminal baru untuk pemilihan mode
    buka_terminal_menu()

    # Biarkan terminal identitas tetap terbuka
    print("\nTerminal identitas ini tetap terbuka.")
    try:
        input("Tekan Enter untuk keluar...")
    except (EOFError, KeyboardInterrupt):
        print()
        pass
    return 0


if __name__ == "__main__":
    sys.exit(main())
