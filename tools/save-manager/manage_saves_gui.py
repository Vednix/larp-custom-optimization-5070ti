"""Graphical Save, Checkpoint & Config Manager for LARP / GTA VI.

Dark-mode tkinter GUI designed for fast checkpoint creation ("chaos / sandbox mode"),
1-click rollback, named save slots, .zip backups, and portable export/import.
100% compatible with manage_saves.ps1 bundle format (larp-save-bundle-v1).
Zero external dependencies (Python standard library only).
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import locale
import os
import re
import shutil
import subprocess
import sys
import tkinter as tk
import zipfile
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, simpledialog, ttk

TITLE_ID = "7952987A"

CONFIG_REL_FILES = (
    f"data\\{TITLE_ID}\\settings.ini",
    f"data\\{TITLE_ID}\\menu_style.ini",
    "options.ini",
    "controls.ini",
)
CONFIG_REL_DIRS = (
    f"data\\{TITLE_ID}\\storage\\settings",
)
EXPORT_EXTRA_FILES = (
    "game-dir.txt",
)

# Dark theme palette matching larp_launcher.py
BG_MAIN = "#11151c"
BG_CARD = "#1b2029"
BG_FIELD = "#232a36"
BG_BTN = "#2b3240"
BG_BTN_HOVER = "#363f52"
BG_ACCENT = "#1f6feb"
BG_GREEN = "#1e7e52"
BG_AMBER = "#9e6a03"
BG_RED = "#a62b2b"
FG_MAIN = "#e6edf3"
FG_MUTED = "#8b949e"
FG_GREEN = "#58d8b0"
FG_AMBER = "#f0b956"
FG_RED = "#ff6b6b"
BORDER = "#2d3544"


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


# Non-blocking Win32 Toolhelp32 process check
class _PROCESSENTRY32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_void_p),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", ctypes.c_long),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    ]


def is_larp_running() -> bool:
    if os.name != "nt":
        return False
    TH32CS_SNAPPROCESS = 0x00000002
    k32 = ctypes.windll.kernel32
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    snap = k32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snap == wintypes.HANDLE(-1).value or not snap:
        return False
    try:
        entry = _PROCESSENTRY32W()
        entry.dwSize = ctypes.sizeof(_PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(entry))
        while ok:
            if entry.szExeFile.lower() == "larp.exe":
                return True
            ok = k32.Process32NextW(snap, ctypes.byref(entry))
        return False
    finally:
        k32.CloseHandle(snap)


def detect_default_lang(root: Path) -> str:
    prefs_path = root / "pattern-evidence" / "launcher_prefs.json"
    if prefs_path.is_file():
        try:
            prefs = json.loads(prefs_path.read_text(encoding="utf-8"))
            lang = prefs.get("lang", "auto")
            if lang in ("pt", "en"):
                return lang
        except Exception:
            pass
    try:
        loc = (locale.getlocale()[0] or "").lower()
    except Exception:
        loc = ""
    return "pt" if loc.startswith("pt") else "en"


STRINGS: dict[str, dict[str, str]] = {
    "pt": {
        "win_title": "LARP Save & Checkpoint Manager — {root}",
        "subtitle": "Gerenciador de Saves, Checkpoints (Modo Baderna) e Backups • GTA VI",
        "status_closed": "● Jogo fechado (seguro para alterar saves)",
        "status_running": "▲ larp.exe EM EXECUÇÃO — feche o jogo antes de restaurar ou trocar de save!",
        "lang_lbl": "Idioma:",
        "active_card": "Save Ativo Agora",
        "active_empty": "Nenhum save ativo encontrado em data\\7952987A\\saves\\",
        "active_summary": "Save principal: {main}   |   Containers: {count}   |   Tamanho: {kb:.1f} KB   |   Atualizado: {mtime}",
        "btn_quick_cp": "📌 Criar Checkpoint Rápido",
        "btn_quick_back": "↩ Voltar Último Checkpoint",
        "btn_export": "📦 Exportar Portátil (.zip)",
        "btn_import": "📥 Importar .zip",
        "btn_open_saves": "📂 Pasta Saves",
        "btn_refresh": "↻ Atualizar",
        "tab_slots": "📌 Checkpoints & Slots ({n})",
        "tab_backups": "🗂 Backups .zip ({n})",
        "tab_configs": "⚙ Configurações & Reset",
        "col_name": "Nome",
        "col_version": "Save / Versão",
        "col_date": "Data / Hora",
        "col_size": "Tamanho",
        "col_scope": "Conteúdo / Tipo",
        "scope_label": "Ao carregar/restaurar:",
        "scope_saves_only": "Só Saves (mantém configs F10 atuais — recomendado p/ baderna)",
        "scope_all": "Saves + Configurações (F10, options.ini, controles)",
        "btn_slot_save": "💾 Salvar Atual em Slot...",
        "btn_slot_update": "🔄 Atualizar Slot Selecionado",
        "btn_slot_load": "▶ Carregar Slot Selecionado",
        "btn_slot_new": "✨ Novo Slot Zerado",
        "btn_slot_rename": "✏ Renomear",
        "btn_slot_del": "🗑 Excluir",
        "btn_bak_new": "💾 Novo Backup .zip",
        "btn_bak_restore": "↩ Restaurar Backup Selecionado",
        "btn_bak_del": "🗑 Excluir .zip",
        "btn_open_bak": "📂 Pasta Backups",
        "chk_show_auto": "Mostrar backups automáticos de segurança (auto-safety)",
        "cfg_files_hdr": "Arquivos de Configuração Ativos",
        "cfg_f10_hdr": "Opções F10 não-padrão em settings.ini",
        "btn_reset_cfg": "↺ Redefinir Apenas Configs (cria backup antes)",
        "btn_reset_saves": "⚠ Zerar Apenas Save Atual (cria backup antes)",
        "err_running": "larp.exe está em execução!\n\nFeche o jogo completamente antes de restaurar, trocar ou zerar saves.",
        "err_select": "Selecione um item na lista primeiro.",
        "err_invalid_name": "Nome inválido. Use apenas letras, números, hífen (-), underline (_) ou ponto (.).",
        "prompt_cp_title": "Criar Checkpoint Rápido",
        "prompt_cp_msg": "Nome do checkpoint (ex: antes-da-baderna, missao-praia):",
        "prompt_slot_title": "Salvar em Slot",
        "prompt_slot_msg": "Nome do slot (letras, números, _ ou -):",
        "prompt_new_slot_title": "Novo Slot Zerado",
        "prompt_new_slot_msg": "Nome do novo slot limpo (um backup do save atual será criado antes):",
        "prompt_rename_title": "Renomear Slot",
        "prompt_rename_msg": "Novo nome para o slot '{old}':",
        "prompt_bak_title": "Criar Backup .zip",
        "prompt_bak_msg": "Etiqueta opcional para o arquivo .zip (deixe vazio para só data/hora):",
        "confirm_load_slot": "Carregar o checkpoint/slot '{name}'?\n\nSave dentro do slot: {ver}\nModo: {mode}\n\nUm backup de segurança automático do save atual será salvo em backups\\ antes de aplicar.",
        "confirm_restore_bak": "Restaurar o backup '{name}'?\n\nSave dentro do .zip: {ver}\nModo: {mode}\n\nUm backup de segurança automático do save atual será salvo em backups\\ antes de aplicar.",
        "confirm_update_slot": "Sobrescrever o slot '{name}' com o save ativo atual ({cur})?\n\nUm backup de segurança do slot anterior será salvo em backups\\.",
        "confirm_del_slot": "Excluir permanentemente o slot '{name}'?\n(Seus backups em backups\\ continuam intactos.)",
        "confirm_del_bak": "Excluir permanentemente o arquivo '{name}'?",
        "confirm_new_slot": "Criar e ativar o slot zerado '{name}'?\n\nA pasta saves\\ ficará limpa para um novo jogo. Seu progresso atual será salvo em backup automático antes.",
        "confirm_reset_cfg": "Redefinir settings.ini, controls.ini, menu_style.ini, settings.xml e options.ini para o padrão?\n\nUm backup automático será criado antes.",
        "confirm_reset_saves": "ATENÇÃO: Zerar a pasta de saves ativos?\n\nUm backup de segurança automático será salvo em backups\\ antes.",
        "no_cp_yet": "Nenhum checkpoint criado ainda.\n\nClique em 'Criar Checkpoint Rápido' antes de começar a baderna!",
        "footer_ready": "Pronto. Dica: clique em 'Criar Checkpoint Rápido' antes de fazer baderna e use 'Voltar Último Checkpoint' para desfazer.",
        "footer_cp_ok": "Checkpoint '{name}' salvo ({ver})!",
        "footer_load_ok": "Slot '{name}' restaurado ({mode})! Backup de segurança salvo em {safety}.",
        "footer_bak_ok": "Backup criado: {name} ({kb:.1f} KB)",
        "footer_rest_ok": "Backup '{name}' restaurado ({mode})! Backup de segurança: {safety}.",
        "footer_export_ok": "Pacote portátil exportado para: {path}",
        "footer_del_ok": "Removido: {name}",
        "footer_reset_ok": "Redefinição concluída ({what}). Backup de segurança: {safety}.",
        "type_auto": "Auto-Safety",
        "type_portable": "Portátil",
        "type_manual": "Manual",
        "inc_saves_cfg": "Saves + Configs",
        "inc_saves_only": "Só Saves",
        "inc_empty": "Vazio / Novo",
        "hint_dbl": "Dica: dê duplo clique em qualquer checkpoint ou backup para restaurar rapidamente.",
    },
    "en": {
        "win_title": "LARP Save & Checkpoint Manager — {root}",
        "subtitle": "Save, Checkpoint (Sandbox / Chaos Rollback) & Backup Manager • GTA VI",
        "status_closed": "● Game closed (safe to manage saves)",
        "status_running": "▲ larp.exe IS RUNNING — close the game before restoring or switching saves!",
        "lang_lbl": "Language:",
        "active_card": "Active Save Right Now",
        "active_empty": "No active save found in data\\7952987A\\saves\\",
        "active_summary": "Main save: {main}   |   Containers: {count}   |   Size: {kb:.1f} KB   |   Updated: {mtime}",
        "btn_quick_cp": "📌 Quick Checkpoint",
        "btn_quick_back": "↩ Rollback Last Checkpoint",
        "btn_export": "📦 Export Portable (.zip)",
        "btn_import": "📥 Import .zip",
        "btn_open_saves": "📂 Saves Folder",
        "btn_refresh": "↻ Refresh",
        "tab_slots": "📌 Checkpoints & Slots ({n})",
        "tab_backups": "🗂 Backups .zip ({n})",
        "tab_configs": "⚙ Configs & Reset",
        "col_name": "Name",
        "col_version": "Save / Version",
        "col_date": "Date / Time",
        "col_size": "Size",
        "col_scope": "Contents / Type",
        "scope_label": "When loading/restoring:",
        "scope_saves_only": "Saves Only (keeps current F10 configs — best for rollback)",
        "scope_all": "Saves + Configs (F10, options.ini, controls)",
        "btn_slot_save": "💾 Save Current to Slot...",
        "btn_slot_update": "🔄 Overwrite Selected Slot",
        "btn_slot_load": "▶ Load Selected Slot",
        "btn_slot_new": "✨ New Clean Slot",
        "btn_slot_rename": "✏ Rename",
        "btn_slot_del": "🗑 Delete",
        "btn_bak_new": "💾 Create Backup .zip",
        "btn_bak_restore": "↩ Restore Selected Backup",
        "btn_bak_del": "🗑 Delete .zip",
        "btn_open_bak": "📂 Backups Folder",
        "chk_show_auto": "Show automatic safety backups (auto-safety)",
        "cfg_files_hdr": "Active Configuration Files",
        "cfg_f10_hdr": "Non-default F10 tweaks in settings.ini",
        "btn_reset_cfg": "↺ Reset Configs Only (auto-backup first)",
        "btn_reset_saves": "⚠ Clear Active Saves Only (auto-backup first)",
        "err_running": "larp.exe is currently running!\n\nClose the game completely before restoring, switching, or resetting saves.",
        "err_select": "Select an item from the list first.",
        "err_invalid_name": "Invalid name. Use only letters, digits, hyphen (-), underscore (_) or dot (.).",
        "prompt_cp_title": "Create Quick Checkpoint",
        "prompt_cp_msg": "Checkpoint name (e.g. before-chaos, beach-mission):",
        "prompt_slot_title": "Save to Slot",
        "prompt_slot_msg": "Slot name (letters, digits, _ or -):",
        "prompt_new_slot_title": "New Clean Slot",
        "prompt_new_slot_msg": "Name for the fresh clean slot (current save will be backed up first):",
        "prompt_rename_title": "Rename Slot",
        "prompt_rename_msg": "New name for slot '{old}':",
        "prompt_bak_title": "Create Backup .zip",
        "prompt_bak_msg": "Optional label for the .zip file (leave blank for timestamp only):",
        "confirm_load_slot": "Load checkpoint/slot '{name}'?\n\nSave inside slot: {ver}\nMode: {mode}\n\nAn automatic safety backup of your current save will be saved in backups\\ first.",
        "confirm_restore_bak": "Restore backup '{name}'?\n\nSave inside .zip: {ver}\nMode: {mode}\n\nAn automatic safety backup of your current save will be saved in backups\\ first.",
        "confirm_update_slot": "Overwrite slot '{name}' with active save ({cur})?\n\nA safety backup of the previous slot will be saved in backups\\.",
        "confirm_del_slot": "Permanently delete slot '{name}'?\n(Your backups in backups\\ remain intact.)",
        "confirm_del_bak": "Permanently delete '{name}'?",
        "confirm_new_slot": "Create and activate fresh clean slot '{name}'?\n\nYour active saves\\ folder will be cleared for a new game after creating a safety backup.",
        "confirm_reset_cfg": "Reset settings.ini, controls.ini, menu_style.ini, settings.xml and options.ini to defaults?\n\nAn automatic backup will be created first.",
        "confirm_reset_saves": "WARNING: Clear the active saves folder?\n\nAn automatic safety backup will be saved in backups\\ first.",
        "no_cp_yet": "No checkpoints created yet.\n\nClick 'Quick Checkpoint' before messing around!",
        "footer_ready": "Ready. Tip: click 'Quick Checkpoint' before chaos mode, then 'Rollback Last Checkpoint' anytime.",
        "footer_cp_ok": "Checkpoint '{name}' saved ({ver})!",
        "footer_load_ok": "Slot '{name}' restored ({mode})! Safety backup: {safety}.",
        "footer_bak_ok": "Backup created: {name} ({kb:.1f} KB)",
        "footer_rest_ok": "Backup '{name}' restored ({mode})! Safety backup: {safety}.",
        "footer_export_ok": "Portable package exported to: {path}",
        "footer_del_ok": "Deleted: {name}",
        "footer_reset_ok": "Reset completed ({what}). Safety backup: {safety}.",
        "type_auto": "Auto-Safety",
        "type_portable": "Portable",
        "type_manual": "Manual",
        "inc_saves_cfg": "Saves + Configs",
        "inc_saves_only": "Saves Only",
        "inc_empty": "Empty / Fresh",
        "hint_dbl": "Tip: double-click any checkpoint or backup to restore it quickly.",
    },
}


# ---------------- Save inspection & file operations ----------------

_CONTAINER_RE = re.compile(r"([A-Za-z0-9_]+)~[0-9a-fA-F]+[/\\](v\d+)[/\\]")


def summarize_containers_from_paths(paths: list[str]) -> tuple[str, dict[str, str]]:
    """Extract container -> highest version (e.g. {'SARC0015': 'v176', 'Player': 'v35'})."""
    found: dict[str, int] = {}
    for p in paths:
        m = _CONTAINER_RE.search(p)
        if m:
            cname, ver = m.group(1), int(m.group(2)[1:])
            if cname not in found or ver > found[cname]:
                found[cname] = ver
    versions = {k: f"v{v}" for k, v in sorted(found.items())}
    if not versions:
        return "—", {}
    # Pick primary story save (highest-version SARC*, especially SARC0015)
    sarcs = [(k, found[k]) for k in found if k.upper().startswith("SARC")]
    if sarcs:
        sarcs.sort(key=lambda x: (x[1], x[0]), reverse=True)
        primary = f"{sarcs[0][0]} v{sarcs[0][1]}"
        extra = [f"{k} v{v}" for k, v in sarcs[1:] if v > 1]
        if "Player" in versions:
            extra.append(f"Player {versions['Player']}")
        return (f"{primary} ({', '.join(extra)})" if extra else primary), versions
    first_k = next(iter(versions))
    return f"{first_k} {versions[first_k]}", versions


def inspect_dir_saves(saves_dir: Path) -> tuple[str, int, int, float]:
    """Return (summary, container_count, total_bytes, latest_mtime)."""
    if not saves_dir.is_dir():
        return "—", 0, 0, 0.0
    rel_paths: list[str] = []
    total_bytes = 0
    latest_mt = 0.0
    for f in saves_dir.rglob("*"):
        if f.is_file():
            rel_paths.append(str(f.relative_to(saves_dir)))
            st = f.stat()
            total_bytes += st.st_size
            if st.st_mtime > latest_mt:
                latest_mt = st.st_mtime
    summary, versions = summarize_containers_from_paths(rel_paths)
    return summary, len(versions), total_bytes, latest_mt


def inspect_zip_bundle(zip_path: Path) -> tuple[str, bool, bool]:
    """Return (save_summary, has_saves, has_configs)."""
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            names = zf.namelist()
    except Exception:
        return "ZIP inválido", False, False
    norm = [n.replace("/", "\\") for n in names]
    has_saves = any(f"data\\{TITLE_ID.lower()}\\saves\\" in n.lower() or "\\saves\\" in n.lower() for n in norm)
    has_cfg = any(
        n.lower().endswith(("settings.ini", "options.ini", "controls.ini", "settings.xml"))
        for n in norm
    )
    summary, _ = summarize_containers_from_paths(norm)
    return summary, has_saves, has_cfg


def dir_size_and_mtime(root: Path) -> tuple[int, float]:
    total = 0
    latest = root.stat().st_mtime if root.exists() else 0.0
    if root.is_dir():
        for f in root.rglob("*"):
            if f.is_file():
                st = f.stat()
                total += st.st_size
                if st.st_mtime > latest:
                    latest = st.st_mtime
    return total, latest


def copy_tree_overwrite(src: Path, dst: Path) -> bool:
    if not src.exists():
        return False
    if src.is_dir():
        dst.mkdir(parents=True, exist_ok=True)
        for item in src.rglob("*"):
            rel = item.relative_to(src)
            target = dst / rel
            if item.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(item, target)
        return True
    dst.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst)
    return True


def fmt_dt(ts: float) -> str:
    if ts <= 0:
        return "—"
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


def sanitize_tag(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]", "_", text.strip())


class SaveEngine:
    """Backend 100% compatible with manage_saves.ps1 (larp-save-bundle-v1)."""

    def __init__(self, root: Path) -> None:
        self.root = root
        self.data_title = root / "data" / TITLE_ID
        self.saves_dir = self.data_title / "saves"
        self.storage_settings_dir = self.data_title / "storage" / "settings"
        self.backups_dir = root / "backups"
        self.slots_dir = root / "save-slots"

    def _export_bundle_to_dir(self, target_dir: Path, scope: str = "all", include_game_dir: bool = True) -> list[str]:
        target_dir.mkdir(parents=True, exist_ok=True)
        copied: list[str] = []
        if scope in ("all", "saves"):
            if self.saves_dir.is_dir() and any(self.saves_dir.rglob("*")):
                copy_tree_overwrite(self.saves_dir, target_dir / "data" / TITLE_ID / "saves")
                copied.append(f"data\\{TITLE_ID}\\saves")
        if scope in ("all", "configs"):
            rels = list(CONFIG_REL_FILES) + list(CONFIG_REL_DIRS)
            if include_game_dir:
                rels += list(EXPORT_EXTRA_FILES)
            for rel in rels:
                src = self.root / rel
                if src.exists():
                    copy_tree_overwrite(src, target_dir / rel)
                    copied.append(rel)
        meta = {
            "format": "larp-save-bundle-v1",
            "title_id": TITLE_ID,
            "created_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "source_root": str(self.root),
            "scope": scope,
            "items": copied,
        }
        (target_dir / "bundle-manifest.json").write_text(
            json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8"
        )
        return copied

    def _zip_dir(self, src_dir: Path, out_zip: Path) -> None:
        out_zip.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, strict_timestamps=False) as zf:
            for f in sorted(src_dir.rglob("*")):
                if f.is_file():
                    zf.write(f, f.relative_to(src_dir))

    def create_backup(self, tag: str = "", scope: str = "all") -> Path:
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        safe = sanitize_tag(tag)
        prefix = f"{safe}-" if safe else ""
        zip_path = self.backups_dir / f"{prefix}{stamp}.zip"
        tmp = self.backups_dir / f"_staging_{stamp}_{os.getpid()}"
        try:
            self._export_bundle_to_dir(tmp, scope=scope)
            self._zip_dir(tmp, zip_path)
            return zip_path
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)

    def export_portable(self, out_zip: Path) -> Path:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp = self.backups_dir / f"_portable_{stamp}_{os.getpid()}"
        self.backups_dir.mkdir(parents=True, exist_ok=True)
        try:
            copied = self._export_bundle_to_dir(tmp, scope="all")
            readme = (
                "====================================================================\n"
                " Pacote Portatil de Save + Configuracoes - LARP / GTA VI\n"
                f" Criado em: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
                "====================================================================\n\n"
                "COMO LEVAR PARA OUTRO PC:\n"
                "1. Abra o Save Manager (Manage-Saves.cmd) no outro PC com o jogo fechado.\n"
                "2. Clique em 'Importar .zip' e selecione este arquivo.\n"
                "3. Seu game-dir.txt local no outro PC sera preservado automaticamente.\n\n"
                f"Conteudo incluido: {', '.join(copied)}\n"
            )
            (tmp / "LEIA-ME-PORTATIL.txt").write_text(readme, encoding="utf-8")
            self._zip_dir(tmp, out_zip)
            return out_zip
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)

    def _apply_from_dir(self, src_dir: Path, scope: str = "saves") -> int:
        applied = 0
        if scope in ("all", "saves"):
            bak_saves = src_dir / "data" / TITLE_ID / "saves"
            if bak_saves.is_dir():
                if self.saves_dir.exists():
                    shutil.rmtree(self.saves_dir)
                copy_tree_overwrite(bak_saves, self.saves_dir)
                applied += 1
            else:
                # Fresh/empty slot: clear active saves
                if self.saves_dir.exists():
                    shutil.rmtree(self.saves_dir)
                self.saves_dir.mkdir(parents=True, exist_ok=True)
                applied += 1
        if scope in ("all", "configs"):
            # Never overwrite game-dir.txt!
            for rel in list(CONFIG_REL_FILES) + list(CONFIG_REL_DIRS):
                s = src_dir / rel
                if s.exists():
                    d = self.root / rel
                    if d.is_dir():
                        shutil.rmtree(d)
                    copy_tree_overwrite(s, d)
                    applied += 1
        return applied

    def restore_zip(self, zip_path: Path, scope: str = "saves") -> Path:
        safety = self.create_backup(tag="auto-safety-before-restore", scope="all")
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        tmp = self.backups_dir / f"_restore_{stamp}_{os.getpid()}"
        try:
            with zipfile.ZipFile(zip_path, "r") as zf:
                zf.extractall(tmp)
            self._apply_from_dir(tmp, scope=scope)
            return safety
        finally:
            if tmp.exists():
                shutil.rmtree(tmp, ignore_errors=True)

    def save_slot(self, slot_name: str, scope: str = "all") -> Path | None:
        self.slots_dir.mkdir(parents=True, exist_ok=True)
        dst = self.slots_dir / slot_name
        safety = None
        if dst.exists():
            # Backup the old slot before overwriting
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            self.backups_dir.mkdir(parents=True, exist_ok=True)
            safety = self.backups_dir / f"auto-safety-overwrite-slot-{sanitize_tag(slot_name)}-{stamp}.zip"
            self._zip_dir(dst, safety)
            shutil.rmtree(dst)
        self._export_bundle_to_dir(dst, scope=scope, include_game_dir=False)
        return safety

    def load_slot(self, slot_name: str, scope: str = "saves") -> Path:
        src = self.slots_dir / slot_name
        if not src.is_dir():
            raise FileNotFoundError(f"Slot not found: {slot_name}")
        safety = self.create_backup(tag=f"auto-safety-before-load-slot-{sanitize_tag(slot_name)}", scope="all")
        self._apply_from_dir(src, scope=scope)
        return safety

    def new_clean_slot(self, slot_name: str) -> Path:
        safety = self.create_backup(tag=f"auto-safety-before-new-slot-{sanitize_tag(slot_name)}", scope="saves")
        if self.saves_dir.exists():
            shutil.rmtree(self.saves_dir)
        self.saves_dir.mkdir(parents=True, exist_ok=True)
        dst = self.slots_dir / slot_name
        if dst.exists():
            shutil.rmtree(dst)
        self._export_bundle_to_dir(dst, scope="all", include_game_dir=False)
        return safety

    def rename_slot(self, old_name: str, new_name: str) -> None:
        src = self.slots_dir / old_name
        dst = self.slots_dir / new_name
        if dst.exists():
            raise FileExistsError(f"Slot '{new_name}' already exists.")
        src.rename(dst)

    def delete_slot(self, slot_name: str) -> None:
        dst = self.slots_dir / slot_name
        if dst.is_dir():
            shutil.rmtree(dst)

    def reset(self, what: str) -> Path:
        safety = self.create_backup(tag=f"auto-safety-before-reset-{what}", scope="all")
        if what in ("saves", "all"):
            if self.saves_dir.exists():
                shutil.rmtree(self.saves_dir)
            self.saves_dir.mkdir(parents=True, exist_ok=True)
        if what in ("configs", "all"):
            for rel in (
                f"data\\{TITLE_ID}\\settings.ini",
                f"data\\{TITLE_ID}\\menu_style.ini",
                f"data\\{TITLE_ID}\\storage\\settings",
                "controls.ini",
            ):
                p = self.root / rel
                if p.is_dir():
                    shutil.rmtree(p)
                elif p.is_file():
                    p.unlink()
            (self.root / "options.ini").write_text(
                "; What series-x.cmd and series-s.cmd start the game with: read at each launch.\n"
                "frame_rate = 60\n"
                "stream_budget = default\n",
                encoding="utf-8",
            )
        return safety


# ---------------- Graphical User Interface ----------------

class SaveManagerApp:
    def __init__(self, root_tk: tk.Tk, larp_root: Path) -> None:
        self.tk = root_tk
        self.engine = SaveEngine(larp_root)
        self.lang = detect_default_lang(larp_root)
        self.game_running = False
        self.latest_slot_name: str | None = None
        self._slot_meta: dict[str, dict] = {}
        self._bak_meta: dict[str, dict] = {}

        self.tk.configure(bg=BG_MAIN)
        self.tk.geometry("1040x720")
        self.tk.minsize(900, 620)

        self._setup_styles()
        self._build_ui()
        self.apply_i18n()
        self.refresh_all()
        self._poll_game_state()

    def t(self, key: str, **kwargs) -> str:
        text = STRINGS.get(self.lang, STRINGS["en"]).get(key, STRINGS["en"].get(key, key))
        return text.format(**kwargs) if kwargs else text

    def _setup_styles(self) -> None:
        st = ttk.Style()
        try:
            st.theme_use("clam")
        except Exception:
            pass
        st.configure("Dark.TNotebook", background=BG_MAIN, borderwidth=0)
        st.configure(
            "Dark.TNotebook.Tab",
            background=BG_BTN,
            foreground=FG_MUTED,
            padding=(14, 7),
            font=("Segoe UI", 10, "bold"),
            borderwidth=0,
        )
        st.map(
            "Dark.TNotebook.Tab",
            background=[("selected", BG_CARD), ("active", BG_BTN_HOVER)],
            foreground=[("selected", FG_MAIN)],
        )
        st.configure(
            "Dark.Treeview",
            background=BG_FIELD,
            fieldbackground=BG_FIELD,
            foreground=FG_MAIN,
            rowheight=28,
            borderwidth=0,
            font=("Segoe UI", 9),
        )
        st.configure(
            "Dark.Treeview.Heading",
            background=BG_BTN,
            foreground=FG_MAIN,
            relief="flat",
            font=("Segoe UI", 9, "bold"),
            padding=(6, 5),
        )
        st.map(
            "Dark.Treeview",
            background=[("selected", "#264f78")],
            foreground=[("selected", "#ffffff")],
        )
        st.configure(
            "Dark.TCombobox",
            fieldbackground=BG_FIELD,
            background=BG_BTN,
            foreground=FG_MAIN,
            arrowcolor=FG_MAIN,
        )

    def _btn(
        self,
        parent: tk.Widget,
        bg: str,
        cmd,
        padx: int = 12,
        pady: int = 6,
        bold: bool = False,
    ) -> tk.Button:
        b = tk.Button(
            parent,
            text="",
            command=cmd,
            bg=bg,
            fg="#ffffff",
            activebackground=BG_BTN_HOVER,
            activeforeground="#ffffff",
            relief="flat",
            cursor="hand2",
            padx=padx,
            pady=pady,
            font=("Segoe UI", 9, "bold" if bold else "normal"),
        )
        return b

    def _build_ui(self) -> None:
        # Header
        hdr = tk.Frame(self.tk, bg=BG_MAIN, padx=16, pady=10)
        hdr.pack(fill="x")

        hdr_left = tk.Frame(hdr, bg=BG_MAIN)
        hdr_left.pack(side="left", fill="x", expand=True)
        self.lbl_title = tk.Label(
            hdr_left, text="", bg=BG_MAIN, fg=FG_MAIN, font=("Segoe UI", 15, "bold"), anchor="w"
        )
        self.lbl_title.pack(fill="x")
        self.lbl_sub = tk.Label(
            hdr_left, text="", bg=BG_MAIN, fg=FG_MUTED, font=("Segoe UI", 9), anchor="w"
        )
        self.lbl_sub.pack(fill="x")

        hdr_right = tk.Frame(hdr, bg=BG_MAIN)
        hdr_right.pack(side="right", anchor="n")
        self.lbl_lang = tk.Label(hdr_right, text="", bg=BG_MAIN, fg=FG_MUTED, font=("Segoe UI", 9))
        self.lbl_lang.pack(side="left", padx=(0, 6))
        self.lang_var = tk.StringVar(value="Português" if self.lang == "pt" else "English")
        self.lang_cb = ttk.Combobox(
            hdr_right,
            textvariable=self.lang_var,
            values=["Português", "English"],
            state="readonly",
            width=11,
            style="Dark.TCombobox",
        )
        self.lang_cb.pack(side="left")
        self.lang_cb.bind("<<ComboboxSelected>>", self._on_lang_change)

        # Live game status banner
        self.status_bar = tk.Frame(self.tk, bg=BG_CARD, padx=14, pady=7, highlightthickness=1, highlightbackground=BORDER)
        self.status_bar.pack(fill="x", padx=16, pady=(0, 10))
        self.lbl_game_status = tk.Label(
            self.status_bar, text="", bg=BG_CARD, fg=FG_GREEN, font=("Segoe UI", 9, "bold"), anchor="w"
        )
        self.lbl_game_status.pack(side="left", fill="x", expand=True)
        self.btn_refresh = self._btn(self.status_bar, BG_BTN, self.refresh_all, padx=10, pady=3)
        self.btn_refresh.pack(side="right")

        # Active Save Card + 1-click Checkpoint / Chaos Rollback Strip
        self.active_card = tk.LabelFrame(
            self.tk,
            text="",
            bg=BG_CARD,
            fg=FG_GREEN,
            font=("Segoe UI", 10, "bold"),
            padx=12,
            pady=10,
            bd=1,
            relief="solid",
            highlightbackground=BORDER,
        )
        self.active_card.pack(fill="x", padx=16, pady=(0, 10))

        self.lbl_active_info = tk.Label(
            self.active_card, text="", bg=BG_CARD, fg=FG_MAIN, font=("Segoe UI", 10), anchor="w"
        )
        self.lbl_active_info.pack(fill="x", pady=(0, 8))

        qrow = tk.Frame(self.active_card, bg=BG_CARD)
        qrow.pack(fill="x")
        self.btn_quick_cp = self._btn(qrow, BG_GREEN, self.on_quick_checkpoint, padx=14, pady=7, bold=True)
        self.btn_quick_cp.pack(side="left", padx=(0, 8))
        self.btn_quick_back = self._btn(qrow, BG_ACCENT, self.on_rollback_last_cp, padx=14, pady=7, bold=True)
        self.btn_quick_back.pack(side="left", padx=(0, 8))
        self.btn_export = self._btn(qrow, BG_BTN, self.on_export_portable, padx=11, pady=7)
        self.btn_export.pack(side="left", padx=(0, 6))
        self.btn_import = self._btn(qrow, BG_BTN, self.on_import_zip, padx=11, pady=7)
        self.btn_import.pack(side="left", padx=(0, 6))
        self.btn_open_saves = self._btn(qrow, BG_BTN, self.on_open_saves_dir, padx=11, pady=7)
        self.btn_open_saves.pack(side="right")

        # Restore scope bar (shared for Slots & Backups)
        scope_bar = tk.Frame(self.tk, bg=BG_MAIN, padx=16, pady=2)
        scope_bar.pack(fill="x")
        self.lbl_scope = tk.Label(scope_bar, text="", bg=BG_MAIN, fg=FG_MUTED, font=("Segoe UI", 9, "bold"))
        self.lbl_scope.pack(side="left", padx=(0, 8))
        self.scope_var = tk.StringVar(value="saves")
        self.rb_saves = tk.Radiobutton(
            scope_bar,
            text="",
            variable=self.scope_var,
            value="saves",
            bg=BG_MAIN,
            fg=FG_MAIN,
            selectcolor=BG_FIELD,
            activebackground=BG_MAIN,
            activeforeground=FG_MAIN,
            font=("Segoe UI", 9),
        )
        self.rb_saves.pack(side="left", padx=(0, 14))
        self.rb_all = tk.Radiobutton(
            scope_bar,
            text="",
            variable=self.scope_var,
            value="all",
            bg=BG_MAIN,
            fg=FG_MAIN,
            selectcolor=BG_FIELD,
            activebackground=BG_MAIN,
            activeforeground=FG_MAIN,
            font=("Segoe UI", 9),
        )
        self.rb_all.pack(side="left")

        # Notebook Tabs
        self.nb = ttk.Notebook(self.tk, style="Dark.TNotebook")
        self.nb.pack(fill="both", expand=True, padx=16, pady=(6, 6))

        # --- TAB 1: SLOTS / CHECKPOINTS ---
        self.tab_slots = tk.Frame(self.nb, bg=BG_CARD, padx=10, pady=10)
        self.nb.add(self.tab_slots, text="Checkpoints")

        stree_wrap = tk.Frame(self.tab_slots, bg=BG_CARD)
        stree_wrap.pack(fill="both", expand=True)
        self.slots_tree = ttk.Treeview(
            stree_wrap,
            columns=("name", "ver", "date", "size", "scope"),
            show="headings",
            style="Dark.Treeview",
            selectmode="browse",
        )
        s_vsb = ttk.Scrollbar(stree_wrap, orient="vertical", command=self.slots_tree.yview)
        self.slots_tree.configure(yscrollcommand=s_vsb.set)
        self.slots_tree.pack(side="left", fill="both", expand=True)
        s_vsb.pack(side="right", fill="y")
        self.slots_tree.bind("<Double-1>", lambda _e: self.on_load_slot())

        self.slots_tree.column("name", width=230, anchor="w")
        self.slots_tree.column("ver", width=250, anchor="w")
        self.slots_tree.column("date", width=155, anchor="center")
        self.slots_tree.column("size", width=95, anchor="e")
        self.slots_tree.column("scope", width=150, anchor="center")

        s_btns = tk.Frame(self.tab_slots, bg=BG_CARD, pady=8)
        s_btns.pack(fill="x")
        self.btn_slot_load = self._btn(s_btns, BG_ACCENT, self.on_load_slot, bold=True)
        self.btn_slot_load.pack(side="left", padx=(0, 6))
        self.btn_slot_save = self._btn(s_btns, BG_GREEN, self.on_save_new_slot)
        self.btn_slot_save.pack(side="left", padx=(0, 6))
        self.btn_slot_update = self._btn(s_btns, BG_BTN, self.on_update_selected_slot)
        self.btn_slot_update.pack(side="left", padx=(0, 6))
        self.btn_slot_new = self._btn(s_btns, BG_AMBER, self.on_new_clean_slot)
        self.btn_slot_new.pack(side="left", padx=(0, 6))
        self.btn_slot_rename = self._btn(s_btns, BG_BTN, self.on_rename_slot)
        self.btn_slot_rename.pack(side="left", padx=(0, 6))
        self.btn_slot_del = self._btn(s_btns, BG_RED, self.on_delete_slot)
        self.btn_slot_del.pack(side="right")

        # --- TAB 2: BACKUPS (.zip) ---
        self.tab_baks = tk.Frame(self.nb, bg=BG_CARD, padx=10, pady=10)
        self.nb.add(self.tab_baks, text="Backups")

        b_top = tk.Frame(self.tab_baks, bg=BG_CARD)
        b_top.pack(fill="x", pady=(0, 6))
        self.show_auto_var = tk.BooleanVar(value=True)
        self.chk_show_auto = tk.Checkbutton(
            b_top,
            text="",
            variable=self.show_auto_var,
            command=self.refresh_backups,
            bg=BG_CARD,
            fg=FG_MUTED,
            selectcolor=BG_FIELD,
            activebackground=BG_CARD,
            activeforeground=FG_MAIN,
            font=("Segoe UI", 9),
        )
        self.chk_show_auto.pack(side="left")
        self.btn_open_bak = self._btn(b_top, BG_BTN, self.on_open_backups_dir, padx=10, pady=3)
        self.btn_open_bak.pack(side="right")

        btree_wrap = tk.Frame(self.tab_baks, bg=BG_CARD)
        btree_wrap.pack(fill="both", expand=True)
        self.baks_tree = ttk.Treeview(
            btree_wrap,
            columns=("name", "ver", "date", "size", "type"),
            show="headings",
            style="Dark.Treeview",
            selectmode="browse",
        )
        b_vsb = ttk.Scrollbar(btree_wrap, orient="vertical", command=self.baks_tree.yview)
        self.baks_tree.configure(yscrollcommand=b_vsb.set)
        self.baks_tree.pack(side="left", fill="both", expand=True)
        b_vsb.pack(side="right", fill="y")
        self.baks_tree.bind("<Double-1>", lambda _e: self.on_restore_backup())

        self.baks_tree.column("name", width=330, anchor="w")
        self.baks_tree.column("ver", width=220, anchor="w")
        self.baks_tree.column("date", width=155, anchor="center")
        self.baks_tree.column("size", width=90, anchor="e")
        self.baks_tree.column("type", width=110, anchor="center")

        b_btns = tk.Frame(self.tab_baks, bg=BG_CARD, pady=8)
        b_btns.pack(fill="x")
        self.btn_bak_restore = self._btn(b_btns, BG_ACCENT, self.on_restore_backup, bold=True)
        self.btn_bak_restore.pack(side="left", padx=(0, 6))
        self.btn_bak_new = self._btn(b_btns, BG_GREEN, self.on_create_backup)
        self.btn_bak_new.pack(side="left", padx=(0, 6))
        self.btn_bak_del = self._btn(b_btns, BG_RED, self.on_delete_backup)
        self.btn_bak_del.pack(side="right")

        # --- TAB 3: CONFIGS & RESET ---
        self.tab_cfg = tk.Frame(self.nb, bg=BG_CARD, padx=12, pady=12)
        self.nb.add(self.tab_cfg, text="Configs")

        self.lbl_cfg_hdr = tk.Label(
            self.tab_cfg, text="", bg=BG_CARD, fg=FG_GREEN, font=("Segoe UI", 10, "bold"), anchor="w"
        )
        self.lbl_cfg_hdr.pack(fill="x", pady=(0, 4))
        self.txt_cfg = tk.Text(
            self.tab_cfg,
            bg=BG_FIELD,
            fg=FG_MAIN,
            font=("Consolas", 9),
            height=13,
            relief="flat",
            padx=10,
            pady=8,
            state="disabled",
        )
        self.txt_cfg.pack(fill="both", expand=True, pady=(0, 10))

        c_btns = tk.Frame(self.tab_cfg, bg=BG_CARD)
        c_btns.pack(fill="x")
        self.btn_reset_cfg = self._btn(c_btns, BG_AMBER, lambda: self.on_reset("configs"), bold=True)
        self.btn_reset_cfg.pack(side="left", padx=(0, 8))
        self.btn_reset_saves = self._btn(c_btns, BG_RED, lambda: self.on_reset("saves"), bold=True)
        self.btn_reset_saves.pack(side="left")

        # Footer
        foot = tk.Frame(self.tk, bg=BG_MAIN, padx=16, pady=8)
        foot.pack(fill="x")
        self.lbl_hint = tk.Label(foot, text="", bg=BG_MAIN, fg=FG_MUTED, font=("Segoe UI", 8), anchor="w")
        self.lbl_hint.pack(fill="x")
        self.lbl_footer = tk.Label(foot, text="", bg=BG_MAIN, fg=FG_GREEN, font=("Segoe UI", 9, "bold"), anchor="w")
        self.lbl_footer.pack(fill="x")

    def _on_lang_change(self, _evt=None) -> None:
        self.lang = "pt" if self.lang_var.get().startswith("Port") else "en"
        self.apply_i18n()
        self.refresh_all()

    def apply_i18n(self) -> None:
        self.tk.title(self.t("win_title", root=self.engine.root.name))
        self.lbl_title.config(text=self.t("win_title", root=self.engine.root.name))
        self.lbl_sub.config(text=self.t("subtitle"))
        self.lbl_lang.config(text=self.t("lang_lbl"))
        self.active_card.config(text=self.t("active_card"))
        self.btn_quick_cp.config(text=self.t("btn_quick_cp"))
        self.btn_quick_back.config(text=self.t("btn_quick_back"))
        self.btn_export.config(text=self.t("btn_export"))
        self.btn_import.config(text=self.t("btn_import"))
        self.btn_open_saves.config(text=self.t("btn_open_saves"))
        self.btn_refresh.config(text=self.t("btn_refresh"))

        self.lbl_scope.config(text=self.t("scope_label"))
        self.rb_saves.config(text=self.t("scope_saves_only"))
        self.rb_all.config(text=self.t("scope_all"))

        for tree, last_col in ((self.slots_tree, "scope"), (self.baks_tree, "type")):
            tree.heading("name", text=self.t("col_name"))
            tree.heading("ver", text=self.t("col_version"))
            tree.heading("date", text=self.t("col_date"))
            tree.heading("size", text=self.t("col_size"))
            tree.heading(last_col, text=self.t("col_scope"))

        self.btn_slot_load.config(text=self.t("btn_slot_load"))
        self.btn_slot_save.config(text=self.t("btn_slot_save"))
        self.btn_slot_update.config(text=self.t("btn_slot_update"))
        self.btn_slot_new.config(text=self.t("btn_slot_new"))
        self.btn_slot_rename.config(text=self.t("btn_slot_rename"))
        self.btn_slot_del.config(text=self.t("btn_slot_del"))

        self.chk_show_auto.config(text=self.t("chk_show_auto"))
        self.btn_open_bak.config(text=self.t("btn_open_bak"))
        self.btn_bak_restore.config(text=self.t("btn_bak_restore"))
        self.btn_bak_new.config(text=self.t("btn_bak_new"))
        self.btn_bak_del.config(text=self.t("btn_bak_del"))

        self.lbl_cfg_hdr.config(text=self.t("cfg_files_hdr"))
        self.btn_reset_cfg.config(text=self.t("btn_reset_cfg"))
        self.btn_reset_saves.config(text=self.t("btn_reset_saves"))

        self.lbl_hint.config(text=self.t("hint_dbl"))
        if not self.lbl_footer.cget("text"):
            self.lbl_footer.config(text=self.t("footer_ready"), fg=FG_MUTED)
        self._update_game_banner()

    def set_footer(self, msg: str, color: str = FG_GREEN) -> None:
        self.lbl_footer.config(text=msg, fg=color)

    def _update_game_banner(self) -> None:
        if self.game_running:
            self.lbl_game_status.config(text=self.t("status_running"), fg=FG_RED)
            self.status_bar.config(highlightbackground=FG_RED)
        else:
            self.lbl_game_status.config(text=self.t("status_closed"), fg=FG_GREEN)
            self.status_bar.config(highlightbackground=BORDER)

    def _poll_game_state(self) -> None:
        now_running = is_larp_running()
        if now_running != self.game_running:
            self.game_running = now_running
            self._update_game_banner()
        self.tk.after(2000, self._poll_game_state)

    def _ensure_stopped(self) -> bool:
        self.game_running = is_larp_running()
        self._update_game_banner()
        if self.game_running:
            messagebox.showerror(self.t("win_title", root=self.engine.root.name), self.t("err_running"))
            return False
        return True

    def _scope_display(self) -> str:
        return self.t("inc_saves_only") if self.scope_var.get() == "saves" else self.t("inc_saves_cfg")

    def refresh_all(self) -> None:
        self.refresh_active()
        self.refresh_slots()
        self.refresh_backups()
        self.refresh_configs()

    def refresh_active(self) -> None:
        summary, count, total_b, latest_mt = inspect_dir_saves(self.engine.saves_dir)
        self._active_summary = summary
        if count == 0:
            self.lbl_active_info.config(text=self.t("active_empty"), fg=FG_AMBER)
        else:
            self.lbl_active_info.config(
                text=self.t(
                    "active_summary",
                    main=summary,
                    count=count,
                    kb=total_b / 1024.0,
                    mtime=fmt_dt(latest_mt),
                ),
                fg=FG_MAIN,
            )

    def refresh_slots(self) -> None:
        self.slots_tree.delete(*self.slots_tree.get_children())
        self._slot_meta.clear()
        self.latest_slot_name = None
        items: list[tuple[float, str, str, int, str]] = []
        if self.engine.slots_dir.is_dir():
            for d in self.engine.slots_dir.iterdir():
                if not d.is_dir():
                    continue
                sdir = d / "data" / TITLE_ID / "saves"
                ver, count, _, _ = inspect_dir_saves(sdir)
                tot_b, mtime = dir_size_and_mtime(d)
                has_cfg = any((d / rel).exists() for rel in CONFIG_REL_FILES)
                if count == 0:
                    inc = self.t("inc_empty")
                elif has_cfg:
                    inc = self.t("inc_saves_cfg")
                else:
                    inc = self.t("inc_saves_only")
                items.append((mtime, d.name, ver, tot_b, inc))
        items.sort(key=lambda x: x[0], reverse=True)
        if items:
            self.latest_slot_name = items[0][1]
        for mtime, name, ver, tot_b, inc in items:
            self._slot_meta[name] = {"ver": ver, "mtime": mtime}
            self.slots_tree.insert(
                "",
                "end",
                iid=name,
                values=(name, ver, fmt_dt(mtime), f"{tot_b / 1024.0:,.1f} KB", inc),
            )
        self.nb.tab(0, text=self.t("tab_slots", n=len(items)))

    def refresh_backups(self) -> None:
        self.baks_tree.delete(*self.baks_tree.get_children())
        self._bak_meta.clear()
        show_auto = self.show_auto_var.get()
        zips: list[Path] = []
        if self.engine.backups_dir.is_dir():
            zips = sorted(
                self.engine.backups_dir.glob("*.zip"),
                key=lambda p: p.stat().st_mtime,
                reverse=True,
            )
        shown = 0
        for z in zips:
            low = z.name.lower()
            is_auto = low.startswith("auto-safety-")
            if is_auto and not show_auto:
                continue
            ver, _, _ = inspect_zip_bundle(z)
            st = z.stat()
            if is_auto:
                kind = self.t("type_auto")
            elif low.startswith("portable-"):
                kind = self.t("type_portable")
            else:
                kind = self.t("type_manual")
            self._bak_meta[z.name] = {"path": z, "ver": ver}
            self.baks_tree.insert(
                "",
                "end",
                iid=z.name,
                values=(z.name, ver, fmt_dt(st.st_mtime), f"{st.st_size / 1024.0:,.1f} KB", kind),
            )
            shown += 1
        self.nb.tab(1, text=self.t("tab_backups", n=shown))
        self.nb.tab(2, text=self.t("tab_configs"))

    def refresh_configs(self) -> None:
        lines: list[str] = []
        for rel in (
            "options.ini",
            "controls.ini",
            f"data\\{TITLE_ID}\\settings.ini",
            f"data\\{TITLE_ID}\\menu_style.ini",
            f"data\\{TITLE_ID}\\storage\\settings\\settings.xml",
            "game-dir.txt",
        ):
            p = self.engine.root / rel
            if p.is_file():
                st = p.stat()
                lines.append(f"  [OK] {rel:<46} {st.st_size:>8,} B   {fmt_dt(st.st_mtime)}")
            else:
                lines.append(f"  [--] {rel:<46} (ausente / default)")

        ini_path = self.engine.data_title / "settings.ini"
        if ini_path.is_file():
            lines.append("")
            lines.append(f"--- {self.t('cfg_f10_hdr')} ---")
            for raw in ini_path.read_text(encoding="utf-8", errors="replace").splitlines():
                s = raw.strip()
                if s and not s.startswith(";") and not s.startswith("[") and not s.endswith("= default"):
                    lines.append(f"  {s}")

        self.txt_cfg.config(state="normal")
        self.txt_cfg.delete("1.0", "end")
        self.txt_cfg.insert("1.0", "\n".join(lines))
        self.txt_cfg.config(state="disabled")

    # ---------------- Actions ----------------

    def _ask_valid_name(self, title_key: str, msg_key: str, initial: str = "", **fmt) -> str | None:
        raw = simpledialog.askstring(
            self.t(title_key),
            self.t(msg_key, **fmt),
            initialvalue=initial,
            parent=self.tk,
        )
        if raw is None:
            return None
        name = raw.strip()
        if not name or not re.match(r"^[a-zA-Z0-9._-]+$", name):
            messagebox.showerror(self.t(title_key), self.t("err_invalid_name"))
            return None
        return name

    def on_quick_checkpoint(self) -> None:
        default_name = f"checkpoint-{datetime.now().strftime('%m%d-%H%M')}"
        name = self._ask_valid_name("prompt_cp_title", "prompt_cp_msg", initial=default_name)
        if not name:
            return
        try:
            self.engine.save_slot(name, scope="all")
            self.refresh_all()
            self.nb.select(0)
            if self.slots_tree.exists(name):
                self.slots_tree.selection_set(name)
            self.set_footer(self.t("footer_cp_ok", name=name, ver=self._active_summary), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_rollback_last_cp(self) -> None:
        if not self.latest_slot_name:
            messagebox.showinfo(self.t("btn_quick_back"), self.t("no_cp_yet"))
            return
        self._do_load_slot(self.latest_slot_name)

    def on_save_new_slot(self) -> None:
        name = self._ask_valid_name("prompt_slot_title", "prompt_slot_msg", initial="campanha-principal")
        if not name:
            return
        try:
            self.engine.save_slot(name, scope="all")
            self.refresh_all()
            if self.slots_tree.exists(name):
                self.slots_tree.selection_set(name)
            self.set_footer(self.t("footer_cp_ok", name=name, ver=self._active_summary), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_update_selected_slot(self) -> None:
        sel = self.slots_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_slot_update"), self.t("err_select"))
            return
        name = sel[0]
        if not messagebox.askyesno(
            self.t("btn_slot_update"),
            self.t("confirm_update_slot", name=name, cur=self._active_summary),
        ):
            return
        try:
            self.engine.save_slot(name, scope="all")
            self.refresh_all()
            self.set_footer(self.t("footer_cp_ok", name=name, ver=self._active_summary), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_load_slot(self) -> None:
        sel = self.slots_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_slot_load"), self.t("err_select"))
            return
        self._do_load_slot(sel[0])

    def _do_load_slot(self, name: str) -> None:
        if not self._ensure_stopped():
            return
        ver = self._slot_meta.get(name, {}).get("ver", "—")
        mode = self._scope_display()
        if not messagebox.askyesno(
            self.t("btn_slot_load"),
            self.t("confirm_load_slot", name=name, ver=ver, mode=mode),
        ):
            return
        try:
            safety = self.engine.load_slot(name, scope=self.scope_var.get())
            self.refresh_all()
            self.set_footer(self.t("footer_load_ok", name=name, mode=mode, safety=safety.name), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_new_clean_slot(self) -> None:
        if not self._ensure_stopped():
            return
        name = self._ask_valid_name("prompt_new_slot_title", "prompt_new_slot_msg", initial="novo-jogo")
        if not name:
            return
        if not messagebox.askyesno(self.t("prompt_new_slot_title"), self.t("confirm_new_slot", name=name)):
            return
        try:
            safety = self.engine.new_clean_slot(name)
            self.refresh_all()
            self.set_footer(self.t("footer_load_ok", name=name, mode=self.t("inc_empty"), safety=safety.name), FG_AMBER)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_rename_slot(self) -> None:
        sel = self.slots_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_slot_rename"), self.t("err_select"))
            return
        old = sel[0]
        new = self._ask_valid_name("prompt_rename_title", "prompt_rename_msg", initial=old, old=old)
        if not new or new == old:
            return
        try:
            self.engine.rename_slot(old, new)
            self.refresh_all()
            if self.slots_tree.exists(new):
                self.slots_tree.selection_set(new)
            self.set_footer(f"{old} → {new}", FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_delete_slot(self) -> None:
        sel = self.slots_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_slot_del"), self.t("err_select"))
            return
        name = sel[0]
        if not messagebox.askyesno(self.t("btn_slot_del"), self.t("confirm_del_slot", name=name)):
            return
        try:
            self.engine.delete_slot(name)
            self.refresh_all()
            self.set_footer(self.t("footer_del_ok", name=name), FG_AMBER)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_create_backup(self) -> None:
        tag = simpledialog.askstring(
            self.t("prompt_bak_title"),
            self.t("prompt_bak_msg"),
            initialvalue="manual",
            parent=self.tk,
        )
        if tag is None:
            return
        try:
            zp = self.engine.create_backup(tag=tag, scope="all")
            self.refresh_all()
            self.nb.select(1)
            if self.baks_tree.exists(zp.name):
                self.baks_tree.selection_set(zp.name)
            self.set_footer(self.t("footer_bak_ok", name=zp.name, kb=zp.stat().st_size / 1024.0), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_restore_backup(self) -> None:
        if not self._ensure_stopped():
            return
        sel = self.baks_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_bak_restore"), self.t("err_select"))
            return
        name = sel[0]
        meta = self._bak_meta[name]
        mode = self._scope_display()
        if not messagebox.askyesno(
            self.t("btn_bak_restore"),
            self.t("confirm_restore_bak", name=name, ver=meta["ver"], mode=mode),
        ):
            return
        try:
            safety = self.engine.restore_zip(meta["path"], scope=self.scope_var.get())
            self.refresh_all()
            self.set_footer(self.t("footer_rest_ok", name=name, mode=mode, safety=safety.name), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_delete_backup(self) -> None:
        sel = self.baks_tree.selection()
        if not sel:
            messagebox.showwarning(self.t("btn_bak_del"), self.t("err_select"))
            return
        name = sel[0]
        if not messagebox.askyesno(self.t("btn_bak_del"), self.t("confirm_del_bak", name=name)):
            return
        try:
            self._bak_meta[name]["path"].unlink()
            self.refresh_all()
            self.set_footer(self.t("footer_del_ok", name=name), FG_AMBER)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_export_portable(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        target = filedialog.asksaveasfilename(
            parent=self.tk,
            title=self.t("btn_export"),
            initialdir=str(self.engine.backups_dir if self.engine.backups_dir.is_dir() else self.engine.root),
            initialfile=f"portable-gtavi-save-config-{stamp}.zip",
            defaultextension=".zip",
            filetypes=[("ZIP archive", "*.zip")],
        )
        if not target:
            return
        try:
            out = self.engine.export_portable(Path(target))
            self.refresh_all()
            self.set_footer(self.t("footer_export_ok", path=str(out)), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_import_zip(self) -> None:
        if not self._ensure_stopped():
            return
        chosen = filedialog.askopenfilename(
            parent=self.tk,
            title=self.t("btn_import"),
            initialdir=str(self.engine.backups_dir if self.engine.backups_dir.is_dir() else self.engine.root),
            filetypes=[("ZIP archive", "*.zip")],
        )
        if not chosen:
            return
        zp = Path(chosen)
        ver, _, _ = inspect_zip_bundle(zp)
        mode = self._scope_display()
        if not messagebox.askyesno(
            self.t("btn_import"),
            self.t("confirm_restore_bak", name=zp.name, ver=ver, mode=mode),
        ):
            return
        try:
            safety = self.engine.restore_zip(zp, scope=self.scope_var.get())
            self.refresh_all()
            self.set_footer(self.t("footer_rest_ok", name=zp.name, mode=mode, safety=safety.name), FG_GREEN)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_reset(self, what: str) -> None:
        if not self._ensure_stopped():
            return
        key = "confirm_reset_cfg" if what == "configs" else "confirm_reset_saves"
        if not messagebox.askyesno(self.t("tab_configs"), self.t(key)):
            return
        try:
            safety = self.engine.reset(what)
            self.refresh_all()
            self.set_footer(self.t("footer_reset_ok", what=what, safety=safety.name), FG_AMBER)
        except Exception as exc:
            messagebox.showerror("Error", str(exc))

    def on_open_saves_dir(self) -> None:
        self.engine.saves_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(self.engine.saves_dir))

    def on_open_backups_dir(self) -> None:
        self.engine.backups_dir.mkdir(parents=True, exist_ok=True)
        os.startfile(str(self.engine.backups_dir))


def main() -> None:
    enable_dpi_awareness()
    larp_root = resolve_root()
    root_tk = tk.Tk()
    SaveManagerApp(root_tk, larp_root)
    root_tk.mainloop()


if __name__ == "__main__":
    main()
