"""Unified self-service dark-mode GUI launcher for LARP Custom Edition.

Designed so any user (even without CLI experience) can:
- Set and verify game-dir.txt (game_scarlett_master.exe + shaders.rpf)
- Check & fix NVIDIA shader heap (2048 MiB) and 4 GB global shader disk-cache cap
- Check & install Python `blake3` dependency if missing
- Run 10-phase offline shader/PSO precompilation + live progress monitor
- Manage saves, slots, portable backups, FPS cap, and launch Series X / Series S
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
import threading
import tkinter as tk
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
TOOLS_DEPS = TOOLS_PSO / "blake3_deps"
EVIDENCE = ROOT / "pattern-evidence"
PROGRESS_JSON = EVIDENCE / "progress.json"
CACHE_DIR = ROOT / "cache"
PIPELINES_DIR = CACHE_DIR / "pipelines"
SHADERS_DIR = CACHE_DIR / "shaders"
LARP_EXE = ROOT / "bin" / "larp.exe"
OPTIONS_INI = ROOT / "options.ini"
GAME_DIR_TXT = ROOT / "game-dir.txt"

STRINGS = {
    "pt": {
        "title": f"LARP {ROOT.name} | Launcher & Pré-Compilador",
        "subtitle": "Edição Pessoal Otimizada • Ryzen/NVIDIA • Sem suporte externo",
        "lang_btn": "English",
        "sec_env": "1. Ambiente, Pasta do Jogo & Driver NVIDIA",
        "browse": "Selecionar pasta...",
        "fix_nv": "Corrigir Limite 4 GB + Heap (Admin)",
        "install_b3": "Instalar blake3 (pip)",
        "sec_pre": "2. Pré-Compilador Offline de Shaders & PSOs (10 Fases)",
        "btn_all": "Pré-Compilar Tudo (10 Fases)",
        "btn_unseen": "Só Áreas Inéditas (Fases 8–10)",
        "btn_prog": "Abrir Janela Detalhada",
        "sec_play": "3. Jogar & Desempenho (options.ini)",
        "fps_lbl": "FPS alvo:",
        "btn_sx": "Jogar — Xbox Series X",
        "btn_ss": "Jogar — Xbox Series S",
        "btn_logs": "Abrir Pasta de Logs",
        "sec_save": "4. Saves & Configurações",
        "btn_sm": "Gerenciador de Saves",
        "btn_bak": "Backup Rápido Agora",
        "btn_port": "Exportar .zip Portátil (Outro PC)",
        "game_ok": "Jogo OK: {dir} (shaders.rpf encontrado)",
        "game_bad": "Pasta do jogo não configurada ou sem game_scarlett_master.exe / shaders.rpf",
        "b3_ok": "Python blake3: OK",
        "b3_miss": "Python blake3: AUSENTE (clique para instalar)",
        "nv_checking": "Driver NVIDIA: verificando...",
        "nv_ok": "NVIDIA: Heap 2048 MiB OK | Shader Cache: Ilimitado",
        "nv_warn": "NVIDIA ATENÇÃO: Cache global ainda em 4 GB (ou Heap < 2 GB) — clique em Corrigir!",
        "nv_none": "NVIDIA nv-profile indisponível ou sem GPU NVIDIA",
        "pre_idle": "Pronto (ocioso)",
        "pre_run": "Compilação em andamento: Fase {idx}/{tot} ({pct:.1f}%)",
        "pre_done": "Pré-compilação concluída! Cache selado ({manifest}).",
        "cache_line": "Cache: {blobs:,} blobs | {dxil:,} DXIL | {manifest}",
        "man_ok": "warm-manifest OK",
        "man_no": "sem warm-manifest ainda",
        "busy_warn": "Uma compilação ou jogo já está rodando. Aguarde concluir antes de iniciar outro.",
    },
    "en": {
        "title": f"LARP {ROOT.name} | Launcher & Precompiler",
        "subtitle": "Personal Optimized Edition • Windows NVIDIA • No external support",
        "lang_btn": "Português",
        "sec_env": "1. Environment, Game Folder & NVIDIA Driver",
        "browse": "Browse...",
        "fix_nv": "Fix 4 GB Cap + 2 GB Heap (Admin)",
        "install_b3": "Install blake3 (pip)",
        "sec_pre": "2. Offline Shader & PSO Precompiler (10 Phases)",
        "btn_all": "Precompile All (10 Phases)",
        "btn_unseen": "Unseen Areas Only (Phases 8–10)",
        "btn_prog": "Open Detailed Progress Window",
        "sec_play": "3. Play & Frame Cap (options.ini)",
        "fps_lbl": "Target FPS:",
        "btn_sx": "Play — Xbox Series X",
        "btn_ss": "Play — Xbox Series S",
        "btn_logs": "Open Logs Folder",
        "sec_save": "4. Saves & Settings",
        "btn_sm": "Open Save Manager",
        "btn_bak": "Quick Backup Now",
        "btn_port": "Export Portable .zip (Another PC)",
        "game_ok": "Game OK: {dir} (shaders.rpf found)",
        "game_bad": "Game folder not configured or missing game_scarlett_master.exe / shaders.rpf",
        "b3_ok": "Python blake3: OK",
        "b3_miss": "Python blake3: MISSING (click to install)",
        "nv_checking": "NVIDIA driver: checking...",
        "nv_ok": "NVIDIA: 2048 MiB Heap OK | Global Shader Cache: Unlimited",
        "nv_warn": "NVIDIA WARNING: Global Shader Cache still capped at 4 GB (or Heap < 2 GB) — click Fix!",
        "nv_none": "NVIDIA nv-profile unavailable or non-NVIDIA GPU",
        "pre_idle": "Ready (idle)",
        "pre_run": "Compiling now: Phase {idx}/{tot} ({pct:.1f}%)",
        "pre_done": "Precompilation finished! Cache ready ({manifest}).",
        "cache_line": "Cache: {blobs:,} blobs | {dxil:,} DXIL | {manifest}",
        "man_ok": "warm-manifest OK",
        "man_no": "no warm-manifest yet",
        "busy_warn": "A compilation or game session is already running. Wait for it to finish first.",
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
    OPTIONS_INI.write_text("\n".join(out) + "\n", encoding="utf-8")


def compiler_or_game_running() -> tuple[bool, bool]:
    """Return (compiler_running, larp_running)."""
    comp = False
    game = False
    try:
        out = subprocess.check_output(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='larp.exe' or Name='python.exe'\" | Select-Object Name, CommandLine | ConvertTo-Json -Compress",
            ],
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        low = out.lower()
        comp = "run_v123_compiler.py" in low
        game = "larp.exe" in low
    except Exception:
        pass
    return comp, game


class LauncherApp:
    def __init__(self, root_win: tk.Tk) -> None:
        self.win = root_win
        self.lang = "pt"
        self.nv_state = "checking"
        self.cached_blobs = 0
        self.cached_dxils = 0
        self.last_cache_scan = 0.0

        self.win.geometry("760x640")
        self.win.configure(bg="#14171d")
        self.win.resizable(True, False)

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

        body = tk.Frame(self.win, bg="#14171d", padx=16, pady=10)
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

        # 3. Play & FPS
        self.f_play = self.make_section(body)
        pl_row = tk.Frame(self.f_play, bg="#1b2029")
        pl_row.pack(fill="x")
        self.btn_sx = self.make_btn(pl_row, "#238636", lambda: self.launch_game(False))
        self.btn_sx.pack(side="left", padx=(0, 8))
        self.btn_ss = self.make_btn(pl_row, "#2ea043", lambda: self.launch_game(True))
        self.btn_ss.pack(side="left", padx=(0, 14))
        self.lbl_fps = tk.Label(pl_row, bg="#1b2029", fg="#e6edf3", font=("Segoe UI", 9))
        self.lbl_fps.pack(side="left", padx=(0, 6))
        self.fps_var = tk.StringVar(value=read_fps_cap())
        fps_menu = ttk.Combobox(pl_row, textvariable=self.fps_var, values=("30", "40", "60"), width=4, state="readonly")
        fps_menu.pack(side="left", padx=(0, 12))
        fps_menu.bind("<<ComboboxSelected>>", lambda _e: write_fps_cap(self.fps_var.get()))
        self.btn_logs = self.make_btn(pl_row, "#2b3240", self.open_logs)
        self.btn_logs.pack(side="right")

        # 4. Save Manager
        self.f_save = self.make_section(body)
        sv_row = tk.Frame(self.f_save, bg="#1b2029")
        sv_row.pack(fill="x")
        self.btn_sm = self.make_btn(sv_row, "#2b3240", lambda: self.run_cmd_file("Manage-Saves.cmd", allow_while_compile=True))
        self.btn_sm.pack(side="left", padx=(0, 8))
        self.btn_bak = self.make_btn(sv_row, "#2b3240", lambda: self.run_save_action("backup", "launcher"))
        self.btn_bak.pack(side="left", padx=(0, 8))
        self.btn_port = self.make_btn(sv_row, "#2b3240", lambda: self.run_save_action("export-portable"))
        self.btn_port.pack(side="left")

        self.apply_texts()
        threading.Thread(target=self.check_nvidia_async, daemon=True).start()
        self.poll_status()

    def make_section(self, parent: tk.Widget) -> tk.LabelFrame:
        lf = tk.LabelFrame(
            parent, bg="#1b2029", fg="#9db4cc", font=("Segoe UI", 10, "bold"),
            bd=1, relief="groove", padx=12, pady=8,
        )
        lf.pack(fill="x", pady=6)
        return lf

    def make_btn(self, parent: tk.Widget, color: str, cmd) -> tk.Button:
        return tk.Button(
            parent, bg=color, fg="#ffffff", activebackground="#3b4354", activeforeground="#ffffff",
            relief="flat", padx=10, pady=5, font=("Segoe UI", 9, "bold"), cursor="hand2", command=cmd,
        )

    def t(self, key: str) -> str:
        return STRINGS[self.lang][key]

    def toggle_lang(self) -> None:
        self.lang = "en" if self.lang == "pt" else "pt"
        self.apply_texts()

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
        self.lbl_fps.config(text=self.t("fps_lbl"))
        self.btn_sx.config(text=self.t("btn_sx"))
        self.btn_ss.config(text=self.t("btn_ss"))
        self.btn_logs.config(text=self.t("btn_logs"))
        self.f_save.config(text=self.t("sec_save"))
        self.btn_sm.config(text=self.t("btn_sm"))
        self.btn_bak.config(text=self.t("btn_bak"))
        self.btn_port.config(text=self.t("btn_port"))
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

        if self.nv_state == "ok":
            self.lbl_nv.config(text=self.t("nv_ok"), fg="#7ee787")
        elif self.nv_state == "warn":
            self.lbl_nv.config(text=self.t("nv_warn"), fg="#f0883e")
        elif self.nv_state == "none":
            self.lbl_nv.config(text=self.t("nv_none"), fg="#8b949e")
        else:
            self.lbl_nv.config(text=self.t("nv_checking"), fg="#9db4cc")

    def check_nvidia_async(self) -> None:
        if not LARP_EXE.is_file():
            self.nv_state = "none"
        else:
            try:
                out = subprocess.check_output(
                    [str(LARP_EXE), "nv-profile"],
                    stderr=subprocess.STDOUT,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                    timeout=8,
                )
                if "2048 MiB" in out and ("Unlimited" in out or "0xFFFFFFFF" in out):
                    self.nv_state = "ok"
                else:
                    self.nv_state = "warn"
            except Exception:
                self.nv_state = "none"
        self.win.after(0, self.refresh_env_labels)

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
            self.win.after(4000, lambda: threading.Thread(target=self.check_nvidia_async, daemon=True).start())

    def install_blake3(self) -> None:
        subprocess.Popen(["cmd", "/k", sys.executable, "-m", "pip", "install", "blake3"], cwd=ROOT)

    def run_cmd_file(self, name: str, allow_while_compile: bool = False) -> None:
        if not allow_while_compile:
            comp, game = compiler_or_game_running()
            if comp or game:
                messagebox.showwarning(self.t("title"), self.t("busy_warn"))
                return
        p = self.find_file(
            (name,),
            ("tools", "launcher", name),
            ("tools", "save-manager", name),
        )
        if p:
            subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=p.parent)

    def launch_game(self, series_s: bool) -> None:
        comp, game = compiler_or_game_running()
        if comp or game:
            messagebox.showwarning(self.t("title"), self.t("busy_warn"))
            return
        cmd_name = "series-s.cmd" if series_s else "series-x.cmd"
        p = ROOT / cmd_name
        if p.is_file():
            subprocess.Popen(["cmd", "/c", "start", "", str(p)], cwd=ROOT)

    def open_progress_window(self) -> None:
        prog = self.find_file(
            ("show_v123_progress.py",),
            ("tools", "pso-precompiler", "show_v123_progress.py"),
        )
        if prog:
            pyw = Path(sys.executable).with_name("pythonw.exe")
            runner = str(pyw if pyw.is_file() else sys.executable)
            subprocess.Popen([runner, str(prog)], cwd=ROOT)

    def open_logs(self) -> None:
        logs = ROOT / "logs"
        logs.mkdir(exist_ok=True)
        os.startfile(str(logs))

    def run_save_action(self, action: str, label: str = "") -> None:
        ps1 = ROOT / "tools" / "save-manager" / "manage_saves.ps1"
        if not ps1.is_file():
            return
        args = ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps1), "-LarpRoot", str(ROOT), "-Action", action]
        if label:
            args += ["-Label", label]
        out = subprocess.check_output(args, stderr=subprocess.STDOUT, text=True, creationflags=subprocess.CREATE_NO_WINDOW)
        messagebox.showinfo(self.t("title"), out.strip()[-600:])

    def poll_status(self) -> None:
        import time
        now = time.monotonic()
        if now - self.last_cache_scan >= 6.0:
            self.cached_blobs = count_blobs_quick()
            self.cached_dxils = count_dxils_quick()
            self.last_cache_scan = now

        man = self.t("man_ok") if has_warm_manifest() else self.t("man_no")
        self.lbl_cache.config(text=self.t("cache_line").format(blobs=self.cached_blobs, dxil=self.cached_dxils, manifest=man))

        comp_running, game_running = compiler_or_game_running()
        if PROGRESS_JSON.is_file():
            try:
                info = json.loads(PROGRESS_JSON.read_text(encoding="utf-8"))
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
                if q_tot > 0 and rem is not None and b_span > 0:
                    done_eff = done + int(b_span * max(0, q_tot - int(rem)) / q_tot)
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
        self.win.after(2500, self.poll_status)


def main() -> int:
    win = tk.Tk()
    LauncherApp(win)
    win.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
