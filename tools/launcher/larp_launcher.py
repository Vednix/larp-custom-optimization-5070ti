"""Unified self-service dark-mode GUI launcher for LARP (Stock & Custom Editions).

Designed so any user (even without CLI experience) can:
- Set and verify game-dir.txt (game_scarlett_master.exe + shaders.rpf)
- Check & fix NVIDIA shader heap (2048 MiB) and 4 GB global shader disk-cache cap
- Check & install Python `blake3` dependency if missing
- Run 10-phase offline shader/PSO precompilation + live progress monitor
- Configure Resolution, Ray Tracing presets (Series X & S), Upscaler Mode,
  Frame Generation, and Target FPS (`settings.ini` + `options.ini`)
- Manage saves, slots, portable backups/imports, and launch Series X / Series S
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
import re
import subprocess
import sys
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def resolve_root() -> Path:
    if len(sys.argv) > 1:
        cand = Path(sys.argv[1]).resolve()
        if cand.is_dir():
            return cand
    p = Path(__file__).resolve()
    for base in (p.parent, p.parents[1], p.parents[2] if len(p.parents) > 2 else p.parent):
        if (base / "bin" / "larp.exe").is_file() or (base / "options.ini").is_file():
            return base
    return Path.cwd()


ROOT = resolve_root()
TOOLS_PSO = ROOT / "tools"
TOOLS_DEPS = (TOOLS_PSO / "blake3_deps") if (TOOLS_PSO / "blake3_deps").is_dir() else (ROOT / "blake3_deps")
EVIDENCE = ROOT / "pattern-evidence"
PROGRESS_JSON = EVIDENCE / "progress.json"
WORKER_LOCK = EVIDENCE / "worker.lock"
CACHE_DIR = ROOT / "cache"
PIPELINES_DIR = CACHE_DIR / "pipelines"
SHADERS_DIR = CACHE_DIR / "shaders"
LARP_EXE = ROOT / "bin" / "larp.exe"
OPTIONS_INI = ROOT / "options.ini"
GAME_DIR_TXT = ROOT / "game-dir.txt"
SETTINGS_INI = ROOT / "data" / "7952987A" / "settings.ini"

# ---------------------------------------------------------------------------
# Fast in-process Win32 process enumeration (< 0.5 ms, zero subprocesses)
# ---------------------------------------------------------------------------
_TH32CS_SNAPPROCESS = 0x00000002
_INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.POINTER(ctypes.c_ulong)),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


_k32 = ctypes.windll.kernel32
_k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
_k32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
_k32.Process32FirstW.restype = wintypes.BOOL
_k32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.Process32NextW.restype = wintypes.BOOL
_k32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(_PROCESSENTRY32W)]
_k32.CloseHandle.restype = wintypes.BOOL
_k32.CloseHandle.argtypes = [wintypes.HANDLE]


def larp_exe_running_fast() -> bool:
    """Return True if any `larp.exe` process is running via Toolhelp32 (< 0.5 ms)."""
    snap = _k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == _INVALID_HANDLE_VALUE:
        return False
    try:
        pe = _PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = _k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            if pe.szExeFile.lower() == "larp.exe":
                return True
            ok = _k32.Process32NextW(snap, ctypes.byref(pe))
        return False
    finally:
        _k32.CloseHandle(snap)


def compiler_or_game_running_fast(prog_info: dict | None = None, prog_mtime: float | None = None) -> tuple[bool, bool]:
    """Return (compiler_running, larp_exe_running) without spawning subprocesses."""
    game = larp_exe_running_fast()
    comp = False
    if WORKER_LOCK.is_file() and prog_info is not None and prog_mtime is not None:
        ph = prog_info.get("phase", "")
        if ph in ("Compilando", "Repetindo lote", "Analisando evidencias e gerando fila", "Aguardando o jogo fechar"):
            if (time.time() - prog_mtime) < 45.0:
                comp = True
    return comp, game


# ---------------------------------------------------------------------------
# Option definitions & settings.ini helpers
# ---------------------------------------------------------------------------
RES_OPTIONS = [
    ("default", "Padrão Console (4K SX / 1080p SS)", "Console Default (4K SX / 1080p SS)"),
    ("3840x2160", "3840x2160 (4K UHD)", "3840x2160 (4K UHD)"),
    ("2560x1440", "2560x1440 (1440p QHD)", "2560x1440 (1440p QHD)"),
    ("1920x1080", "1920x1080 (1080p FHD)", "1920x1080 (1080p FHD)"),
    ("1664x936", "1664x936 (936p)", "1664x936 (936p)"),
    ("1280x720", "1280x720 (720p HD)", "1280x720 (720p HD)"),
    ("3440x1440", "3440x1440 (21:9 Ultrawide)", "3440x1440 (21:9 Ultrawide)"),
    ("5120x1440", "5120x1440 (32:9 Super Ultrawide)", "5120x1440 (32:9 Super Ultrawide)"),
]

RT_KEYS = (
    "rt_dynamic_shadows",
    "rt_lod_light_shadows",
    "rt_directional_shadows",
    "rt_local_shadows",
    "bvh_quality",
    "global_illumination_quality",
)

RT_PRESETS: dict[str, dict[str, str]] = {
    "off_min": {
        "rt_dynamic_shadows": "off",
        "rt_lod_light_shadows": "off",
        "rt_directional_shadows": "low",
        "rt_local_shadows": "low",
        "bvh_quality": "low",
        "global_illumination_quality": "low",
    },
    "balanced": {
        "rt_dynamic_shadows": "off",
        "rt_lod_light_shadows": "default",
        "rt_directional_shadows": "default",
        "rt_local_shadows": "default",
        "bvh_quality": "default",
        "global_illumination_quality": "default",
    },
    "console_default": {
        "rt_dynamic_shadows": "default",
        "rt_lod_light_shadows": "default",
        "rt_directional_shadows": "default",
        "rt_local_shadows": "default",
        "bvh_quality": "default",
        "global_illumination_quality": "default",
    },
    "full_ultra": {
        "rt_dynamic_shadows": "on",
        "rt_lod_light_shadows": "on",
        "rt_directional_shadows": "ultra",
        "rt_local_shadows": "ultra",
        "bvh_quality": "ultra",
        "global_illumination_quality": "ultra",
    },
}

RT_OPTIONS = [
    ("off_min", "RT Off / Mínimo (Máx FPS)", "RT Off / Minimal (Max FPS)"),
    ("balanced", "RT Otimizado (GI Padrão, Sombras Móveis Off)", "RT Balanced (Default GI, Moving Off)"),
    ("console_default", "RT Padrão do Console", "Console Default RT"),
    ("full_ultra", "RT Completo / Ultra (SX & SS)", "RT Full / Ultra (SX & SS)"),
    ("custom", "Personalizado (definido no F10)", "Custom (set in F10)"),
]

UPSCALER_MODE_VALUES = (
    "default",
    "native",
    "ultra quality",
    "quality",
    "balanced",
    "performance",
    "ultra performance",
)

FG_VALUES = ("default", "off", "2x", "3x", "4x")

STRINGS = {
    "pt": {
        "title": f"LARP {ROOT.name} | Launcher & Pré-Compilador",
        "subtitle": "Edição Pessoal Otimizada • Compatível com Stock v1.2.4 e v1.2.4.1 • Sem suporte externo",
        "lang_btn": "English",
        "sec_env": "1. Ambiente, Pasta do Jogo & Driver NVIDIA",
        "browse": "Selecionar pasta...",
        "fix_nv": "Corrigir Limite 4 GB + Heap (Admin)",
        "install_b3": "Instalar blake3 (pip)",
        "sec_pre": "2. Pré-Compilador Offline de Shaders & PSOs (10 Fases)",
        "btn_all": "Pré-Compilar Tudo (10 Fases)",
        "btn_unseen": "Só Áreas Inéditas (Fases 8–10)",
        "btn_prog": "Abrir Janela Detalhada",
        "sec_play": "3. Jogar & Configurações (settings.ini + options.ini)",
        "res_lbl": "Resolução (próximo início):",
        "rt_lbl": "Ray Tracing (SX & SS):",
        "rt_note": "Obs: DXR 1.1 GI base fica ativo para evitar interiores escuros; presets ajustam sombras RT, BVH e GI.",
        "upsc_lbl": "Upscaler:",
        "fg_lbl": "Frame Gen:",
        "fps_lbl": "FPS:",
        "btn_sx": "Jogar — Xbox Series X",
        "btn_ss": "Jogar — Xbox Series S",
        "btn_logs": "Abrir Logs",
        "sec_save": "4. Saves & Configurações",
        "btn_sm": "Gerenciador de Saves",
        "btn_bak": "Backup Rápido",
        "btn_port": "Exportar .zip Portátil",
        "btn_imp": "Importar .zip / Restaurar",
        "game_ok": "Jogo OK: {dir} (shaders.rpf encontrado)",
        "game_bad": "Pasta do jogo não configurada ou sem game_scarlett_master.exe / shaders.rpf",
        "b3_ok": "Python blake3: OK",
        "b3_miss": "Python blake3: AUSENTE (clique para instalar)",
        "nv_checking": "Driver NVIDIA: verificando...",
        "nv_ok": "NVIDIA: Heap 2048 MiB OK | Shader Cache: Ilimitado",
        "nv_ok_stock": "NVIDIA: Heap 2048 MiB OK | Em build stock, deixe Cache Ilimitado no Painel NVIDIA",
        "nv_warn": "NVIDIA ATENÇÃO: Cache global ainda em 4 GB (ou Heap < 2 GB) — clique em Corrigir!",
        "nv_busy": "NVIDIA: GPU/CPU ocupada compilando (verificando novamente...)",
        "nv_none": "NVIDIA nv-profile indisponível ou sem GPU NVIDIA",
        "pre_idle": "Pronto (ocioso)",
        "pre_run": "Compilação em andamento: Fase {idx}/{tot} ({pct:.1f}%)",
        "pre_done": "Pré-compilação concluída! Cache selado ({manifest}).",
        "cache_line": "Cache: {blobs:,} blobs | {dxil:,} DXIL | {manifest}",
        "man_ok": "warm-manifest OK",
        "man_no": "sem warm-manifest ainda",
        "busy_warn": "Uma compilação ou jogo já está rodando. Aguarde concluir antes de iniciar esta ação.",
        "in_game_warn": "Feche o jogo (larp.exe) antes de editar settings.ini, senão o menu F10 pode sobrescrever.",
        "ss_dlaa_warn": "Series S não suporta Upscaler = 'native' (1080p DLAA trava no boot). Deseja mudar automaticamente para 'quality'?",
    },
    "en": {
        "title": f"LARP {ROOT.name} | Launcher & Precompiler",
        "subtitle": "Personal Optimized Edition • Works with Stock v1.2.4 & v1.2.4.1 • No external support",
        "lang_btn": "Português",
        "sec_env": "1. Environment, Game Folder & NVIDIA Driver",
        "browse": "Browse...",
        "fix_nv": "Fix 4 GB Cap + 2 GB Heap (Admin)",
        "install_b3": "Install blake3 (pip)",
        "sec_pre": "2. Offline Shader & PSO Precompiler (10 Phases)",
        "btn_all": "Precompile All (10 Phases)",
        "btn_unseen": "Unseen Areas Only (Phases 8–10)",
        "btn_prog": "Open Detailed Progress Window",
        "sec_play": "3. Play & Graphics (settings.ini + options.ini)",
        "res_lbl": "Resolution (next launch):",
        "rt_lbl": "Ray Tracing (SX & SS):",
        "rt_note": "Note: Core DXR 1.1 GI stays active to prevent dark interiors; presets scale RT shadows, BVH & GI.",
        "upsc_lbl": "Upscaler:",
        "fg_lbl": "Frame Gen:",
        "fps_lbl": "FPS:",
        "btn_sx": "Play — Xbox Series X",
        "btn_ss": "Play — Xbox Series S",
        "btn_logs": "Open Logs",
        "sec_save": "4. Saves & Settings",
        "btn_sm": "Open Save Manager",
        "btn_bak": "Quick Backup",
        "btn_port": "Export Portable .zip",
        "btn_imp": "Import .zip / Restore",
        "game_ok": "Game OK: {dir} (shaders.rpf found)",
        "game_bad": "Game folder not configured or missing game_scarlett_master.exe / shaders.rpf",
        "b3_ok": "Python blake3: OK",
        "b3_miss": "Python blake3: MISSING (click to install)",
        "nv_checking": "NVIDIA driver: checking...",
        "nv_ok": "NVIDIA: 2048 MiB Heap OK | Global Shader Cache: Unlimited",
        "nv_ok_stock": "NVIDIA: 2048 MiB Heap OK | On stock LARP, set Unlimited Cache in NVIDIA Control Panel",
        "nv_warn": "NVIDIA WARNING: Global Shader Cache still capped at 4 GB (or Heap < 2 GB) — click Fix!",
        "nv_busy": "NVIDIA: GPU/CPU busy compiling (auto-retrying check...)",
        "nv_none": "NVIDIA nv-profile unavailable or non-NVIDIA GPU",
        "pre_idle": "Ready (idle)",
        "pre_run": "Compiling now: Phase {idx}/{tot} ({pct:.1f}%)",
        "pre_done": "Precompilation finished! Cache ready ({manifest}).",
        "cache_line": "Cache: {blobs:,} blobs | {dxil:,} DXIL | {manifest}",
        "man_ok": "warm-manifest OK",
        "man_no": "no warm-manifest yet",
        "busy_warn": "A compilation or game session is already running. Wait for it to finish first.",
        "in_game_warn": "Close the game (larp.exe) before editing settings.ini so the F10 menu won't overwrite changes.",
        "ss_dlaa_warn": "Series S crashes at startup with Upscaler = 'native' (1080p DLAA). Switch automatically to 'quality'?",
    },
}


def count_blobs_quick() -> int:
    if not PIPELINES_DIR.is_dir():
        return 0
    best = 0
    for d in PIPELINES_DIR.iterdir():
        if d.is_dir() and d.name.startswith("blobs-") and d.name.endswith("-plain"):
            total = 0
            try:
                with os.scandir(d) as top:
                    for sub in top:
                        if sub.is_dir() and len(sub.name) == 2:
                            with os.scandir(sub.path) as files:
                                total += sum(1 for f in files if f.is_file() and not f.name.endswith(".tmp"))
            except OSError:
                pass
            best = max(best, total)
    return best


def count_dxils_quick() -> int:
    if not SHADERS_DIR.is_dir():
        return 0
    total = 0
    try:
        with os.scandir(SHADERS_DIR) as top:
            for sub in top:
                if sub.is_dir() and len(sub.name) == 2:
                    with os.scandir(sub.path) as files:
                        total += sum(1 for f in files if f.is_file() and not f.name.endswith(".tmp"))
    except OSError:
        pass
    return total


def has_warm_manifest() -> bool:
    if not PIPELINES_DIR.is_dir():
        return False
    for d in PIPELINES_DIR.iterdir():
        if d.is_dir() and d.name.startswith("blobs-") and (d / "warm-manifest-v1.bin").is_file():
            return True
    return False


def has_blake3() -> bool:
    if TOOLS_DEPS.is_dir() and str(TOOLS_DEPS) not in sys.path:
        sys.path.insert(0, str(TOOLS_DEPS))
    try:
        import blake3  # noqa: F401
        return True
    except ImportError:
        return False


def read_fps_cap() -> str:
    if not OPTIONS_INI.is_file():
        return "60"
    for line in OPTIONS_INI.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = re.sub(r"[;#].*$", "", line).strip()
        if "=" in t:
            k, v = [x.strip().lower() for x in t.split("=", 1)]
            if k == "frame_rate" and v in ("30", "40", "60"):
                return v
    return "60"


def write_fps_cap(val: str) -> None:
    if not OPTIONS_INI.is_file():
        OPTIONS_INI.write_text(f"frame_rate = {val}\nstream_budget = default\n", encoding="utf-8")
        return
    lines = OPTIONS_INI.read_text(encoding="utf-8", errors="ignore").splitlines()
    out = []
    replaced = False
    for line in lines:
        if re.match(r"^\s*frame_rate\s*=", line, re.I):
            out.append(f"frame_rate = {val}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"frame_rate = {val}")
    tmp = OPTIONS_INI.with_suffix(".ini.tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, OPTIONS_INI)


def read_settings_ini(path: Path = SETTINGS_INI) -> dict[str, str]:
    values: dict[str, str] = {}
    if not path.is_file():
        return values
    for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = re.sub(r"[;#].*$", "", line).strip()
        if not t or t.startswith("[") or "=" not in t:
            continue
        k, v = [x.strip().lower() for x in t.split("=", 1)]
        if k:
            values[k] = v
    return values


def write_settings_ini_keys(updates: dict[str, str], path: Path = SETTINGS_INI) -> None:
    """Update settings.ini keys in-place atomically while preserving comments & sections."""
    path.parent.mkdir(parents=True, exist_ok=True)
    picture_keys = {"resolution", "upscaler_mode", "frame_generation", "upscaler", "frame_rate"}
    if not path.is_file():
        lines = ["[picture]"]
        for k, v in updates.items():
            if k in picture_keys:
                lines.append(f"{k} = {v}")
        lines += ["", "[untested]"]
        for k, v in updates.items():
            if k not in picture_keys:
                lines.append(f"{k} = {v}")
        tmp = path.with_suffix(".ini.tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, path)
        return

    raw_lines = path.read_text(encoding="utf-8", errors="ignore").splitlines()
    remaining = {k.lower(): v for k, v in updates.items()}
    out: list[str] = []
    for line in raw_lines:
        m = re.match(r"^(\s*)([A-Za-z0-9_]+)\s*=\s*.*$", line)
        if m and not line.lstrip().startswith((";", "#", "[")):
            key = m.group(2).lower()
            if key in remaining:
                out.append(f"{m.group(1)}{m.group(2)} = {remaining.pop(key)}")
                continue
        out.append(line)

    if remaining:
        pic_adds = [(k, v) for k, v in remaining.items() if k in picture_keys]
        unt_adds = [(k, v) for k, v in remaining.items() if k not in picture_keys]
        for sec, adds in (("[picture]", pic_adds), ("[untested]", unt_adds)):
            if not adds:
                continue
            inserted = False
            for idx, ln in enumerate(out):
                if ln.strip().lower() == sec:
                    ins_lines = [f"{k} = {v}" for k, v in adds]
                    out[idx + 1 : idx + 1] = ins_lines
                    inserted = True
                    break
            if not inserted:
                out += ["", sec] + [f"{k} = {v}" for k, v in adds]

    tmp = path.with_suffix(".ini.tmp")
    tmp.write_text("\n".join(out) + "\n", encoding="utf-8")
    os.replace(tmp, path)


def detect_rt_preset(cfg: dict[str, str]) -> str:
    cur = {k: cfg.get(k, "default").lower() for k in RT_KEYS}
    for pid, preset_map in RT_PRESETS.items():
        if all(cur[k] == v for k, v in preset_map.items()):
            return pid
    return "custom"


def read_progress_safe() -> tuple[dict | None, float | None]:
    if not PROGRESS_JSON.is_file():
        return None, None
    try:
        st = PROGRESS_JSON.stat()
        info = json.loads(PROGRESS_JSON.read_text(encoding="utf-8"))
        return info, st.st_mtime
    except Exception:
        return None, None


class LauncherApp:
    def __init__(self, root_win: tk.Tk) -> None:
        self.win = root_win
        self.lang = "pt"
        self._closing = False
        self._nv_recheck = threading.Event()
        self._bg_lock = threading.Lock()
        self._bg = {
            "comp": False,
            "game": False,
            "blobs": 0,
            "dxils": 0,
            "manifest": False,
            "nv_state": "checking",
        }
        self._last_nv_drawn = ""
        self._res_labels: dict[str, str] = {}
        self._rt_labels: dict[str, str] = {}

        self.win.geometry("780x740")
        self.win.minsize(720, 680)
        self.win.configure(bg="#14171d")
        self.win.resizable(True, True)
        self.win.protocol("WM_DELETE_WINDOW", self.on_close)

        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Launch.Horizontal.TProgressbar",
            background="#58d8b0",
            troughcolor="#262b34",
            borderwidth=0,
            thickness=14,
        )

        # Header
        hdr = tk.Frame(self.win, bg="#1b2029", pady=10, padx=16)
        hdr.pack(fill="x")
        left = tk.Frame(hdr, bg="#1b2029")
        left.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(left, bg="#1b2029", fg="#ffffff", font=("Segoe UI", 14, "bold"), anchor="w")
        self.lbl_title.pack(fill="x")
        self.lbl_sub = tk.Label(left, bg="#1b2029", fg="#8b949e", font=("Segoe UI", 9), anchor="w")
        self.lbl_sub.pack(fill="x")
        self.btn_lang = tk.Button(
            hdr, bg="#2b3240", fg="#e6edf3", relief="flat", padx=10, pady=4,
            font=("Segoe UI", 9, "bold"), command=self.toggle_lang,
        )
        self.btn_lang.pack(side="right")

        body = tk.Frame(self.win, bg="#14171d", padx=16, pady=8)
        body.pack(fill="both", expand=True)

        # 1. Env & NVIDIA
        self.f_env = self.make_section(body)
        r1 = tk.Frame(self.f_env, bg="#1b2029")
        r1.pack(fill="x", pady=2)
        self.lbl_game = tk.Label(r1, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_game.pack(side="left", fill="x", expand=True)
        self.btn_browse = self.make_btn(r1, "#2b3240", self.choose_game_dir)
        self.btn_browse.pack(side="right", padx=(8, 0))

        r2 = tk.Frame(self.f_env, bg="#1b2029")
        r2.pack(fill="x", pady=2)
        self.lbl_nv = tk.Label(r2, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_nv.pack(side="left", fill="x", expand=True)
        self.btn_nv_recheck = self.make_btn(r2, "#2b3240", self.trigger_nv_recheck, text="↻")
        self.btn_nv_recheck.pack(side="right", padx=(6, 0))
        self.btn_nv = self.make_btn(r2, "#9a6700", self.fix_nvidia_admin)
        self.btn_nv.pack(side="right", padx=(8, 0))

        r3 = tk.Frame(self.f_env, bg="#1b2029")
        r3.pack(fill="x", pady=2)
        self.lbl_b3 = tk.Label(r3, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_b3.pack(side="left", fill="x", expand=True)
        self.btn_b3 = self.make_btn(r3, "#2b3240", self.install_blake3)
        self.btn_b3.pack(side="right", padx=(8, 0))

        # 2. Precompiler
        self.f_pre = self.make_section(body)
        self.lbl_pre_status = tk.Label(self.f_pre, bg="#1b2029", fg="#ffffff", font=("Segoe UI", 10, "bold"), anchor="w")
        self.lbl_pre_status.pack(fill="x", pady=(0, 4))
        self.bar_pre = ttk.Progressbar(self.f_pre, style="Launch.Horizontal.TProgressbar", maximum=100, value=0)
        self.bar_pre.pack(fill="x", pady=(0, 6))
        self.lbl_cache = tk.Label(self.f_pre, bg="#1b2029", fg="#58d8b0", font=("Segoe UI", 9, "bold"), anchor="w")
        self.lbl_cache.pack(fill="x", pady=(0, 6))

        pr_btns = tk.Frame(self.f_pre, bg="#1b2029")
        pr_btns.pack(fill="x")
        self.btn_all = self.make_btn(pr_btns, "#1f6feb", lambda: self.run_cmd_file("Compile-All-1241.cmd"))
        self.btn_all.pack(side="left", padx=(0, 8))
        self.btn_unseen = self.make_btn(pr_btns, "#2b3240", lambda: self.run_cmd_file("Compile-Unseen.cmd"))
        self.btn_unseen.pack(side="left", padx=(0, 8))
        self.btn_prog = self.make_btn(pr_btns, "#2b3240", self.open_progress_window)
        self.btn_prog.pack(side="left")

        # 3. Play, Resolution, Ray Tracing, Upscaler, FG & FPS
        self.f_play = self.make_section(body)
        cfg = read_settings_ini()

        # Row A: Resolution + Ray Tracing
        cfg_row1 = tk.Frame(self.f_play, bg="#1b2029")
        cfg_row1.pack(fill="x", pady=(0, 4))
        self.lbl_res = tk.Label(cfg_row1, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_res.pack(side="left", padx=(0, 6))
        self.res_var = tk.StringVar()
        self.res_combo = ttk.Combobox(cfg_row1, textvariable=self.res_var, width=28, state="readonly")
        self.res_combo.pack(side="left", padx=(0, 12))
        self.res_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_res_change())

        self.lbl_rt = tk.Label(cfg_row1, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_rt.pack(side="left", padx=(0, 6))
        self.rt_var = tk.StringVar()
        self.rt_combo = ttk.Combobox(cfg_row1, textvariable=self.rt_var, width=32, state="readonly")
        self.rt_combo.pack(side="left")
        self.rt_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_rt_change())

        self.lbl_rt_note = tk.Label(self.f_play, bg="#1b2029", fg="#8b949e", font=("Segoe UI", 8), anchor="w")
        self.lbl_rt_note.pack(fill="x", pady=(0, 6))

        # Row B: Upscaler, FG, FPS
        cfg_row2 = tk.Frame(self.f_play, bg="#1b2029")
        cfg_row2.pack(fill="x", pady=(0, 8))
        self.lbl_upsc = tk.Label(cfg_row2, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_upsc.pack(side="left", padx=(0, 6))
        u_cur = cfg.get("upscaler_mode", "default")
        u_vals = UPSCALER_MODE_VALUES if u_cur in UPSCALER_MODE_VALUES else (UPSCALER_MODE_VALUES + (u_cur,))
        self.upsc_var = tk.StringVar(value=u_cur)
        self.upsc_combo = ttk.Combobox(cfg_row2, textvariable=self.upsc_var, values=u_vals, width=16, state="readonly")
        self.upsc_combo.pack(side="left", padx=(0, 12))
        self.upsc_combo.bind("<<ComboboxSelected>>", lambda _e: self.save_setting_pair("upscaler_mode", self.upsc_var.get()))

        self.lbl_fg = tk.Label(cfg_row2, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_fg.pack(side="left", padx=(0, 6))
        fg_cur = cfg.get("frame_generation", "default")
        fg_vals = FG_VALUES if fg_cur in FG_VALUES else (FG_VALUES + (fg_cur,))
        self.fg_var = tk.StringVar(value=fg_cur)
        self.fg_combo = ttk.Combobox(cfg_row2, textvariable=self.fg_var, values=fg_vals, width=8, state="readonly")
        self.fg_combo.pack(side="left", padx=(0, 12))
        self.fg_combo.bind("<<ComboboxSelected>>", lambda _e: self.save_setting_pair("frame_generation", self.fg_var.get()))

        self.lbl_fps = tk.Label(cfg_row2, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_fps.pack(side="left", padx=(0, 6))
        self.fps_var = tk.StringVar(value=read_fps_cap())
        fps_menu = ttk.Combobox(cfg_row2, textvariable=self.fps_var, values=("30", "40", "60"), width=4, state="readonly")
        fps_menu.pack(side="left")
        fps_menu.bind("<<ComboboxSelected>>", lambda _e: write_fps_cap(self.fps_var.get()))

        # Row C: Launch buttons
        pl_row = tk.Frame(self.f_play, bg="#1b2029")
        pl_row.pack(fill="x")
        self.btn_sx = self.make_btn(pl_row, "#238636", lambda: self.launch_game(False))
        self.btn_sx.pack(side="left", padx=(0, 8))
        self.btn_ss = self.make_btn(pl_row, "#2ea043", lambda: self.launch_game(True))
        self.btn_ss.pack(side="left", padx=(0, 8))
        self.btn_logs = self.make_btn(pl_row, "#2b3240", self.open_logs)
        self.btn_logs.pack(side="right")

        # 4. Save Manager
        self.f_save = self.make_section(body)
        sv_row = tk.Frame(self.f_save, bg="#1b2029")
        sv_row.pack(fill="x")
        self.btn_sm = self.make_btn(sv_row, "#2b3240", lambda: self.run_cmd_file("Manage-Saves.cmd", allow_while_compile=True))
        self.btn_sm.pack(side="left", padx=(0, 8))
        self.btn_bak = self.make_btn(sv_row, "#2b3240", lambda: self.run_save_action("backup", label="launcher"))
        self.btn_bak.pack(side="left", padx=(0, 8))
        self.btn_port = self.make_btn(sv_row, "#2b3240", self.export_portable_zip)
        self.btn_port.pack(side="left", padx=(0, 8))
        self.btn_imp = self.make_btn(sv_row, "#2b3240", self.import_portable_zip)
        self.btn_imp.pack(side="left")

        self._cur_res_code = cfg.get("resolution", "default")
        if self._cur_res_code not in {r[0] for r in RES_OPTIONS}:
            self._cur_res_code = "default"
        self._cur_rt_code = detect_rt_preset(cfg)

        self.apply_texts()
        threading.Thread(target=self._bg_worker_loop, daemon=True).start()
        self.win.after(150, self.poll_status)

    def on_close(self) -> None:
        self._closing = True
        self._nv_recheck.set()
        self.win.destroy()

    def make_section(self, parent: tk.Widget) -> tk.LabelFrame:
        lf = tk.LabelFrame(
            parent, bg="#1b2029", fg="#9db4cc", font=("Segoe UI", 10, "bold"),
            bd=1, relief="groove", padx=12, pady=8,
        )
        lf.pack(fill="x", pady=5)
        return lf

    def make_btn(self, parent: tk.Widget, color: str, cmd, text: str = "") -> tk.Button:
        return tk.Button(
            parent, text=text, bg=color, fg="#ffffff", activebackground="#3b4354", activeforeground="#ffffff",
            relief="flat", padx=10, pady=5, font=("Segoe UI", 9, "bold"), cursor="hand2", command=cmd,
        )

    def t(self, key: str) -> str:
        return STRINGS[self.lang][key]

    def toggle_lang(self) -> None:
        self.lang = "en" if self.lang == "pt" else "pt"
        self.apply_texts()

    def _sync_combobox_translations(self) -> None:
        idx_l = 1 if self.lang == "pt" else 2
        res_labels = [row[idx_l] for row in RES_OPTIONS]
        self._res_labels = {row[0]: row[idx_l] for row in RES_OPTIONS}
        self._res_codes = {row[idx_l]: row[0] for row in RES_OPTIONS}
        self.res_combo.config(values=res_labels)
        self.res_var.set(self._res_labels.get(self._cur_res_code, res_labels[0]))

        rt_rows = [r for r in RT_OPTIONS if r[0] != "custom" or self._cur_rt_code == "custom"]
        rt_labels = [row[idx_l] for row in rt_rows]
        self._rt_labels = {row[0]: row[idx_l] for row in RT_OPTIONS}
        self._rt_codes = {row[idx_l]: row[0] for row in RT_OPTIONS}
        self.rt_combo.config(values=rt_labels)
        self.rt_var.set(self._rt_labels.get(self._cur_rt_code, rt_labels[0]))

    def apply_texts(self) -> None:
        self.win.title(self.t("title"))
        self.lbl_title.config(text=self.t("title"))
        self.lbl_sub.config(text=self.t("subtitle"))
        self.btn_lang.config(text=self.t("lang_btn"))
        self.f_env.config(text=self.t("sec_env"))
        self.btn_browse.config(text=self.t("browse"))
        self.btn_nv.config(text=self.t("fix_nv"))
        self.btn_b3.config(text=self.t("install_b3"))
        self.f_pre.config(text=self.t("sec_pre"))
        self.btn_all.config(text=self.t("btn_all"))
        self.btn_unseen.config(text=self.t("btn_unseen"))
        self.btn_prog.config(text=self.t("btn_prog"))
        self.f_play.config(text=self.t("sec_play"))
        self.lbl_res.config(text=self.t("res_lbl"))
        self.lbl_rt.config(text=self.t("rt_lbl"))
        self.lbl_rt_note.config(text=self.t("rt_note"))
        self.lbl_upsc.config(text=self.t("upsc_lbl"))
        self.lbl_fg.config(text=self.t("fg_lbl"))
        self.lbl_fps.config(text=self.t("fps_lbl"))
        self.btn_sx.config(text=self.t("btn_sx"))
        self.btn_ss.config(text=self.t("btn_ss"))
        self.btn_logs.config(text=self.t("btn_logs"))
        self.f_save.config(text=self.t("sec_save"))
        self.btn_sm.config(text=self.t("btn_sm"))
        self.btn_bak.config(text=self.t("btn_bak"))
        self.btn_port.config(text=self.t("btn_port"))
        self.btn_imp.config(text=self.t("btn_imp"))
        self._sync_combobox_translations()
        self._last_nv_drawn = ""
        self.refresh_env_labels()

    def _active_play_guard(self) -> bool:
        with self._bg_lock:
            comp = self._bg["comp"]
            game = self._bg["game"]
        if game and not comp:
            messagebox.showwarning(self.t("title"), self.t("in_game_warn"))
            return False
        return True

    def save_setting_pair(self, key: str, value: str) -> None:
        if not self._active_play_guard():
            return
        write_settings_ini_keys({key: value})

    def on_res_change(self) -> None:
        code = self._res_codes.get(self.res_var.get(), "default")
        if not self._active_play_guard():
            self.res_var.set(self._res_labels.get(self._cur_res_code, ""))
            return
        self._cur_res_code = code
        write_settings_ini_keys({"resolution": code})

    def on_rt_change(self) -> None:
        code = self._rt_codes.get(self.rt_var.get(), "balanced")
        if code == "custom" or code not in RT_PRESETS:
            return
        if not self._active_play_guard():
            self.rt_var.set(self._rt_labels.get(self._cur_rt_code, ""))
            return
        self._cur_rt_code = code
        write_settings_ini_keys(RT_PRESETS[code])

    def _run_nv_profile_once(self) -> str:
        if not LARP_EXE.is_file():
            return "none"
        try:
            out = subprocess.check_output(
                [str(LARP_EXE), "nv-profile"],
                stderr=subprocess.STDOUT,
                text=True,
                creationflags=subprocess.CREATE_NO_WINDOW,
                timeout=25,
            )
            has_heap = "2048 MiB" in out
            if "0x00AC8497" in out:
                if has_heap and ("Unlimited" in out or "0xFFFFFFFF" in out):
                    return "ok"
                return "warn"
            # Stock LARP binary (no 0x00AC8497 check in nv-profile)
            return "ok_stock" if has_heap else "warn"
        except subprocess.TimeoutExpired:
            return "busy"
        except Exception:
            return "none"

    def _bg_worker_loop(self) -> None:
        """Background daemon performing all process checks, NvAPI calls, and cache counts."""
        last_nv_check = 0.0
        last_cache_scan = 0.0
        nv_state = "checking"

        while not self._closing:
            now = time.monotonic()
            info, mtime = read_progress_safe()
            comp, game = compiler_or_game_running_fast(info, mtime)

            # Check NVIDIA profile on startup, manual refresh, or every 10s while busy
            if (
                self._nv_recheck.is_set()
                or last_nv_check == 0.0
                or (nv_state == "busy" and (now - last_nv_check) >= 10.0)
            ):
                self._nv_recheck.clear()
                nv_state = self._run_nv_profile_once()
                last_nv_check = time.monotonic()

            # Read cache counts cheaply from progress.json during compilation, else scan every 15s
            blobs = None
            dxils = None
            manifest = has_warm_manifest()
            if comp and info is not None:
                b_val = info.get("blobs_total")
                d_val = info.get("shaders_dxil")
                if isinstance(b_val, int) and isinstance(d_val, int):
                    blobs, dxils = b_val, d_val
            if blobs is None and (last_cache_scan == 0.0 or (now - last_cache_scan) >= 15.0):
                blobs = count_blobs_quick()
                dxils = count_dxils_quick()
                last_cache_scan = time.monotonic()

            with self._bg_lock:
                self._bg["comp"] = comp
                self._bg["game"] = game
                self._bg["manifest"] = manifest
                self._bg["nv_state"] = nv_state
                if blobs is not None and dxils is not None:
                    self._bg["blobs"] = blobs
                    self._bg["dxils"] = dxils

            self._nv_recheck.wait(timeout=1.5)

    def trigger_nv_recheck(self) -> None:
        with self._bg_lock:
            self._bg["nv_state"] = "checking"
        self._nv_recheck.set()
        self.refresh_env_labels()

    def refresh_env_labels(self) -> None:
        gdir = GAME_DIR_TXT.read_text(encoding="utf-8-sig").splitlines()[0].strip() if GAME_DIR_TXT.is_file() else ""
        gp = Path(gdir) if gdir else None
        if gp and (gp / "game_scarlett_master.exe").is_file() and (gp / "shaders.rpf").is_file():
            self.lbl_game.config(text=self.t("game_ok").format(dir=gdir), fg="#7ee787")
        else:
            self.lbl_game.config(text=self.t("game_bad"), fg="#f85149")

        if has_blake3():
            self.lbl_b3.config(text=self.t("b3_ok"), fg="#7ee787")
        else:
            self.lbl_b3.config(text=self.t("b3_miss"), fg="#f0883e")

        with self._bg_lock:
            nv_state = self._bg["nv_state"]
        self._draw_nv_label(nv_state)

    def _draw_nv_label(self, nv_state: str) -> None:
        if nv_state == self._last_nv_drawn:
            return
        self._last_nv_drawn = nv_state
        if nv_state in ("ok", "ok_stock"):
            self.lbl_nv.config(text=self.t("nv_ok" if nv_state == "ok" else "nv_ok_stock"), fg="#7ee787")
        elif nv_state == "warn":
            self.lbl_nv.config(text=self.t("nv_warn"), fg="#f0883e")
        elif nv_state == "busy":
            self.lbl_nv.config(text=self.t("nv_busy"), fg="#d29922")
        elif nv_state == "none":
            self.lbl_nv.config(text=self.t("nv_none"), fg="#8b949e")
        else:
            self.lbl_nv.config(text=self.t("nv_checking"), fg="#9db4cc")

    def choose_game_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Select GTA VI dump folder (with game_scarlett_master.exe)")
        if not chosen:
            return
        GAME_DIR_TXT.write_text(chosen + "\n", encoding="ascii")
        self.refresh_env_labels()

    def find_file(self, *rel_candidates: tuple[str, ...]) -> Path | None:
        for parts in rel_candidates:
            p = ROOT.joinpath(*parts)
            if p.is_file():
                return p
        return None

    def fix_nvidia_admin(self) -> None:
        cmd = self.find_file(
            ("Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd",),
            ("tools", "launcher", "Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd"),
        )
        if cmd:
            subprocess.Popen(["cmd", "/c", "start", "", str(cmd)], cwd=ROOT)
            self.win.after(4000, self.trigger_nv_recheck)

    def install_blake3(self) -> None:
        subprocess.Popen(["cmd", "/k", sys.executable, "-m", "pip", "install", "blake3"], cwd=ROOT)

    def run_cmd_file(self, name: str, allow_while_compile: bool = False) -> None:
        if not allow_while_compile:
            info, mtime = read_progress_safe()
            comp, game = compiler_or_game_running_fast(info, mtime)
            if comp or game:
                messagebox.showwarning(self.t("title"), self.t("busy_warn"))
                return
        p = self.find_file((name,), ("tools", "launcher", name), ("tools", "save-manager", name))
        if p:
            subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=p.parent)

    def launch_game(self, series_s: bool) -> None:
        info, mtime = read_progress_safe()
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title"), self.t("busy_warn"))
            return
        if series_s and self.upsc_var.get().lower() == "native":
            if messagebox.askyesno(self.t("title"), self.t("ss_dlaa_warn")):
                self.upsc_var.set("quality")
                write_settings_ini_keys({"upscaler_mode": "quality"})
            else:
                return
        cmd_name = "series-s.cmd" if series_s else "series-x.cmd"
        p = ROOT / cmd_name
        if p.is_file():
            subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=ROOT)

    def open_progress_window(self) -> None:
        prog = self.find_file(("show_v123_progress.py",), ("tools", "pso-precompiler", "show_v123_progress.py"))
        if prog:
            pyw = Path(sys.executable).with_name("pythonw.exe")
            runner = str(pyw if pyw.is_file() else sys.executable)
            subprocess.Popen([runner, str(prog)], cwd=ROOT)

    def open_logs(self) -> None:
        logs = ROOT / "logs"
        logs.mkdir(exist_ok=True)
        os.startfile(str(logs))

    def _find_save_ps1(self) -> Path | None:
        return self.find_file(
            ("tools", "save-manager", "manage_saves.ps1"),
            ("manage_saves.ps1",),
        )

    def run_save_action(self, action: str, label: str = "", extra_args: list[str] | None = None) -> None:
        ps1 = self._find_save_ps1()
        if not ps1:
            return
        args = [
            "powershell", "-NoProfile", "-ExecutionPolicy", "Bypass",
            "-File", str(ps1), "-LarpRoot", str(ROOT), "-Action", action,
        ]
        if label:
            args += ["-Label", label]
        if extra_args:
            args += extra_args
        try:
            out = subprocess.check_output(args, stderr=subprocess.STDOUT, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
            messagebox.showinfo(self.t("title"), out.strip()[-700:])
        except subprocess.CalledProcessError as exc:
            messagebox.showerror(self.t("title"), (exc.output or str(exc)).strip()[-700:])

    def export_portable_zip(self) -> None:
        backups = ROOT / "backups"
        backups.mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = filedialog.asksaveasfilename(
            title=self.t("btn_port"),
            initialdir=str(backups),
            initialfile=f"portable-gtavi-save-config-{stamp}.zip",
            defaultextension=".zip",
            filetypes=[("ZIP archive", "*.zip")],
        )
        if not target:
            return
        self.run_save_action("export-portable", extra_args=["-OutZip", target])

    def import_portable_zip(self) -> None:
        info, mtime = read_progress_safe()
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title"), self.t("busy_warn"))
            return
        backups = ROOT / "backups"
        initial = str(backups if backups.is_dir() else ROOT)
        chosen = filedialog.askopenfilename(
            title=self.t("btn_imp"),
            initialdir=initial,
            filetypes=[("ZIP Backup / Portable", "*.zip"), ("All files", "*.*")],
        )
        if not chosen:
            return
        self.run_save_action("import-portable", extra_args=["-Zip", chosen])
        cfg = read_settings_ini()
        self._cur_res_code = cfg.get("resolution", "default")
        self._cur_rt_code = detect_rt_preset(cfg)
        self.upsc_var.set(cfg.get("upscaler_mode", "default"))
        self.fg_var.set(cfg.get("frame_generation", "default"))
        self.fps_var.set(read_fps_cap())
        self._sync_combobox_translations()

    def poll_status(self) -> None:
        """Pure UI-thread update (< 1 ms): zero subprocesses, zero directory scans."""
        if self._closing:
            return
        with self._bg_lock:
            comp_running = self._bg["comp"]
            game_running = self._bg["game"]
            blobs = self._bg["blobs"]
            dxils = self._bg["dxils"]
            manifest = self._bg["manifest"]
            nv_state = self._bg["nv_state"]

        self._draw_nv_label(nv_state)
        man = self.t("man_ok") if manifest else self.t("man_no")
        self.lbl_cache.config(text=self.t("cache_line").format(blobs=blobs, dxil=dxils, manifest=man))

        info, _ = read_progress_safe()
        if info is not None:
            try:
                ph = info.get("phase", "")
                tot = max(1, int(info.get("total", 1)))
                done = int(info.get("done", 0))
                p_idx = int(info.get("phase_index", 0))
                p_tot = int(info.get("phase_total", 10))
                q_tot = int(info.get("batch_queued") or 0)
                rem = info.get("batch_remaining")
                b_start = int(info.get("batch_start", 0))
                b_end = int(info.get("batch_end", 0))
                b_span = max(0, b_end - b_start)
                if q_tot > 0 and rem is not None and 0 <= int(rem) <= q_tot and b_span > 0:
                    done_eff = done + int(b_span * (q_tot - int(rem)) / q_tot)
                else:
                    done_eff = done
                pct = min(100.0, 100.0 * done_eff / tot)
                if ph == "Concluida":
                    self.bar_pre.config(value=100)
                    self.lbl_pre_status.config(text=self.t("pre_done").format(manifest=man), fg="#7ee787")
                elif comp_running or ph == "Compilando":
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=self.t("pre_run").format(idx=p_idx, tot=p_tot, pct=pct), fg="#58d8b0")
                else:
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=f"{self.t('pre_idle')} ({pct:.1f}%)", fg="#e6edf3")
            except Exception:
                self.lbl_pre_status.config(text=self.t("pre_idle"), fg="#e6edf3")
        else:
            self.lbl_pre_status.config(text=self.t("pre_idle"), fg="#e6edf3")

        play_state = "disabled" if (comp_running or game_running) else "normal"
        self.btn_sx.config(state=play_state)
        self.btn_ss.config(state=play_state)
        self.win.after(1500, self.poll_status)


def main() -> int:
    win = tk.Tk()
    LauncherApp(win)
    win.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
