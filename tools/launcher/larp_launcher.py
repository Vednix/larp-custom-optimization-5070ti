"""Unified dark-mode GUI launcher, precompiler controller & log console for LARP.

Supports both official Stock LARP (v1.2.4 / v1.2.3) and Custom v1.2.4.1 builds:
- Extensible i18n (locales/*.json) + OS locale auto-detection + English fallback
- Non-blocking Win32 process detection (Toolhelp32) + background status worker
- RAM-aware batch sizing, cooperative Pause/Resume, Start Over, Verify & Repair
- Resolution, Ray Tracing presets (Series X & S), Upscaler, Frame Gen & FPS cap
- Headless game launch with integrated live Console / Log viewer & Save Manager
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import hashlib
import json
import locale
import msvcrt
import os
import queue
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
import urllib.request
import zipfile
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk


def enable_dpi_awareness() -> None:
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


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
CHECKPOINT_JSON = EVIDENCE / "checkpoint.json"
PREFS_JSON = EVIDENCE / "launcher_prefs.json"
WORKER_LOCK = EVIDENCE / "worker.lock"
STOP_REQ = EVIDENCE / "stop.request"
COMPILER_LOG = EVIDENCE / "compiler.log"
PLAY_LOG = ROOT / "logs" / "play.log"
CRASHES_LOG = ROOT / "data" / "7952987A" / "crashes.log"
CACHE_DIR = ROOT / "cache"
PIPELINES_DIR = CACHE_DIR / "pipelines"
SHADERS_DIR = CACHE_DIR / "shaders"
LARP_EXE = ROOT / "bin" / "larp.exe"
LAUNCH_PS1 = ROOT / "bin" / "launch.ps1"
OPTIONS_INI = ROOT / "options.ini"
GAME_DIR_TXT = ROOT / "game-dir.txt"
SETTINGS_INI = ROOT / "data" / "7952987A" / "settings.ini"

# Guaranteed English fallback (kept 100% in parity with tools/launcher/locales/en.json)
DEFAULT_EN: dict[str, str] = {
    "title": "LARP {root} | Launcher & Precompiler",
    "subtitle": "Personal Optimized Edition • Stock v1.2.4–v1.2.6 & Custom Builds • No external support",
    "ram_badge": "{ram:.0f} GB RAM",
    "session_idle": "{build} • Idle",
    "session_running": "▶ RUNNING: {console} ({build})",
    "lang_lbl": "Language:",
    "auto_lang": "Auto (System: {name})",
    "faq_btn": "? FAQ",
    "faq_title": "Help & Technical Q&A — LARP Launcher",
    "faq_body": (
        "1. What is BLAKE3 and why do I need it?\n"
        "   • LARP names every shader ID, pipeline key, and .blob cache header (VICBLOB1) using BLAKE3 cryptographic hashes.\n"
        "   • Python's stdlib lacks BLAKE3, so the precompiler uses the `blake3` package to map shaders from shaders.rpf, predict PSOs, and verify every .blob on disk.\n\n"
        "2. Why Batch Size depends on RAM (and how much time can larger batches save)?\n"
        "   • Stock LARP runs 8,192 PSOs per batch (~4.2 GB RAM) to avoid OOM on 16–32 GB PCs.\n"
        "   • Each batch transition checks blobs and restarts larp.exe (~2–4 s, < 2% of total time). Larger batches (32k–64k on 64 GB RAM) cut transitions cleanly, though actual CPU compilation speed still dominates shader-heavy phases.\n\n"
        "3. Verify Cache & Shaders vs Repair Missing vs Precompile All:\n"
        "   • Verify inspects all .dxil shaders, .blob headers, deleted blobs, and warm-manifest-v1.bin without recompiling.\n"
        "   • Repair Missing purges any corrupt files and re-runs the 10-phase check skipping all intact .blobs (~60k/s) so ONLY missing or deleted shaders/PSOs rebuild.\n\n"
        "4. Can I use this with Original (Stock) LARP v1.2.4 (including batching)?\n"
        "   • Yes! Official LARP already includes LARP_PRELOAD=1 and LARP_PIPELINE_CACHE_DIR, so isolated pattern-batch slicing works 100% on stock v1.2.4 without any code mods, and the precompiler auto-reads bin\\launch.ps1 to match stock's warm-manifest identity. Always precompile with the SAME larp.exe you play with, and set Shader Cache = Unlimited in NVIDIA Control Panel on stock.\n\n"
        "5. Ray Tracing Presets on Series X & Series S:\n"
        "   • Xbox Scarlett has no non-RT GI fallback (forcing DXR off makes interiors pitch black or crashes), so presets keep core DXR 1.1 GI active while scaling RT shadows, BVH, and GI quality.\n\n"
        "6. Quick Backup vs Export Portable .zip vs Import:\n"
        "   • Quick Backup saves a local snapshot in backups\\.\n"
        "   • Export Portable lets you choose any folder (USB/cloud) with LEIA-ME-PORTATIL.txt.\n"
        "   • Import .zip creates an auto-safety backup first and preserves the target PC's game-dir.txt.\n\n"
        "7. NVIDIA 4 GB Shader Cache Cap (#2512):\n"
        "   • Windows NVIDIA caps global D3DSCache at 4096 MB by default, evicting LARP's 85k–228k PSOs and forcing multi-second mid-game rebuilds. Use the Admin Fix button once."
    ),
    "sec_env": "1. Environment, Game Folder & NVIDIA Driver",
    "browse": "Browse...",
    "fix_nv": "Fix 4 GB Cap + 2 GB Heap (Admin)",
    "reapply_nv": "Reapply (Admin)",
    "install_b3": "Install blake3 (pip)",
    "game_ok": "● Game folder OK: {dir} (shaders.rpf ready)",
    "game_bad": "✖ Game folder missing or invalid (select folder with game_scarlett_master.exe + shaders.rpf)",
    "b3_ok": "● Python BLAKE3: OK — used to compute LARP shader IDs and verify .blob cache integrity",
    "b3_ok_32bit": "▲ Python 32-bit detected (BLAKE3 OK) — 64-bit Python recommended to avoid MemoryError",
    "b3_miss": "▲ Python BLAKE3: MISSING — required for shader IDs & .blob integrity checks (click to install)",
    "nv_checking": "⏳ NVIDIA driver: checking NvAPI profile...",
    "nv_ok": "● NVIDIA: 2048 MiB Heap OK | Global Shader Cache: Unlimited",
    "nv_ok_stock": "● NVIDIA: 2048 MiB Heap OK | Stock build: set Shader Cache = Unlimited in NVIDIA App/Control Panel",
    "nv_warn": "▲ NVIDIA WARNING: Global Cache capped at 4 GB (or Heap < 2 GB) — stutters likely; click Fix!",
    "nv_busy": "⏳ NVIDIA: GPU/CPU busy compiling (auto-retrying NvAPI check in 10s...)",
    "nv_none": "• NVIDIA nv-profile unavailable (non-NVIDIA GPU or missing bin\\larp.exe)",
    "sec_pre": "2. Offline Shader & PSO Precompiler (10 Phases) & Integrity",
    "batch_lbl": "Batch Size:",
    "batch_auto": "Auto (Recommended for {ram:.0f} GB RAM → {rec:,})",
    "batch_4k": "4,096 (Low RAM / 16 GB)",
    "batch_8k": "8,192 (Conservative Default)",
    "batch_16k": "16,384 (32 GB RAM)",
    "batch_32k": "32,768 (48+ GB RAM)",
    "batch_64k": "65,536 (64 GB RAM High Throughput)",
    "batch_max": "Max (1 Batch per Phase)",
    "btn_all": "Precompile All (10 Phases)",
    "btn_resume": "▶ Resume ({pct:.1f}%)",
    "btn_pause": "⏸ Pause",
    "btn_restart": "↺ Start Over...",
    "btn_unseen": "Unseen Only (8–10)",
    "btn_verify": "Verify Cache & Shaders",
    "btn_repair": "Repair Missing Only",
    "btn_prog": "Detailed Monitor",
    "pre_idle": "Ready (idle)",
    "pre_analyzing": "Analyzing catalogs & building queue ({phase})...",
    "pre_run": "Compiling: Phase {idx}/{tot} ({pct:.1f}%)",
    "pre_paused": "Paused at Phase {idx}/{tot} ({pct:.1f}%) — ready to resume",
    "pre_err": "Precompilation failed ({err}) — see Console / compiler.log",
    "pre_done": "Precompilation finished! Cache sealed ({manifest}).",
    "close_comp_title": "Precompilation Running in Background",
    "close_comp_msg": (
        "Precompilation is still active.\n\n"
        "• Yes: Close Launcher window & KEEP precompiling in the background\n"
        "• No: Pause compilation safely (preserving checkpoint) & close\n"
        "• Cancel: Stay in Launcher"
    ),
    "restart_msg": (
        "Choose how to start over:\n\n"
        "• Yes (Fast Reset): Reset Phase 1 progress while keeping translated .dxil shaders and valid .blobs on disk\n"
        "• No (Full Wipe): Delete all compiled .blob + .dxil cache files (keeps saves/data intact) and recompile 100% from scratch\n"
        "• Cancel: Abort"
    ),
    "pause_sent": "Pause signal sent — waiting for active worker to save checkpoint...",
    "cache_line": "Cache: {blobs:,} .blobs | {dxil:,} DXIL shaders | {manifest}",
    "man_ok": "warm-manifest OK",
    "man_no": "no warm-manifest yet",
    "verify_title": "Cache & Shader Integrity Report",
    "verify_healthy": "HEALTHY",
    "verify_repair": "NEEDS REPAIR",
    "verify_empty": "EMPTY (NOT COMPILED)",
    "verify_body": (
        "Status: {status}\n"
        "Detected RAM: {ram:.1f} GB (Recommended batch: {rec:,})\n\n"
        "• Pipeline .blobs: {valid_blobs:,} valid ({blobs_gib:.2f} GiB) | {corrupt_blobs} corrupt | {missing} missing from index\n"
        "• Translated DXIL shaders: {valid_dxils:,} valid ({dxil_gib:.2f} GiB) | {corrupt_dxils} corrupt\n"
        "• Warm manifest (warm-manifest-v1.bin): {wm_state}\n"
        "• Active catalogs: {shaders_bin:,} shaders | {pipes_bin:,} PSOs | {drawn:,} drawn | {quads:,} quad\n"
        "• Source shaders.rpf: {rpf}"
    ),
    "repair_confirm": (
        "Run Repair Missing Only?\n\n"
        "This verifies all .blobs with BLAKE3, deletes any corrupt entries, keeps every valid .blob (~60,000/s skip rate), "
        "and compiles ONLY missing/deleted shaders and PSOs before resealing warm-manifest-v1.bin."
    ),
    "repair_started": "Repair Missing started in a console window.",
    "no_compiler_script": "Precompiler script (run_v123_compiler.py) was not found in this folder.",
    "sec_play": "3. Play & Graphics (settings.ini + options.ini)",
    "res_lbl": "Resolution (next start):",
    "res_default": "Console Default (4K SX / 1080p SS)",
    "res_3840x2160": "3840x2160 (4K UHD)",
    "res_2560x1440": "2560x1440 (1440p QHD)",
    "res_1920x1080": "1920x1080 (1080p FHD)",
    "res_1664x936": "1664x936 (936p)",
    "res_1280x720": "1280x720 (720p HD)",
    "res_3440x1440": "3440x1440 (21:9 Ultrawide)",
    "res_5120x1440": "5120x1440 (32:9 Super Ultrawide)",
    "rt_lbl": "Ray Tracing (SX & SS):",
    "rt_off_min": "RT Off / Minimal (Max FPS)",
    "rt_balanced": "RT Balanced (Default GI, Moving Off)",
    "rt_console_default": "Console Default RT",
    "rt_full_ultra": "RT Full / Ultra (SX & SS)",
    "rt_custom": "Custom (F10 menu)",
    "rt_note": "Note: Core DXR 1.1 GI remains active so interiors don't go black; presets scale RT shadows, BVH & GI.",
    "upsc_lbl": "Upscaler Mode:",
    "fg_lbl": "Frame Gen:",
    "fps_lbl": "Target FPS:",
    "stream_lbl": "Stream MB:",
    "ctrl_lbl": "Controls:",
    "prompts_lbl": "Icons:",
    "ds_trig_lbl": "PS5 Triggers:",
    "ds_hap_lbl": "Haptics:",
    "ds_pad_lbl": "Touchpad:",
    "chk_high_prio": "High CPU Priority (gameplay only)",
    "chk_no_reverb": "CPU Reverb Bypass (LARP_DSP_REVERB=0)",
    "mod_menu_lbl": "Mod Menu:",
    "mod_menu_off": "Off",
    "mod_menu_vise": "VISE (F4 / Insert)",
    "mod_menu_vicehook": "ViceHook + ViceMenu (F4)",
    "btn_update_mods": "Update Mods (GitHub)",
    "footer_updating_mods": "Downloading latest stable VISE & ViceHook from GitHub...",
    "mods_updated_title": "Mod Menus Updated",
    "mods_missing_prompt": "{mod} is not installed yet. Download the latest official stable release from GitHub now?",
    "btn_sx": "Play — Xbox Series X",
    "btn_ss": "Play — Xbox Series S",
    "btn_console": "Console / Log",
    "btn_logs": "Open Logs",
    "console_title": "LARP Integrated Live Console & Log Viewer",
    "console_autoscroll": "Auto-scroll",
    "console_copy": "Copy All",
    "console_ziplogs": "Export Zip-Logs",
    "console_source_play": "Game Log (logs\\play.log)",
    "console_source_comp": "Precompiler Log (compiler.log)",
    "ss_dlaa_warn": "Series S crashes on boot with Upscaler = 'native' (1080p DLAA). Switch automatically to 'quality'?",
    "in_game_warn": "Close larp.exe before editing settings.ini so the in-game F10 menu does not overwrite changes.",
    "sec_save": "4. Saves & Settings",
    "btn_sm": "Save Manager",
    "btn_bak": "Quick Backup",
    "btn_port": "Export Portable .zip",
    "btn_imp": "Import .zip / Restore",
    "busy_warn": "A compilation or game session is already running. Wait for it to finish first.",
    "footer_ready": "Ready",
    "footer_verifying": "Scanning cache & shader headers...",
    "footer_saving": "Creating snapshot backup...",
    "footer_exporting": "Exporting portable save & config package...",
    "footer_importing": "Importing backup & preserving local game-dir.txt...",
    "footer_playing": "Game running ({console}) — closing Launcher keeps the game open",
    "footer_exited_ok": "{console} closed cleanly (exit code 0, {dur})",
    "footer_exited_err": "{console} exited with code {code} ({dur}) — Console opened",
    "footer_comp_err": "Precompiler exited with code {code} — Console (compiler.log) opened",
    "tip_game": "Folder containing game_scarlett_master.exe and shaders.rpf (saved to game-dir.txt).",
    "tip_nv": "Checks 2048 MiB shader heap and NVIDIA 4 GB global disk cache cap (0x00AC8497).",
    "tip_b3": "BLAKE3 hashes every shader ID, PSO key, and .blob checksum (VICBLOB1) during offline verification.",
    "tip_batch": "Number of PSOs compiled per worker launch. Auto scales safely from 4k (16 GB) up to 64k (64+ GB RAM).",
    "tip_all": "Compiles all 10 phases (228,467 items) using your selected Batch Size and seals warm-manifest-v1.bin.",
    "tip_pause": "Safely stops the active compilation and keeps checkpoint.json so you can resume later.",
    "tip_restart": "Restart precompilation from Phase 1 (keep DXIL shaders for fast reset, or perform full cache wipe).",
    "tip_unseen": "Compiles only Phases 8–10 (unseen PS09 + SGD5 shader/pipeline pairs).",
    "tip_verify": "Scans all .dxil and .blob headers, missing tracked blobs, and warm-manifest-v1.bin without modifying anything.",
    "tip_repair": "Full BLAKE3 hash check, deletes corrupt files, skips intact .blobs (~60k/s), and rebuilds only missing shaders/PSOs.",
    "tip_console": "Opens live color-coded log viewer for gameplay (play.log) and precompiler (compiler.log), plus crash inspection.",
    "tip_res": "Output window & backbuffer size applied on next game launch (Series X & Series S).",
    "tip_rt": "Tunes RT shadows, BVH quality, and GI in data\\7952987A\\settings.ini for both Series X and Series S.",
    "tip_upsc": "Internal render resolution ratio for DLSS/FSR/DittoSR. Avoid 'native' on Series S.",
    "tip_fg": "Generated frames per rendered frame (requires DLSS/FSR/DittoSR).",
    "tip_fps": "Target frame-rate cap written to options.ini (read every launch).",
    "tip_bak": "Instant timestamped zip snapshot saved locally in backups\\.",
    "tip_port": "Choose where to save a full portable .zip (saves + F10/XML/controls + LEIA-ME-PORTATIL.txt) for another PC.",
    "tip_imp": "Select any backup/portable .zip to restore. Auto-creates a safety backup first and keeps this PC's game-dir.txt.",
}


# ---------------------------------------------------------------------------
# Fast in-process Win32 helpers (< 1 ms, zero subprocesses)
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


class _MEMORYSTATUSEX(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_uint32),
        ("dwMemoryLoad", ctypes.c_uint32),
        ("ullTotalPhys", ctypes.c_uint64),
        ("ullAvailPhys", ctypes.c_uint64),
        ("ullTotalPageFile", ctypes.c_uint64),
        ("ullAvailPageFile", ctypes.c_uint64),
        ("ullTotalVirtual", ctypes.c_uint64),
        ("ullAvailVirtual", ctypes.c_uint64),
        ("sullAvailExtendedVirtual", ctypes.c_uint64),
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


def detect_total_ram_gb() -> float:
    try:
        st = _MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if _k32.GlobalMemoryStatusEx(ctypes.byref(st)) and st.ullTotalPhys > 0:
            return round(st.ullTotalPhys / (1 << 30), 2)
    except Exception:
        pass
    return 16.0


def recommend_batch_size(ram_gb: float) -> int:
    if ram_gb <= 16.5:
        return 4096
    if ram_gb <= 32.5:
        return 16384
    if ram_gb <= 48.5:
        return 32768
    return 65536


def larp_exe_running_fast() -> bool:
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


def worker_lock_held_fast() -> bool:
    if not WORKER_LOCK.is_file():
        return False
    try:
        with WORKER_LOCK.open("r+b") as f:
            f.seek(0)
            try:
                msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError:
                return True
            try:
                f.seek(0)
                msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
            except OSError:
                pass
            return False
    except OSError:
        return False


def compiler_or_game_running_fast(prog_info: dict | None = None, prog_mtime: float | None = None) -> tuple[bool, bool]:
    game = larp_exe_running_fast()
    if worker_lock_held_fast():
        return True, game
    comp = False
    if WORKER_LOCK.is_file() and prog_info is not None and prog_mtime is not None:
        ph = prog_info.get("phase", "")
        if ph in ("Compilando", "Repetindo lote", "Analisando evidencias e gerando fila", "Aguardando o jogo fechar"):
            if (time.time() - prog_mtime) < 10.0:
                comp = True
    return comp, game


# ---------------------------------------------------------------------------
# Extensible i18n loader & OS UI language detector
# ---------------------------------------------------------------------------
def discover_locales() -> tuple[dict[str, dict[str, str]], dict[str, str]]:
    """Auto-discover <lang>.json bundles across repo & deployed locations."""
    locales: dict[str, dict[str, str]] = {"en": dict(DEFAULT_EN)}
    names: dict[str, str] = {"en": "English"}
    search_dirs = [
        Path(__file__).resolve().parent / "locales",
        ROOT / "locales",
        ROOT / "tools" / "launcher" / "locales",
    ]
    for ldir in search_dirs:
        if not ldir.is_dir():
            continue
        for jf in sorted(ldir.glob("*.json")):
            try:
                raw = json.loads(jf.read_text(encoding="utf-8"))
                meta = raw.get("_meta", {})
                code = str(meta.get("code") or jf.stem).lower().split("-", 1)[0].split("_", 1)[0]
                name = str(meta.get("name") or jf.stem)
                strings = {k: str(v) for k, v in raw.items() if k != "_meta"}
                locales[code] = strings
                names[code] = name
            except Exception:
                pass
    return locales, names


def map_locale_tag(tag: str | None, available_codes: set[str]) -> str:
    if not tag:
        return "en"
    norm = str(tag).strip().lower().split(".", 1)[0]
    primary = norm.replace("_", "-").split("-", 1)[0]
    return primary if primary in available_codes else "en"


def detect_os_language(available_codes: set[str]) -> str:
    try:
        lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
        win_tag = locale.windows_locale.get(lang_id)
        if win_tag:
            return map_locale_tag(win_tag, available_codes)
    except Exception:
        pass
    try:
        loc_tag = locale.getlocale()[0]
        if loc_tag:
            return map_locale_tag(loc_tag, available_codes)
    except Exception:
        pass
    return map_locale_tag(os.environ.get("LANG"), available_codes)


def load_prefs() -> dict[str, str]:
    if PREFS_JSON.is_file():
        try:
            data = json.loads(PREFS_JSON.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return {str(k): str(v) for k, v in data.items()}
        except Exception:
            pass
    return {"language": "auto", "batch_size": "auto"}


def save_prefs(prefs: dict[str, str]) -> None:
    try:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        tmp = PREFS_JSON.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, PREFS_JSON)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Option mappings & settings.ini / options.ini helpers
# ---------------------------------------------------------------------------
RES_KEYS = (
    ("default", "res_default"),
    ("3840x2160", "res_3840x2160"),
    ("2560x1440", "res_2560x1440"),
    ("1920x1080", "res_1920x1080"),
    ("1664x936", "res_1664x936"),
    ("1280x720", "res_1280x720"),
    ("3440x1440", "res_3440x1440"),
    ("5120x1440", "res_5120x1440"),
)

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
    "console_default": {k: "default" for k in RT_KEYS},
    "full_ultra": {
        "rt_dynamic_shadows": "on",
        "rt_lod_light_shadows": "on",
        "rt_directional_shadows": "ultra",
        "rt_local_shadows": "ultra",
        "bvh_quality": "ultra",
        "global_illumination_quality": "ultra",
    },
}

RT_CHOICE_KEYS = (
    ("off_min", "rt_off_min"),
    ("balanced", "rt_balanced"),
    ("console_default", "rt_console_default"),
    ("full_ultra", "rt_full_ultra"),
    ("custom", "rt_custom"),
)

BATCH_CHOICES = (
    ("auto", "batch_auto"),
    ("4096", "batch_4k"),
    ("8192", "batch_8k"),
    ("16384", "batch_16k"),
    ("32768", "batch_32k"),
    ("65536", "batch_64k"),
    ("max", "batch_max"),
)

UPSCALER_MODE_VALUES = ("default", "native", "ultra quality", "quality", "balanced", "performance", "ultra performance")
FG_VALUES = ("default", "off", "2x", "3x", "4x")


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
    try:
        from blake3 import blake3 as _b3  # noqa: F401
        return True
    except ImportError:
        sys.modules.pop("blake3", None)
    if TOOLS_DEPS.is_dir() and str(TOOLS_DEPS) not in sys.path:
        sys.path.append(str(TOOLS_DEPS))
    try:
        from blake3 import blake3 as _b3  # noqa: F401
        return True
    except ImportError:
        sys.modules.pop("blake3", None)
        return False


def detect_build_tag() -> str:
    bf = ROOT / "BUILD.txt"
    if bf.is_file():
        try:
            first = bf.read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            m = re.search(r"v\d+\.\d+\.\d+(?:\.\d+)?", first, re.I)
            if m:
                return m.group(0)
        except Exception:
            pass
    return f"v{ROOT.name}" if ROOT.name[:1].isdigit() else ROOT.name


def detect_running_console() -> str:
    if PLAY_LOG.is_file():
        try:
            for line in PLAY_LOG.read_text(encoding="utf-8", errors="ignore").splitlines()[:40]:
                m = re.match(r"^\s*console\s+(Xbox Series [XS])", line, re.I)
                if m:
                    return m.group(1)
        except Exception:
            pass
    return "LARP"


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
    write_options_ini_key("frame_rate", val)


def read_stream_budget() -> str:
    if not OPTIONS_INI.is_file():
        return "default"
    for line in OPTIONS_INI.read_text(encoding="utf-8", errors="ignore").splitlines():
        t = re.sub(r"[;#].*$", "", line).strip()
        if "=" in t:
            k, v = [x.strip().lower() for x in t.split("=", 1)]
            if k == "stream_budget" and v:
                return v
    return "default"


def write_options_ini_key(key: str, val: str) -> None:
    if not OPTIONS_INI.is_file():
        d = {"frame_rate": "60", "stream_budget": "default"}
        d[key] = val
        OPTIONS_INI.write_text(f"frame_rate = {d['frame_rate']}\nstream_budget = {d['stream_budget']}\n", encoding="utf-8")
        return
    lines = OPTIONS_INI.read_text(encoding="utf-8", errors="ignore").splitlines()
    out = []
    replaced = False
    for line in lines:
        if re.match(rf"^\s*{re.escape(key)}\s*=", line, re.I):
            out.append(f"{key} = {val}")
            replaced = True
        else:
            out.append(line)
    if not replaced:
        out.append(f"{key} = {val}")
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
                    out[idx + 1 : idx + 1] = [f"{k} = {v}" for k, v in adds]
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


def read_json_safe(path: Path) -> tuple[dict | None, float | None]:
    if not path.is_file():
        return None, None
    try:
        st = path.stat()
        return json.loads(path.read_text(encoding="utf-8")), st.st_mtime
    except Exception:
        return None, None


def _gh_fetch_json(url: str) -> dict:
    req = urllib.request.Request(url, headers={"User-Agent": "LARP-Launcher/1.3"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _gh_download(url: str, dst: Path) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "LARP-Launcher/1.3"})
    with urllib.request.urlopen(req, timeout=60) as resp:
        data = resp.read()
    dst.write_bytes(data)
    return data


def _verify_sha256(data: bytes, sums_text: str, filename: str) -> bool:
    actual = hashlib.sha256(data).hexdigest().lower()
    for line in sums_text.splitlines():
        parts = line.strip().split()
        if len(parts) >= 2 and filename.lower() in parts[-1].lower():
            if parts[0].lower() != actual:
                raise RuntimeError(f"SHA256 mismatch for {filename}: expected {parts[0]}, got {actual}")
            return True
    # Single-hash .sha256 file (just the hex digest on line 1)
    first = sums_text.strip().split()
    if first and len(first[0]) == 64:
        if first[0].lower() != actual:
            raise RuntimeError(f"SHA256 mismatch for {filename}: expected {first[0]}, got {actual}")
        return True
    return False


def download_latest_mod_menus(root: Path, active_mode: str = "off") -> str:
    """Download and SHA256-verify the latest official stable VISE & ViceHook releases from GitHub."""
    bin_dir = root / "bin"
    mods_dir = root / "mods"
    bin_dir.mkdir(parents=True, exist_ok=True)
    mods_dir.mkdir(parents=True, exist_ok=True)
    preserved_vise = {"vise-menu-settings.json", "vise-saved-locations.json"}
    results: list[str] = []

    with tempfile.TemporaryDirectory(prefix="larp_mods_") as tmp_s:
        tmp = Path(tmp_s)

        # 1) VISE (https://github.com/letilav0/VISE)
        vise_rel = _gh_fetch_json("https://api.github.com/repos/letilav0/VISE/releases/latest")
        vise_tag = vise_rel.get("tag_name", "unknown")
        vise_assets = {a["name"]: a["browser_download_url"] for a in vise_rel.get("assets", [])}
        vise_zip_name = next((n for n in vise_assets if "Runner-Bundle" in n and n.lower().endswith(".zip")), None)
        if not vise_zip_name:
            raise RuntimeError(f"VISE {vise_tag}: Windows Runner-Bundle .zip asset not found.")
        vise_zip = tmp / vise_zip_name
        vise_bytes = _gh_download(vise_assets[vise_zip_name], vise_zip)
        vise_sha_ok = False
        sums_name = next((n for n in vise_assets if "SHA256" in n.upper()), None)
        if sums_name:
            sums_txt = _gh_download(vise_assets[sums_name], tmp / sums_name).decode("utf-8", errors="replace")
            vise_sha_ok = _verify_sha256(vise_bytes, sums_txt, vise_zip_name)
        vise_ext = tmp / "vise_ext"
        with zipfile.ZipFile(vise_zip) as zf:
            zf.extractall(vise_ext)
        # Find root containing vise_core.dll
        vise_src = next((p.parent for p in vise_ext.rglob("vise_core.dll")), None)
        if not vise_src:
            raise RuntimeError(f"VISE {vise_tag}: vise_core.dll not found inside release archive.")
        for fname in ("vise_core.dll", "vise.ini"):
            src_f = vise_src / fname
            if src_f.is_file():
                if fname == "vise.ini" and (bin_dir / fname).is_file():
                    continue
                shutil.copy2(src_f, bin_dir / fname)
        xinput_src = vise_src / "xinput1_4.dll"
        if xinput_src.is_file():
            active_xi = bin_dir / "xinput1_4.dll"
            parked_xi = bin_dir / "xinput1_4.dll.disabled"
            if active_mode == "vise":
                shutil.copy2(xinput_src, active_xi)
                parked_xi.unlink(missing_ok=True)
            else:
                shutil.copy2(xinput_src, parked_xi)
                active_xi.unlink(missing_ok=True)
        for sub in ("profiles", "plugins", "scripts"):
            sdir = vise_src / sub
            if not sdir.is_dir():
                continue
            for item in sdir.rglob("*"):
                rel_p = item.relative_to(sdir)
                dst_p = bin_dir / sub / rel_p
                if item.is_dir():
                    dst_p.mkdir(parents=True, exist_ok=True)
                else:
                    if sub == "plugins" and item.name.lower() in preserved_vise and dst_p.is_file():
                        continue
                    dst_p.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(item, dst_p)
        results.append(f"VISE {vise_tag} ({'SHA256 OK' if vise_sha_ok else 'installed'}) -> bin\\")

        # 2) ViceHook + ViceMenu (https://github.com/0x000NULL/vicehook)
        vh_rel = _gh_fetch_json("https://api.github.com/repos/0x000NULL/vicehook/releases/latest")
        vh_tag = vh_rel.get("tag_name", "unknown")
        vh_assets = {a["name"]: a["browser_download_url"] for a in vh_rel.get("assets", [])}
        vh_zip_name = next((n for n in vh_assets if n.lower().endswith(".zip") and "vicehook" in n.lower()), None)
        if not vh_zip_name:
            raise RuntimeError(f"ViceHook {vh_tag}: release .zip asset not found.")
        vh_zip = tmp / vh_zip_name
        vh_bytes = _gh_download(vh_assets[vh_zip_name], vh_zip)
        vh_sha_ok = False
        vh_sum_name = next((n for n in vh_assets if n.lower().endswith(".sha256") or "sha256" in n.lower()), None)
        if vh_sum_name:
            vh_sum_txt = _gh_download(vh_assets[vh_sum_name], tmp / vh_sum_name).decode("utf-8", errors="replace")
            vh_sha_ok = _verify_sha256(vh_bytes, vh_sum_txt, vh_zip_name)
        vh_ext = tmp / "vh_ext"
        with zipfile.ZipFile(vh_zip) as zf:
            zf.extractall(vh_ext)
        copied_vh = 0
        for want in ("ViceHook.dll", "ViceMenu.asi"):
            found = next((p for p in vh_ext.rglob(want)), None)
            if found:
                shutil.copy2(found, mods_dir / want)
                copied_vh += 1
        if copied_vh == 0:
            raise RuntimeError(f"ViceHook {vh_tag}: ViceHook.dll / ViceMenu.asi not found inside archive.")
        results.append(f"ViceHook {vh_tag} ({'SHA256 OK' if vh_sha_ok else 'installed'}) -> mods\\")

    return "\n".join(results)


# ---------------------------------------------------------------------------
# UI Helpers: HoverTooltip & Integrated Live Console Window
# ---------------------------------------------------------------------------
class HoverTooltip:
    def __init__(self, widget: tk.Widget, text_fn) -> None:
        self.widget = widget
        self.text_fn = text_fn
        self._after_id: str | None = None
        self._tip: tk.Toplevel | None = None
        widget.bind("<Enter>", self._schedule, add="+")
        widget.bind("<Leave>", self._hide, add="+")
        widget.bind("<ButtonPress>", self._hide, add="+")

    def _schedule(self, _evt=None) -> None:
        self._cancel()
        self._after_id = self.widget.after(450, self._show)

    def _cancel(self) -> None:
        if self._after_id is not None:
            try:
                self.widget.after_cancel(self._after_id)
            except Exception:
                pass
            self._after_id = None

    def _show(self) -> None:
        txt = self.text_fn()
        if not txt:
            return
        self._hide()
        try:
            x = self.widget.winfo_rootx() + 18
            y = self.widget.winfo_rooty() + self.widget.winfo_height() + 6
            tw = tk.Toplevel(self.widget)
            tw.wm_overrideredirect(True)
            tw.wm_geometry(f"+{x}+{y}")
            tw.configure(bg="#30363d", padx=1, pady=1)
            lbl = tk.Label(
                tw, text=txt, bg="#0d1117", fg="#c9d1d9", justify="left",
                wraplength=360, font=("Segoe UI", 8), padx=8, pady=5,
            )
            lbl.pack()
            self._tip = tw
        except Exception:
            self._tip = None

    def _hide(self, _evt=None) -> None:
        self._cancel()
        if self._tip is not None:
            try:
                self._tip.destroy()
            except Exception:
                pass
            self._tip = None


class ConsoleWindow:
    """Integrated live color-coded log & crash viewer."""

    def __init__(self, app: "LauncherApp", initial_source: str = "play") -> None:
        self.app = app
        self.top = tk.Toplevel(app.win)
        self.top.geometry("920x520")
        self.top.configure(bg="#14171d")
        self.top.protocol("WM_DELETE_WINDOW", self.close)
        self._closed = False
        self._last_sig: tuple[str, int, int] | None = None

        bar = tk.Frame(self.top, bg="#1b2029", padx=12, pady=8)
        bar.pack(fill="x")
        self.source_var = tk.StringVar(value=initial_source)
        self.rb_play = tk.Radiobutton(
            bar, variable=self.source_var, value="play", bg="#1b2029", fg="#e6edf3",
            selectcolor="#2b3240", activebackground="#1b2029", activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"), command=self.force_refresh,
        )
        self.rb_play.pack(side="left", padx=(0, 12))
        self.rb_comp = tk.Radiobutton(
            bar, variable=self.source_var, value="comp", bg="#1b2029", fg="#e6edf3",
            selectcolor="#2b3240", activebackground="#1b2029", activeforeground="#ffffff",
            font=("Segoe UI", 9, "bold"), command=self.force_refresh,
        )
        self.rb_comp.pack(side="left", padx=(0, 12))

        self.auto_scroll = tk.BooleanVar(value=True)
        self.chk_scroll = tk.Checkbutton(
            bar, variable=self.auto_scroll, bg="#1b2029", fg="#9db4cc", selectcolor="#2b3240",
            activebackground="#1b2029", activeforeground="#ffffff", font=("Segoe UI", 9),
        )
        self.chk_scroll.pack(side="left")

        self.btn_zip = tk.Button(
            bar, bg="#2b3240", fg="#ffffff", relief="flat", padx=8, pady=3,
            font=("Segoe UI", 8, "bold"), command=self.run_zip_logs,
        )
        self.btn_zip.pack(side="right", padx=(6, 0))
        self.btn_logs = tk.Button(
            bar, bg="#2b3240", fg="#ffffff", relief="flat", padx=8, pady=3,
            font=("Segoe UI", 8, "bold"), command=self.app.open_logs,
        )
        self.btn_logs.pack(side="right", padx=(6, 0))
        self.btn_copy = tk.Button(
            bar, bg="#2b3240", fg="#ffffff", relief="flat", padx=8, pady=3,
            font=("Segoe UI", 8, "bold"), command=self.copy_all,
        )
        self.btn_copy.pack(side="right")

        txt_wrap = tk.Frame(self.top, bg="#0d1117", padx=8, pady=8)
        txt_wrap.pack(fill="both", expand=True)
        scroll = ttk.Scrollbar(txt_wrap, orient="vertical")
        scroll.pack(side="right", fill="y")
        self.txt = tk.Text(
            txt_wrap, bg="#0d1117", fg="#c9d1d9", font=("Consolas", 9),
            yscrollcommand=scroll.set, wrap="none", borderwidth=0, highlightthickness=0,
        )
        self.txt.pack(side="left", fill="both", expand=True)
        scroll.config(command=self.txt.yview)
        self.txt.tag_configure("err", foreground="#ff7b72")
        self.txt.tag_configure("warn", foreground="#d29922")
        self.txt.tag_configure("ok", foreground="#7ee787")
        self.txt.config(state="disabled")

        self.refresh_texts()
        self.tick()

    def refresh_texts(self) -> None:
        if self._closed:
            return
        self.top.title(self.app.t("console_title"))
        self.rb_play.config(text=self.app.t("console_source_play"))
        self.rb_comp.config(text=self.app.t("console_source_comp"))
        self.chk_scroll.config(text=self.app.t("console_autoscroll"))
        self.btn_copy.config(text=self.app.t("console_copy"))
        self.btn_logs.config(text=self.app.t("btn_logs"))
        self.btn_zip.config(text=self.app.t("console_ziplogs"))

    def force_refresh(self) -> None:
        self._last_sig = None
        self._load_now()

    def _load_now(self) -> None:
        src = self.source_var.get()
        p = PLAY_LOG if src == "play" else COMPILER_LOG
        if not p.is_file():
            sig = (src, -1, 0)
            if sig != self._last_sig:
                self._last_sig = sig
                self._set_lines([f"[{p}] — (not created yet)"])
            return
        try:
            st = p.stat()
            sig = (src, st.st_size, st.st_mtime_ns)
            if sig == self._last_sig:
                return
            self._last_sig = sig
            with p.open("rb") as f:
                if st.st_size > 262144:
                    f.seek(st.st_size - 262144)
                raw = f.read().decode("utf-8", errors="replace")
            raw = re.sub(r"\x1b\[[0-9;]*m", "", raw)
            lines = raw.splitlines()[-800:]
            if src == "play" and CRASHES_LOG.is_file():
                c_txt = CRASHES_LOG.read_text(encoding="utf-8", errors="ignore").splitlines()[-15:]
                if c_txt:
                    lines += ["", "=== data\\7952987A\\crashes.log (tail) ==="] + c_txt
            self._set_lines(lines)
        except Exception:
            pass

    def _set_lines(self, lines: list[str]) -> None:
        self.txt.config(state="normal")
        self.txt.delete("1.0", "end")
        for ln in lines:
            low = ln.lower()
            tag = None
            if any(w in low for w in ("error", "fatal", "crash", "panic", "exception")):
                tag = "err"
            elif "warn" in low:
                tag = "warn"
            elif any(w in low for w in ("made=", "concluida", "healthy", "unlimited")):
                tag = "ok"
            if tag:
                self.txt.insert("end", ln + "\n", tag)
            else:
                self.txt.insert("end", ln + "\n")
        if self.auto_scroll.get():
            self.txt.see("end")
        self.txt.config(state="disabled")

    def tick(self) -> None:
        if self._closed:
            return
        self._load_now()
        self.top.after(1000, self.tick)

    def copy_all(self) -> None:
        content = self.txt.get("1.0", "end")
        self.top.clipboard_clear()
        self.top.clipboard_append(content)

    def run_zip_logs(self) -> None:
        if not LARP_EXE.is_file():
            return
        try:
            out = subprocess.check_output(
                [str(LARP_EXE), "zip-logs"], cwd=ROOT, stderr=subprocess.STDOUT, text=True,
                creationflags=subprocess.CREATE_NO_WINDOW, timeout=20,
            )
            messagebox.showinfo(self.app.t("console_title"), out.strip()[-500:])
        except Exception as exc:
            messagebox.showerror(self.app.t("console_title"), str(exc))

    def close(self) -> None:
        self._closed = True
        self.app.console_win = None
        self.top.destroy()


# ---------------------------------------------------------------------------
# Main Application
# ---------------------------------------------------------------------------
class LauncherApp:
    def __init__(self, root_win: tk.Tk) -> None:
        self.win = root_win
        self.locales, self.locale_names = discover_locales()
        self.available_codes = set(self.locales.keys())
        self.os_lang = detect_os_language(self.available_codes)
        self.prefs = load_prefs()
        self.lang_pref = self.prefs.get("language", "auto")
        if self.lang_pref != "auto" and self.lang_pref not in self.available_codes:
            self.lang_pref = "auto"
        self.active_lang = self.os_lang if self.lang_pref == "auto" else self.lang_pref

        self.ram_gb = detect_total_ram_gb()
        self.rec_batch = recommend_batch_size(self.ram_gb)
        self._cur_batch_code = self.prefs.get("batch_size", "auto")
        if self._cur_batch_code not in {c[0] for c in BATCH_CHOICES}:
            self._cur_batch_code = "auto"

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
        self._ui_queue: queue.Queue[tuple[str, str, str, bool]] = queue.Queue()
        self._last_nv_drawn = ""
        self._b3_visible: bool | None = None
        self.console_win: ConsoleWindow | None = None
        self._active_game_procs: list[subprocess.Popen] = []
        self._click_guards: dict[str, float] = {}
        self._build_tag = detect_build_tag()
        self._active_console: str | None = None
        self._last_session_badge: str = ""

        self._configure_theme()
        self.win.geometry("900x860")
        self.win.minsize(840, 790)
        self.win.configure(bg="#14171d")
        self.win.resizable(True, True)
        self.win.protocol("WM_DELETE_WINDOW", self.on_close)

        self._build_ui()
        self.apply_texts()
        threading.Thread(target=self._bg_worker_loop, daemon=True).start()
        self.win.after(150, self.poll_status)

    def _configure_theme(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure(
            "Launch.Horizontal.TProgressbar",
            background="#58d8b0",
            troughcolor="#262b34",
            borderwidth=0,
            thickness=14,
        )
        style.configure(
            "Dark.TCombobox",
            fieldbackground="#242a35",
            background="#2d3544",
            foreground="#e6edf3",
            arrowcolor="#9db4cc",
            bordercolor="#364052",
            lightcolor="#364052",
            darkcolor="#242a35",
            padding=4,
        )
        style.map(
            "Dark.TCombobox",
            fieldbackground=[("readonly", "#242a35"), ("disabled", "#1b2029")],
            background=[("active", "#364052"), ("readonly", "#2d3544")],
            foreground=[("readonly", "#e6edf3"), ("disabled", "#8b949e")],
        )
        self.win.option_add("*TCombobox*Listbox*Background", "#1b2029")
        self.win.option_add("*TCombobox*Listbox*Foreground", "#e6edf3")
        self.win.option_add("*TCombobox*Listbox*selectBackground", "#1f6feb")
        self.win.option_add("*TCombobox*Listbox*selectForeground", "#ffffff")

    def _build_ui(self) -> None:
        # Header
        hdr = tk.Frame(self.win, bg="#1b2029", pady=10, padx=16)
        hdr.pack(fill="x")
        left = tk.Frame(hdr, bg="#1b2029")
        left.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(left, bg="#1b2029", fg="#ffffff", font=("Segoe UI", 13, "bold"), anchor="w")
        self.lbl_title.pack(fill="x")
        self.lbl_sub = tk.Label(left, bg="#1b2029", fg="#8b949e", font=("Segoe UI", 9), anchor="w")
        self.lbl_sub.pack(fill="x")

        right = tk.Frame(hdr, bg="#1b2029")
        right.pack(side="right")
        self.lbl_session_badge = tk.Label(
            right, bg="#262d38", fg="#9db4cc", font=("Segoe UI", 8, "bold"), padx=8, pady=4,
        )
        self.lbl_session_badge.pack(side="left", padx=(0, 8))
        self.lbl_ram_badge = tk.Label(
            right, bg="#262d38", fg="#7ee787", font=("Segoe UI", 8, "bold"), padx=8, pady=4,
        )
        self.lbl_ram_badge.pack(side="left", padx=(0, 8))
        self.btn_faq = self.make_btn(right, "#2b3240", self.open_faq)
        self.btn_faq.pack(side="left", padx=(0, 8))
        self.lbl_lang = tk.Label(right, bg="#1b2029", fg="#9db4cc", font=("Segoe UI", 9))
        self.lbl_lang.pack(side="left", padx=(0, 4))
        self.lang_var = tk.StringVar()
        self.lang_combo = ttk.Combobox(right, textvariable=self.lang_var, style="Dark.TCombobox", width=24, state="readonly")
        self.lang_combo.pack(side="left")
        self.lang_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_lang_selected())

        body = tk.Frame(self.win, bg="#14171d", padx=16, pady=6)
        body.pack(fill="both", expand=True)

        # 1. Environment, Game Folder & NVIDIA
        self.f_env = self.make_section(body)
        self.f_env.columnconfigure(0, weight=1)
        self.lbl_game = tk.Label(self.f_env, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_game.grid(row=0, column=0, sticky="ew", pady=2)
        self.btn_browse = self.make_btn(self.f_env, "#2b3240", self.choose_game_dir)
        self.btn_browse.grid(row=0, column=1, columnspan=2, sticky="e", padx=(8, 0), pady=2)

        self.lbl_nv = tk.Label(self.f_env, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_nv.grid(row=1, column=0, sticky="ew", pady=2)
        self.btn_nv = self.make_btn(self.f_env, "#9a6700", self.fix_nvidia_admin)
        self.btn_nv.grid(row=1, column=1, sticky="e", padx=(8, 4), pady=2)
        self.btn_nv_recheck = self.make_btn(self.f_env, "#2b3240", self.trigger_nv_recheck, text="↻")
        self.btn_nv_recheck.grid(row=1, column=2, sticky="e", pady=2)

        self.lbl_b3 = tk.Label(self.f_env, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_b3.grid(row=2, column=0, sticky="ew", pady=2)
        self.btn_b3 = self.make_btn(self.f_env, "#9a6700", self.install_blake3)
        self.btn_b3.grid(row=2, column=1, columnspan=2, sticky="e", padx=(8, 0), pady=2)

        # 2. Precompiler & Integrity
        self.f_pre = self.make_section(body)
        self.lbl_pre_status = tk.Label(self.f_pre, bg="#1b2029", fg="#ffffff", font=("Segoe UI", 10, "bold"), anchor="w")
        self.lbl_pre_status.pack(fill="x", pady=(0, 4))
        self.bar_pre = ttk.Progressbar(self.f_pre, style="Launch.Horizontal.TProgressbar", maximum=100, value=0)
        self.bar_pre.pack(fill="x", pady=(0, 5))
        self.lbl_cache = tk.Label(self.f_pre, bg="#1b2029", fg="#58d8b0", font=("Segoe UI", 9, "bold"), anchor="w")
        self.lbl_cache.pack(fill="x", pady=(0, 6))

        batch_row = tk.Frame(self.f_pre, bg="#1b2029")
        batch_row.pack(fill="x", pady=(0, 6))
        self.lbl_batch = tk.Label(batch_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_batch.pack(side="left", padx=(0, 6))
        self.batch_var = tk.StringVar()
        self.batch_combo = ttk.Combobox(batch_row, textvariable=self.batch_var, style="Dark.TCombobox", width=36, state="readonly")
        self.batch_combo.pack(side="left")
        self.batch_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_batch_change())
        self.btn_prog = self.make_btn(batch_row, "#2b3240", self.open_progress_window)
        self.btn_prog.pack(side="right")

        pr_btns = tk.Frame(self.f_pre, bg="#1b2029")
        pr_btns.pack(fill="x")
        self.btn_all = self.make_btn(pr_btns, "#1f6feb", self.start_or_resume_all)
        self.btn_all.pack(side="left", padx=(0, 6))
        self.btn_pause = self.make_btn(pr_btns, "#8b2d2d", self.pause_compilation)
        self.btn_pause.pack(side="left", padx=(0, 6))
        self.btn_restart = self.make_btn(pr_btns, "#2b3240", self.restart_compilation)
        self.btn_restart.pack(side="left", padx=(0, 6))
        self.btn_unseen = self.make_btn(pr_btns, "#2b3240", lambda: self.launch_compiler_action(extra_args=["--unseen-only"]))
        self.btn_unseen.pack(side="left", padx=(0, 6))
        self.btn_verify = self.make_btn(pr_btns, "#238636", self.verify_cache_async)
        self.btn_verify.pack(side="left", padx=(0, 6))
        self.btn_repair = self.make_btn(pr_btns, "#6e40c9", self.repair_cache_action)
        self.btn_repair.pack(side="left")

        # 3. Play & Graphics (2-column responsive grid)
        self.f_play = self.make_section(body)
        self.f_play.columnconfigure(1, weight=1)
        self.f_play.columnconfigure(3, weight=1)
        cfg = read_settings_ini()

        self.lbl_res = tk.Label(self.f_play, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_res.grid(row=0, column=0, sticky="w", padx=(0, 6), pady=3)
        self.res_var = tk.StringVar()
        self.res_combo = ttk.Combobox(self.f_play, textvariable=self.res_var, style="Dark.TCombobox", state="readonly")
        self.res_combo.grid(row=0, column=1, sticky="ew", padx=(0, 14), pady=3)
        self.res_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_res_change())

        self.lbl_rt = tk.Label(self.f_play, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9), anchor="w")
        self.lbl_rt.grid(row=0, column=2, sticky="w", padx=(0, 6), pady=3)
        self.rt_var = tk.StringVar()
        self.rt_combo = ttk.Combobox(self.f_play, textvariable=self.rt_var, style="Dark.TCombobox", state="readonly")
        self.rt_combo.grid(row=0, column=3, sticky="ew", pady=3)
        self.rt_combo.bind("<<ComboboxSelected>>", lambda _e: self.on_rt_change())

        self.lbl_rt_note = tk.Label(self.f_play, bg="#1b2029", fg="#8b949e", font=("Segoe UI", 8), anchor="w")
        self.lbl_rt_note.grid(row=1, column=0, columnspan=4, sticky="ew", pady=(0, 6))

        sub_row = tk.Frame(self.f_play, bg="#1b2029")
        sub_row.grid(row=2, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        self.lbl_upsc = tk.Label(sub_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_upsc.pack(side="left", padx=(0, 6))
        u_cur = cfg.get("upscaler_mode", "default")
        u_vals = UPSCALER_MODE_VALUES if u_cur in UPSCALER_MODE_VALUES else (UPSCALER_MODE_VALUES + (u_cur,))
        self.upsc_var = tk.StringVar(value=u_cur)
        self.upsc_combo = ttk.Combobox(sub_row, textvariable=self.upsc_var, style="Dark.TCombobox", values=u_vals, width=17, state="readonly")
        self.upsc_combo.pack(side="left", padx=(0, 14))
        self.upsc_combo.bind("<<ComboboxSelected>>", lambda _e: self.save_setting_pair("upscaler_mode", self.upsc_var.get()))

        self.lbl_fg = tk.Label(sub_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_fg.pack(side="left", padx=(0, 6))
        fg_cur = cfg.get("frame_generation", "default")
        fg_vals = FG_VALUES if fg_cur in FG_VALUES else (FG_VALUES + (fg_cur,))
        self.fg_var = tk.StringVar(value=fg_cur)
        self.fg_combo = ttk.Combobox(sub_row, textvariable=self.fg_var, style="Dark.TCombobox", values=fg_vals, width=9, state="readonly")
        self.fg_combo.pack(side="left", padx=(0, 14))
        self.fg_combo.bind("<<ComboboxSelected>>", lambda _e: self.save_setting_pair("frame_generation", self.fg_var.get()))

        self.lbl_fps = tk.Label(sub_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_fps.pack(side="left", padx=(0, 6))
        self.fps_var = tk.StringVar(value=read_fps_cap())
        self.fps_combo = ttk.Combobox(sub_row, textvariable=self.fps_var, style="Dark.TCombobox", values=("30", "40", "60"), width=5, state="readonly")
        self.fps_combo.pack(side="left", padx=(0, 14))
        self.fps_combo.bind("<<ComboboxSelected>>", lambda _e: write_fps_cap(self.fps_var.get()))

        self.lbl_stream = tk.Label(sub_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_stream.pack(side="left", padx=(0, 6))
        sb_cur = read_stream_budget()
        sb_vals = ("default", "2500", "4000", "6236", "8000")
        if sb_cur not in sb_vals:
            sb_vals = sb_vals + (sb_cur,)
        self.stream_var = tk.StringVar(value=sb_cur)
        self.stream_combo = ttk.Combobox(sub_row, textvariable=self.stream_var, style="Dark.TCombobox", values=sb_vals, width=8, state="readonly")
        self.stream_combo.pack(side="left")
        self.stream_combo.bind("<<ComboboxSelected>>", lambda _e: write_options_ini_key("stream_budget", self.stream_var.get()))

        ctrl_row = tk.Frame(self.f_play, bg="#1b2029")
        ctrl_row.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        self.lbl_ctrl = tk.Label(ctrl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_ctrl.pack(side="left", padx=(0, 4))
        self.ctrl_var = tk.StringVar(value=self.prefs.get("controls", "auto"))
        self.ctrl_combo = ttk.Combobox(ctrl_row, textvariable=self.ctrl_var, style="Dark.TCombobox", values=("auto", "pad", "mnk"), width=6, state="readonly")
        self.ctrl_combo.pack(side="left", padx=(0, 10))
        self.ctrl_combo.bind("<<ComboboxSelected>>", lambda _e: self._save_play_toggles())

        self.lbl_prompts = tk.Label(ctrl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_prompts.pack(side="left", padx=(0, 4))
        self.prompts_var = tk.StringVar(value=self.prefs.get("prompts", "auto"))
        self.prompts_combo = ttk.Combobox(ctrl_row, textvariable=self.prompts_var, style="Dark.TCombobox", values=("auto", "playstation", "xbox", "keys"), width=10, state="readonly")
        self.prompts_combo.pack(side="left", padx=(0, 10))
        self.prompts_combo.bind("<<ComboboxSelected>>", lambda _e: self._save_play_toggles())

        self.lbl_ds_trig = tk.Label(ctrl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_ds_trig.pack(side="left", padx=(0, 4))
        self.ds_trig_var = tk.StringVar(value=self.prefs.get("ds_triggers", "off"))
        self.ds_trig_combo = ttk.Combobox(ctrl_row, textvariable=self.ds_trig_var, style="Dark.TCombobox", values=("off", "weak", "medium", "strong"), width=7, state="readonly")
        self.ds_trig_combo.pack(side="left", padx=(0, 10))
        self.ds_trig_combo.bind("<<ComboboxSelected>>", lambda _e: self._save_play_toggles())

        self.lbl_ds_hap = tk.Label(ctrl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_ds_hap.pack(side="left", padx=(0, 4))
        self.ds_hap_var = tk.StringVar(value=self.prefs.get("ds_haptics", "auto"))
        self.ds_hap_combo = ttk.Combobox(ctrl_row, textvariable=self.ds_hap_var, style="Dark.TCombobox", values=("auto", "on", "off"), width=5, state="readonly")
        self.ds_hap_combo.pack(side="left", padx=(0, 10))
        self.ds_hap_combo.bind("<<ComboboxSelected>>", lambda _e: self._save_play_toggles())

        self.lbl_ds_pad = tk.Label(ctrl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_ds_pad.pack(side="left", padx=(0, 4))
        self.ds_pad_var = tk.StringVar(value=self.prefs.get("ds_touchpad", "auto"))
        self.ds_pad_combo = ttk.Combobox(ctrl_row, textvariable=self.ds_pad_var, style="Dark.TCombobox", values=("auto", "map", "split", "off"), width=5, state="readonly")
        self.ds_pad_combo.pack(side="left")
        self.ds_pad_combo.bind("<<ComboboxSelected>>", lambda _e: self._save_play_toggles())

        opt_row = tk.Frame(self.f_play, bg="#1b2029")
        opt_row.grid(row=4, column=0, columnspan=4, sticky="ew", pady=(0, 8))
        self.high_prio_var = tk.BooleanVar(value=self.prefs.get("high_priority", "0") == "1")
        self.chk_high_prio = tk.Checkbutton(
            opt_row, variable=self.high_prio_var, command=self._save_play_toggles,
            bg="#1b2029", fg="#e6edf3", selectcolor="#232a36",
            activebackground="#1b2029", activeforeground="#e6edf3", font=("Segoe UI", 9),
        )
        self.chk_high_prio.pack(side="left", padx=(0, 16))
        self.no_reverb_var = tk.BooleanVar(value=self.prefs.get("no_reverb", "0") == "1")
        self.chk_no_reverb = tk.Checkbutton(
            opt_row, variable=self.no_reverb_var, command=self._save_play_toggles,
            bg="#1b2029", fg="#e6edf3", selectcolor="#232a36",
            activebackground="#1b2029", activeforeground="#e6edf3", font=("Segoe UI", 9),
        )
        self.chk_no_reverb.pack(side="left", padx=(0, 12))
        self.lbl_mod_menu = tk.Label(opt_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_mod_menu.pack(side="left", padx=(0, 4))
        saved_mod = self.prefs.get("mod_menu")
        if saved_mod not in ("off", "vise", "vicehook"):
            saved_mod = "vicehook" if self.prefs.get("vicehook", "0") == "1" else "off"
        self._cur_mod_code = saved_mod
        self.mod_menu_var = tk.StringVar()
        self.mod_menu_combo = ttk.Combobox(opt_row, textvariable=self.mod_menu_var, style="Dark.TCombobox", width=22, state="readonly")
        self.mod_menu_combo.pack(side="left", padx=(0, 8))
        self.mod_menu_combo.bind("<<ComboboxSelected>>", self._on_mod_menu_selected)
        self.btn_update_mods = self.make_btn(opt_row, "#2b3240", self.update_mod_menus_async)
        self.btn_update_mods.pack(side="left")

        pl_row = tk.Frame(self.f_play, bg="#1b2029")
        pl_row.grid(row=5, column=0, columnspan=4, sticky="ew")
        self.btn_sx = self.make_btn(pl_row, "#238636", lambda: self.launch_game(False))
        self.btn_sx.pack(side="left", padx=(0, 8))
        self.btn_ss = self.make_btn(pl_row, "#2ea043", lambda: self.launch_game(True))
        self.btn_ss.pack(side="left", padx=(0, 8))
        self.btn_logs = self.make_btn(pl_row, "#2b3240", self.open_logs)
        self.btn_logs.pack(side="right")
        self.btn_console = self.make_btn(pl_row, "#2b3240", lambda: self.open_console("play"))
        self.btn_console.pack(side="right", padx=(0, 8))

        # 4. Saves & Settings
        self.f_save = self.make_section(body)
        sv_row = tk.Frame(self.f_save, bg="#1b2029")
        sv_row.pack(fill="x")
        self.btn_sm = self.make_btn(sv_row, "#2b3240", self.open_save_manager)
        self.btn_sm.pack(side="left", padx=(0, 8))
        self.btn_bak = self.make_btn(sv_row, "#2b3240", lambda: self.run_save_async("backup", "footer_saving", label="launcher"))
        self.btn_bak.pack(side="left", padx=(0, 8))
        self.btn_port = self.make_btn(sv_row, "#2b3240", self.export_portable_zip)
        self.btn_port.pack(side="left", padx=(0, 8))
        self.btn_imp = self.make_btn(sv_row, "#2b3240", self.import_portable_zip)
        self.btn_imp.pack(side="left")

        # Footer Status Bar
        self.footer = tk.Label(
            self.win, bg="#0d1117", fg="#9db4cc", font=("Segoe UI", 8), anchor="w", padx=16, pady=5,
        )
        self.footer.pack(fill="x", side="bottom")

        self._cur_res_code = cfg.get("resolution", "default")
        if self._cur_res_code not in {r[0] for r in RES_KEYS}:
            self._cur_res_code = "default"
        self._cur_rt_code = detect_rt_preset(cfg)

        # Tooltips
        HoverTooltip(self.btn_browse, lambda: self.t("tip_game"))
        HoverTooltip(self.btn_nv, lambda: self.t("tip_nv"))
        HoverTooltip(self.lbl_b3, lambda: self.t("tip_b3"))
        HoverTooltip(self.batch_combo, lambda: self.t("tip_batch"))
        HoverTooltip(self.btn_all, lambda: self.t("tip_all"))
        HoverTooltip(self.btn_pause, lambda: self.t("tip_pause"))
        HoverTooltip(self.btn_restart, lambda: self.t("tip_restart"))
        HoverTooltip(self.btn_unseen, lambda: self.t("tip_unseen"))
        HoverTooltip(self.btn_verify, lambda: self.t("tip_verify"))
        HoverTooltip(self.btn_repair, lambda: self.t("tip_repair"))
        HoverTooltip(self.res_combo, lambda: self.t("tip_res"))
        HoverTooltip(self.rt_combo, lambda: self.t("tip_rt"))
        HoverTooltip(self.upsc_combo, lambda: self.t("tip_upsc"))
        HoverTooltip(self.fg_combo, lambda: self.t("tip_fg"))
        HoverTooltip(self.fps_combo, lambda: self.t("tip_fps"))
        HoverTooltip(self.btn_console, lambda: self.t("tip_console"))
        HoverTooltip(self.btn_bak, lambda: self.t("tip_bak"))
        HoverTooltip(self.btn_port, lambda: self.t("tip_port"))
        HoverTooltip(self.btn_imp, lambda: self.t("tip_imp"))

    def make_section(self, parent: tk.Widget) -> tk.LabelFrame:
        lf = tk.LabelFrame(
            parent, bg="#1b2029", fg="#9db4cc", font=("Segoe UI", 10, "bold"),
            bd=1, relief="groove", padx=12, pady=7,
        )
        lf.pack(fill="x", pady=4)
        return lf

    def make_btn(self, parent: tk.Widget, color: str, cmd, text: str = "") -> tk.Button:
        return tk.Button(
            parent, text=text, bg=color, fg="#ffffff", activebackground="#3b4354", activeforeground="#ffffff",
            disabledforeground="#7d8590", relief="flat", padx=9, pady=4,
            font=("Segoe UI", 9, "bold"), cursor="hand2", command=cmd,
        )

    def t(self, key: str) -> str:
        loc = self.locales.get(self.active_lang, {})
        if key in loc:
            return loc[key]
        en_loc = self.locales.get("en", {})
        if key in en_loc:
            return en_loc[key]
        return DEFAULT_EN.get(key, key)

    def set_footer(self, text: str, fg: str = "#9db4cc") -> None:
        self.footer.config(text=text, fg=fg)

    def _sync_comboboxes(self) -> None:
        sys_name = self.locale_names.get(self.os_lang, self.os_lang)
        lang_entries = [("auto", self.t("auto_lang").format(name=sys_name))]
        for code in sorted(self.locales.keys(), key=lambda c: (c != "en", self.locale_names.get(c, c))):
            lang_entries.append((code, self.locale_names.get(code, code)))
        self._lang_codes = {lbl: code for code, lbl in lang_entries}
        self._lang_labels = {code: lbl for code, lbl in lang_entries}
        self.lang_combo.config(values=[lbl for _, lbl in lang_entries])
        self.lang_var.set(self._lang_labels.get(self.lang_pref, lang_entries[0][1]))

        res_entries = [(code, self.t(k)) for code, k in RES_KEYS]
        self._res_codes = {lbl: code for code, lbl in res_entries}
        self._res_labels = {code: lbl for code, lbl in res_entries}
        self.res_combo.config(values=[lbl for _, lbl in res_entries])
        self.res_var.set(self._res_labels.get(self._cur_res_code, res_entries[0][1]))

        rt_rows = [row for row in RT_CHOICE_KEYS if row[0] != "custom" or self._cur_rt_code == "custom"]
        rt_entries = [(code, self.t(k)) for code, k in rt_rows]
        self._rt_codes = {lbl: code for code, lbl in rt_entries}
        self._rt_labels = {code: lbl for code, lbl in rt_entries}
        self.rt_combo.config(values=[lbl for _, lbl in rt_entries])
        self.rt_var.set(self._rt_labels.get(self._cur_rt_code, rt_entries[0][1]))

        batch_entries = [
            (code, self.t(k).format(ram=self.ram_gb, rec=self.rec_batch) if code == "auto" else self.t(k))
            for code, k in BATCH_CHOICES
        ]
        self._batch_codes = {lbl: code for code, lbl in batch_entries}
        self._batch_labels = {code: lbl for code, lbl in batch_entries}
        self.batch_combo.config(values=[lbl for _, lbl in batch_entries])
        self.batch_var.set(self._batch_labels.get(self._cur_batch_code, batch_entries[0][1]))

    def apply_texts(self) -> None:
        title = self.t("title").format(root=ROOT.name)
        self.win.title(title)
        self.lbl_title.config(text=title)
        self.lbl_sub.config(text=self.t("subtitle"))
        self.lbl_ram_badge.config(text=self.t("ram_badge").format(ram=self.ram_gb))
        self._last_session_badge = ""
        self._update_session_badge(False)
        self.lbl_lang.config(text=self.t("lang_lbl"))
        self.btn_faq.config(text=self.t("faq_btn"))

        self.f_env.config(text=self.t("sec_env"))
        self.btn_browse.config(text=self.t("browse"))
        self.btn_b3.config(text=self.t("install_b3"))

        self.f_pre.config(text=self.t("sec_pre"))
        self.lbl_batch.config(text=self.t("batch_lbl"))
        self.btn_pause.config(text=self.t("btn_pause"))
        self.btn_restart.config(text=self.t("btn_restart"))
        self.btn_unseen.config(text=self.t("btn_unseen"))
        self.btn_verify.config(text=self.t("btn_verify"))
        self.btn_repair.config(text=self.t("btn_repair"))
        self.btn_prog.config(text=self.t("btn_prog"))

        self.f_play.config(text=self.t("sec_play"))
        self.lbl_res.config(text=self.t("res_lbl"))
        self.lbl_rt.config(text=self.t("rt_lbl"))
        self.lbl_rt_note.config(text=self.t("rt_note"))
        self.lbl_upsc.config(text=self.t("upsc_lbl"))
        self.lbl_fg.config(text=self.t("fg_lbl"))
        self.lbl_fps.config(text=self.t("fps_lbl"))
        self.lbl_stream.config(text=self.t("stream_lbl"))
        self.lbl_ctrl.config(text=self.t("ctrl_lbl"))
        self.lbl_prompts.config(text=self.t("prompts_lbl"))
        self.lbl_ds_trig.config(text=self.t("ds_trig_lbl"))
        self.lbl_ds_hap.config(text=self.t("ds_hap_lbl"))
        self.lbl_ds_pad.config(text=self.t("ds_pad_lbl"))
        self.chk_high_prio.config(text=self.t("chk_high_prio"))
        self.chk_no_reverb.config(text=self.t("chk_no_reverb"))
        self.lbl_mod_menu.config(text=self.t("mod_menu_lbl"))
        self.btn_update_mods.config(text=self.t("btn_update_mods"))
        self._sync_mod_menu_combo()
        self.btn_sx.config(text=self.t("btn_sx"))
        self.btn_ss.config(text=self.t("btn_ss"))
        self.btn_console.config(text=self.t("btn_console"))
        self.btn_logs.config(text=self.t("btn_logs"))

        self.f_save.config(text=self.t("sec_save"))
        self.btn_sm.config(text=self.t("btn_sm"))
        self.btn_bak.config(text=self.t("btn_bak"))
        self.btn_port.config(text=self.t("btn_port"))
        self.btn_imp.config(text=self.t("btn_imp"))

        self._sync_comboboxes()
        self._last_nv_drawn = ""
        self.refresh_env_labels()
        self.set_footer(self.t("footer_ready"))
        if self.console_win is not None:
            self.console_win.refresh_texts()

    def on_lang_selected(self) -> None:
        code = self._lang_codes.get(self.lang_var.get(), "auto")
        self.lang_pref = code
        self.active_lang = self.os_lang if code == "auto" else code
        self.prefs["language"] = code
        save_prefs(self.prefs)
        self.apply_texts()

    def on_batch_change(self) -> None:
        self._cur_batch_code = self._batch_codes.get(self.batch_var.get(), "auto")
        self.prefs["batch_size"] = self._cur_batch_code
        save_prefs(self.prefs)

    def set_language_programmatic(self, code: str) -> None:
        self.lang_pref = code if (code == "auto" or code in self.available_codes) else "en"
        self.active_lang = self.os_lang if self.lang_pref == "auto" else self.lang_pref
        self.apply_texts()

    def open_faq(self) -> None:
        top = tk.Toplevel(self.win)
        top.title(self.t("faq_title"))
        top.geometry("760x560")
        top.configure(bg="#14171d")
        txt_wrap = tk.Frame(top, bg="#0d1117", padx=12, pady=12)
        txt_wrap.pack(fill="both", expand=True, padx=12, pady=12)
        scroll = ttk.Scrollbar(txt_wrap, orient="vertical")
        scroll.pack(side="right", fill="y")
        txt = tk.Text(
            txt_wrap, bg="#0d1117", fg="#c9d1d9", font=("Segoe UI", 9),
            wrap="word", yscrollcommand=scroll.set, borderwidth=0, highlightthickness=0,
        )
        txt.pack(side="left", fill="both", expand=True)
        scroll.config(command=txt.yview)
        txt.insert("1.0", self.t("faq_body"))
        txt.config(state="disabled")
        self.make_btn(top, "#2b3240", top.destroy, text="OK").pack(pady=(0, 12))

    def open_console(self, initial_source: str = "play") -> None:
        if self.console_win is not None:
            self.console_win.source_var.set(initial_source)
            self.console_win.force_refresh()
            self.console_win.top.lift()
            return
        self.console_win = ConsoleWindow(self, initial_source=initial_source)

    def _active_play_guard(self) -> bool:
        with self._bg_lock:
            comp = self._bg["comp"]
            game = self._bg["game"]
        if game and not comp:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("in_game_warn"))
            return False
        return True

    def save_setting_pair(self, key: str, value: str) -> None:
        if self._active_play_guard():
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
                return "ok" if (has_heap and ("Unlimited" in out or "0xFFFFFFFF" in out)) else "warn"
            return "ok_stock" if has_heap else "warn"
        except subprocess.TimeoutExpired:
            return "busy"
        except Exception:
            return "none"

    def _bg_worker_loop(self) -> None:
        last_nv_check = 0.0
        last_cache_scan = 0.0
        nv_state = "checking"

        while not self._closing:
            now = time.monotonic()
            info, mtime = read_json_safe(PROGRESS_JSON)
            comp, game = compiler_or_game_running_fast(info, mtime)

            if (
                self._nv_recheck.is_set()
                or last_nv_check == 0.0
                or (nv_state == "busy" and (now - last_nv_check) >= 10.0)
            ):
                self._nv_recheck.clear()
                nv_state = self._run_nv_profile_once()
                last_nv_check = time.monotonic()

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

    def _resolve_game_dir(self) -> Path | None:
        candidates: list[Path] = []
        if GAME_DIR_TXT.is_file():
            lines = GAME_DIR_TXT.read_text(encoding="utf-8-sig", errors="ignore").splitlines()
            if lines and lines[0].strip():
                p = Path(lines[0].strip())
                candidates.append(p)
                if p.drive and ROOT.drive and p.drive.upper() != ROOT.drive.upper():
                    candidates.append(Path(ROOT.drive + str(p)[len(p.drive):]))
        candidates.extend([ROOT.parent, ROOT.parent.parent, ROOT.parent.parent.parent])
        for cand in candidates:
            if (cand / "game_scarlett_master.exe").is_file() and (cand / "shaders.rpf").is_file():
                # Auto-heal game-dir.txt if drive letter changed (e.g. Windows To Go / external SSD)
                try:
                    cur = GAME_DIR_TXT.read_text(encoding="utf-8-sig", errors="ignore").splitlines()[0].strip() if GAME_DIR_TXT.is_file() else ""
                    if cur != str(cand):
                        GAME_DIR_TXT.write_text(str(cand) + "\n", encoding="utf-8")
                except OSError:
                    pass
                return cand
        return None

    def refresh_env_labels(self) -> None:
        gp = self._resolve_game_dir()
        if gp:
            self.lbl_game.config(text=self.t("game_ok").format(dir=str(gp)), fg="#7ee787")
        else:
            self.lbl_game.config(text=self.t("game_bad"), fg="#f85149")

        b3_ok = has_blake3()
        is_64bit = (struct.calcsize("P") * 8) >= 64
        if b3_ok:
            if is_64bit:
                self.lbl_b3.config(text=self.t("b3_ok"), fg="#7ee787")
            else:
                self.lbl_b3.config(text=self.t("b3_ok_32bit"), fg="#f0883e")
            if self._b3_visible is not False:
                self.btn_b3.grid_remove()
                self._b3_visible = False
        else:
            self.lbl_b3.config(text=self.t("b3_miss"), fg="#f0883e")
            if self._b3_visible is not True:
                self.btn_b3.grid(row=2, column=1, columnspan=2, sticky="e", padx=(8, 0), pady=2)
                self._b3_visible = True

        with self._bg_lock:
            nv_state = self._bg["nv_state"]
        self._draw_nv_label(nv_state)

    def _draw_nv_label(self, nv_state: str) -> None:
        if nv_state == self._last_nv_drawn:
            return
        self._last_nv_drawn = nv_state
        if nv_state in ("ok", "ok_stock"):
            self.lbl_nv.config(text=self.t("nv_ok" if nv_state == "ok" else "nv_ok_stock"), fg="#7ee787")
            self.btn_nv.config(text=self.t("reapply_nv"), bg="#2b3240")
        elif nv_state == "warn":
            self.lbl_nv.config(text=self.t("nv_warn"), fg="#f0883e")
            self.btn_nv.config(text=self.t("fix_nv"), bg="#9a6700")
        elif nv_state == "busy":
            self.lbl_nv.config(text=self.t("nv_busy"), fg="#d29922")
            self.btn_nv.config(text=self.t("fix_nv"), bg="#2b3240")
        elif nv_state == "none":
            self.lbl_nv.config(text=self.t("nv_none"), fg="#8b949e")
            self.btn_nv.config(text=self.t("fix_nv"), bg="#2b3240")
        else:
            self.lbl_nv.config(text=self.t("nv_checking"), fg="#9db4cc")
            self.btn_nv.config(text=self.t("fix_nv"), bg="#2b3240")

    def choose_game_dir(self) -> None:
        chosen = filedialog.askdirectory(title="Select GTA VI dump folder (with game_scarlett_master.exe)")
        if not chosen:
            return
        GAME_DIR_TXT.write_text(chosen + "\n", encoding="utf-8")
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

    def _find_compiler_script(self) -> Path | None:
        return self.find_file(
            ("run_v123_compiler.py",),
            ("tools", "pso-precompiler", "run_v123_compiler.py"),
        )

    def _find_save_ps1(self) -> Path | None:
        return self.find_file(
            ("tools", "save-manager", "manage_saves.ps1"),
            ("manage_saves.ps1",),
        )

    def _debounce(self, key: str, cooldown_s: float = 2.0) -> bool:
        """Returns True if action is allowed; False if clicked again inside cooldown window."""
        now = time.monotonic()
        if now < self._click_guards.get(key, 0.0):
            return False
        self._click_guards[key] = now + cooldown_s
        return True

    def launch_compiler_action(self, extra_args: list[str] | None = None) -> bool:
        if not self._debounce("compile", 2.5):
            return False
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return False
        script = self._find_compiler_script()
        if not script:
            messagebox.showerror(self.t("title").format(root=ROOT.name), self.t("no_compiler_script"))
            return False
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        STOP_REQ.unlink(missing_ok=True)
        cmd = [
            sys.executable, str(script), "series-x", "--no-ui",
            "--exe", str(LARP_EXE), "--batch-size", self._cur_batch_code,
        ]
        if extra_args:
            cmd.extend(extra_args)
        log_fp = COMPILER_LOG.open("wb")
        proc = subprocess.Popen(
            cmd,
            cwd=script.parent,
            stdout=log_fp,
            stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        log_fp.close()

        def watch_compiler() -> None:
            rc = proc.wait()
            if rc != 0:
                self._ui_queue.put(("compile_exit", str(rc), "", True))

        threading.Thread(target=watch_compiler, daemon=True).start()
        return True

    def start_or_resume_all(self) -> None:
        self.launch_compiler_action()

    def pause_compilation(self) -> None:
        EVIDENCE.mkdir(parents=True, exist_ok=True)
        STOP_REQ.write_text("pause\n", encoding="ascii")
        self.set_footer(self.t("pause_sent"), "#d29922")

    def restart_compilation(self) -> None:
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return
        ans = messagebox.askyesnocancel(self.t("btn_restart"), self.t("restart_msg"))
        if ans is None:
            return
        flags = ["--reset-progress"] if ans else ["--reset-progress", "--wipe-cache"]
        self.launch_compiler_action(extra_args=flags)

    def verify_cache_async(self) -> None:
        if not self._debounce("verify", 2.0):
            return
        script = self._find_compiler_script()
        if not script:
            messagebox.showerror(self.t("title").format(root=ROOT.name), self.t("no_compiler_script"))
            return
        self.set_footer(self.t("footer_verifying"), "#58d8b0")

        def worker() -> None:
            try:
                out = subprocess.check_output(
                    [sys.executable, str(script), "--verify"],
                    cwd=script.parent, stderr=subprocess.STDOUT, text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW, timeout=120,
                )
                rep = json.loads(out)
                st_key = {"healthy": "verify_healthy", "needs_repair": "verify_repair"}.get(rep.get("status"), "verify_empty")
                wm_str = (
                    f"OK ({rep['warm_manifest_entries']:,} entries, {rep['warm_manifest_bytes'] / (1 << 20):.2f} MiB)"
                    if rep.get("warm_manifest_exists")
                    else self.t("man_no")
                )
                body = self.t("verify_body").format(
                    status=self.t(st_key),
                    ram=rep.get("ram_gb", self.ram_gb),
                    rec=rep.get("recommended_batch_size", self.rec_batch),
                    valid_blobs=rep.get("valid_blobs", 0),
                    blobs_gib=rep.get("blobs_gib", 0.0),
                    corrupt_blobs=rep.get("corrupt_blobs", 0),
                    missing=rep.get("missing_deleted_blobs", 0),
                    valid_dxils=rep.get("valid_dxils", 0),
                    dxil_gib=rep.get("dxil_gib", 0.0),
                    corrupt_dxils=rep.get("corrupt_dxils", 0),
                    wm_state=wm_str,
                    shaders_bin=rep.get("created_shaders_count", 0),
                    pipes_bin=rep.get("created_pipelines_count", 0),
                    drawn=rep.get("drawn_pipelines_count", 0),
                    quads=rep.get("quad_pipelines_count", 0),
                    rpf="OK" if rep.get("shaders_rpf_found") else "MISSING",
                )
                self._ui_queue.put(("info", self.t("verify_title"), body, False))
            except Exception as exc:
                self._ui_queue.put(("info", self.t("verify_title"), str(exc), True))

        threading.Thread(target=worker, daemon=True).start()

    def repair_cache_action(self) -> None:
        if not messagebox.askyesno(self.t("btn_repair"), self.t("repair_confirm")):
            return
        if self.launch_compiler_action(extra_args=["--repair"]):
            self.set_footer(self.t("repair_started"), "#58d8b0")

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

    def run_cmd_file(self, name: str, allow_while_compile: bool = False) -> None:
        if not allow_while_compile:
            info, mtime = read_json_safe(PROGRESS_JSON)
            comp, game = compiler_or_game_running_fast(info, mtime)
            if comp or game:
                messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
                return
        p = self.find_file((name,), ("tools", "launcher", name), ("tools", "save-manager", name))
        if p:
            subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=p.parent)

    def _mod_menu_labels(self) -> list[tuple[str, str]]:
        return [
            ("off", self.t("mod_menu_off")),
            ("vise", self.t("mod_menu_vise")),
            ("vicehook", self.t("mod_menu_vicehook")),
        ]

    def _sync_mod_menu_combo(self) -> None:
        pairs = self._mod_menu_labels()
        self.mod_menu_combo["values"] = [lbl for _, lbl in pairs]
        for code, lbl in pairs:
            if code == self._cur_mod_code:
                self.mod_menu_var.set(lbl)
                return
        self._cur_mod_code = "off"
        self.mod_menu_var.set(pairs[0][1])

    def _on_mod_menu_selected(self, _event: object = None) -> None:
        chosen = self.mod_menu_var.get()
        for code, lbl in self._mod_menu_labels():
            if lbl == chosen:
                self._cur_mod_code = code
                break
        self._save_play_toggles()

    def _save_play_toggles(self) -> None:
        self.prefs["high_priority"] = "1" if self.high_prio_var.get() else "0"
        self.prefs["no_reverb"] = "1" if self.no_reverb_var.get() else "0"
        self.prefs["mod_menu"] = self._cur_mod_code
        self.prefs["vicehook"] = "1" if self._cur_mod_code == "vicehook" else "0"
        self.prefs["controls"] = self.ctrl_var.get()
        self.prefs["prompts"] = self.prompts_var.get()
        self.prefs["ds_triggers"] = self.ds_trig_var.get()
        self.prefs["ds_haptics"] = self.ds_hap_var.get()
        self.prefs["ds_touchpad"] = self.ds_pad_var.get()
        save_prefs(self.prefs)

    def update_mod_menus_async(self) -> None:
        if not self._debounce("update_mods", 3.0):
            return
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return
        self.set_footer(self.t("footer_updating_mods"), "#58a6ff")
        active_mode = self._cur_mod_code

        def worker() -> None:
            try:
                summary = download_latest_mod_menus(ROOT, active_mode)
                self._ui_queue.put(("msg", self.t("mods_updated_title"), summary, False))
            except Exception as exc:
                self._ui_queue.put(("msg", self.t("mods_updated_title"), str(exc), True))

        threading.Thread(target=worker, daemon=True).start()

    def launch_game(self, series_s: bool) -> None:
        if not self._debounce("launch_game", 3.0):
            return
        self._active_game_procs = [p for p in self._active_game_procs if p.poll() is None]
        if self._active_game_procs:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return
        if series_s and self.upsc_var.get().lower() == "native":
            if messagebox.askyesno(self.t("title").format(root=ROOT.name), self.t("ss_dlaa_warn")):
                self.upsc_var.set("quality")
                write_settings_ini_keys({"upscaler_mode": "quality"})
            else:
                return

        if self._cur_mod_code == "vise" and not (ROOT / "bin" / "vise_core.dll").is_file():
            if messagebox.askyesno(self.t("title").format(root=ROOT.name), self.t("mods_missing_prompt").format(mod="VISE")):
                self.update_mod_menus_async()
            return
        if self._cur_mod_code == "vicehook" and not (ROOT / "mods" / "ViceHook.dll").is_file():
            if messagebox.askyesno(self.t("title").format(root=ROOT.name), self.t("mods_missing_prompt").format(mod="ViceHook")):
                self.update_mod_menus_async()
            return

        console_label = "Xbox Series S" if series_s else "Xbox Series X"
        self._active_console = console_label
        self._update_session_badge(True)
        if LAUNCH_PS1.is_file():
            args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(LAUNCH_PS1)]
            if series_s:
                args.append("-SeriesS")
            if self.high_prio_var.get():
                args.append("-HighPriority")
            if self.no_reverb_var.get():
                args.append("-NoReverb")
            args.extend([
                "-ModMenu", self._cur_mod_code,
                "-Controls", self.ctrl_var.get(),
                "-Prompts", self.prompts_var.get(),
                "-DsTriggers", self.ds_trig_var.get(),
                "-DsHaptics", self.ds_hap_var.get(),
                "-DsTouchpad", self.ds_pad_var.get(),
            ])
            t0 = time.monotonic()
            proc = subprocess.Popen(
                args, cwd=ROOT,
                creationflags=subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP,
            )
            self._active_game_procs.append(proc)
            self.set_footer(self.t("footer_playing").format(console=console_label), "#58d8b0")

            def watch_exit() -> None:
                rc = proc.wait()
                dt = int(time.monotonic() - t0)
                dur = f"{dt // 60}m {dt % 60:02d}s"
                self._ui_queue.put(("game_exit", console_label, f"{rc}|{dur}", rc != 0))

            threading.Thread(target=watch_exit, daemon=True).start()
        else:
            p = ROOT / ("series-s.cmd" if series_s else "series-x.cmd")
            if p.is_file():
                subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=ROOT)

    def open_save_manager(self) -> None:
        if not self._debounce("save_manager", 1.5):
            return
        gui = self.find_file(("tools", "save-manager", "manage_saves_gui.py"), ("manage_saves_gui.py",))
        if gui:
            py = Path(sys.executable)
            pyw = py.with_name("pythonw.exe")
            exe = str(pyw if pyw.is_file() else py)
            flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" and exe.lower().endswith("python.exe") else 0
            subprocess.Popen([exe, str(gui), str(ROOT)], cwd=ROOT, creationflags=flags)
            return
        self.run_cmd_file("Manage-Saves.cmd", allow_while_compile=True)

    def run_save_async(self, action: str, footer_key: str, label: str = "", extra_args: list[str] | None = None, sync_ini: bool = False) -> None:
        if not self._debounce(f"save_{action}", 2.0):
            return
        ps1 = self._find_save_ps1()
        if not ps1:
            return
        self.set_footer(self.t(footer_key), "#58d8b0")

        def worker() -> None:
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
                self._ui_queue.put(("save_done" if sync_ini else "info", self.t("sec_save"), out.strip()[-700:], False))
            except subprocess.CalledProcessError as exc:
                self._ui_queue.put(("info", self.t("sec_save"), (exc.output or str(exc)).strip()[-700:], True))

        threading.Thread(target=worker, daemon=True).start()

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
        self.run_save_async("export-portable", "footer_exporting", extra_args=["-OutZip", target])

    def import_portable_zip(self) -> None:
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, game = compiler_or_game_running_fast(info, mtime)
        if comp or game:
            messagebox.showwarning(self.t("title").format(root=ROOT.name), self.t("busy_warn"))
            return
        backups = ROOT / "backups"
        chosen = filedialog.askopenfilename(
            title=self.t("btn_imp"),
            initialdir=str(backups if backups.is_dir() else ROOT),
            filetypes=[("ZIP Backup / Portable", "*.zip"), ("All files", "*.*")],
        )
        if not chosen:
            return
        self.run_save_async("import-portable", "footer_importing", extra_args=["-Zip", chosen], sync_ini=True)

    def _reload_ini_controls(self) -> None:
        cfg = read_settings_ini()
        self._cur_res_code = cfg.get("resolution", "default")
        self._cur_rt_code = detect_rt_preset(cfg)
        self.upsc_var.set(cfg.get("upscaler_mode", "default"))
        self.fg_var.set(cfg.get("frame_generation", "default"))
        self.fps_var.set(read_fps_cap())
        self._sync_comboboxes()

    def _drain_ui_queue(self) -> None:
        while True:
            try:
                kind, arg1, arg2, is_err = self._ui_queue.get_nowait()
            except queue.Empty:
                break
            if kind == "game_exit":
                self._active_console = None
                self._update_session_badge(False)
                rc_s, dur = arg2.split("|", 1)
                if not is_err:
                    self.set_footer(self.t("footer_exited_ok").format(console=arg1, dur=dur), "#7ee787")
                else:
                    self.set_footer(self.t("footer_exited_err").format(console=arg1, code=rc_s, dur=dur), "#ff7b72")
                    self.open_console("play")
            elif kind == "compile_exit":
                self.set_footer(self.t("footer_comp_err").format(code=arg1), "#ff7b72")
                self.open_console("comp")
            elif kind == "save_done":
                self._reload_ini_controls()
                self.set_footer(self.t("footer_ready"))
                messagebox.showinfo(arg1, arg2)
            else:
                self.set_footer(self.t("footer_ready"))
                if is_err:
                    messagebox.showerror(arg1, arg2)
                else:
                    messagebox.showinfo(arg1, arg2)

    def _update_session_badge(self, game_running: bool) -> None:
        base_title = self.t("title").format(root=ROOT.name)
        if game_running:
            cons = self._active_console or detect_running_console()
            badge = self.t("session_running").format(console=cons, build=self._build_tag)
            if badge != self._last_session_badge:
                self._last_session_badge = badge
                self.lbl_session_badge.config(text=badge, bg="#1e7e52", fg="#ffffff")
                self.win.title(f"[{cons}] {base_title}")
        else:
            self._active_console = None
            badge = self.t("session_idle").format(build=self._build_tag)
            if badge != self._last_session_badge:
                self._last_session_badge = badge
                self.lbl_session_badge.config(text=badge, bg="#262d38", fg="#9db4cc")
                self.win.title(base_title)

    def poll_status(self) -> None:
        if self._closing:
            return
        self._drain_ui_queue()
        with self._bg_lock:
            comp_running = self._bg["comp"]
            game_running = self._bg["game"]
            blobs = self._bg["blobs"]
            dxils = self._bg["dxils"]
            manifest = self._bg["manifest"]
            nv_state = self._bg["nv_state"]

        self._update_session_badge(game_running or any(p.poll() is None for p in self._active_game_procs))
        self._draw_nv_label(nv_state)
        man = self.t("man_ok") if manifest else self.t("man_no")
        self.lbl_cache.config(text=self.t("cache_line").format(blobs=blobs, dxil=dxils, manifest=man))

        info, _ = read_json_safe(PROGRESS_JSON)
        pct = 0.0
        ph = ""
        resumable = False
        if info is not None:
            try:
                ph = str(info.get("phase", ""))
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
                elif ph == "Pausada" and not comp_running:
                    resumable = True
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=self.t("pre_paused").format(idx=p_idx, tot=p_tot, pct=pct), fg="#d29922")
                elif ph == "Interrompida" and not comp_running:
                    resumable = 0 < done < tot
                    err_txt = str(info.get("error") or "see compiler.log").strip()
                    if len(err_txt) > 90:
                        err_txt = err_txt[:87] + "..."
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=self.t("pre_err").format(err=err_txt), fg="#ff7b72")
                elif comp_running and ph in ("Analisando evidencias e gerando fila", "Aguardando o jogo fechar"):
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=self.t("pre_analyzing").format(phase=ph), fg="#58d8b0")
                elif comp_running or ph == "Compilando":
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=self.t("pre_run").format(idx=p_idx, tot=p_tot, pct=pct), fg="#58d8b0")
                else:
                    resumable = 0 < done < tot
                    self.bar_pre.config(value=pct)
                    self.lbl_pre_status.config(text=f"{self.t('pre_idle')} ({pct:.1f}%)", fg="#e6edf3")
            except Exception:
                self.lbl_pre_status.config(text=self.t("pre_idle"), fg="#e6edf3")
        else:
            self.lbl_pre_status.config(text=self.t("pre_idle"), fg="#e6edf3")

        if not comp_running and (resumable or (CHECKPOINT_JSON.is_file() and ph != "Concluida" and pct > 0.0)):
            self.btn_all.config(text=self.t("btn_resume").format(pct=pct))
        else:
            self.btn_all.config(text=self.t("btn_all"))

        busy = comp_running or game_running
        self.btn_all.config(state="disabled" if busy else "normal")
        self.btn_unseen.config(state="disabled" if busy else "normal")
        self.btn_restart.config(state="disabled" if busy else "normal")
        self.btn_repair.config(state="disabled" if busy else "normal")
        self.btn_pause.config(state="normal" if comp_running else "disabled")
        self.btn_sx.config(state="disabled" if busy else "normal")
        self.btn_ss.config(state="disabled" if busy else "normal")
        self.win.after(1500, self.poll_status)

    def on_close(self) -> None:
        info, mtime = read_json_safe(PROGRESS_JSON)
        comp, _ = compiler_or_game_running_fast(info, mtime)
        if comp:
            ans = messagebox.askyesnocancel(self.t("close_comp_title"), self.t("close_comp_msg"))
            if ans is None:
                return
            if ans is False:
                EVIDENCE.mkdir(parents=True, exist_ok=True)
                STOP_REQ.write_text("pause\n", encoding="ascii")
        self._closing = True
        self._nv_recheck.set()
        self.win.destroy()


def main() -> int:
    enable_dpi_awareness()
    win = tk.Tk()
    LauncherApp(win)
    win.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
