"""Live dark-mode progress UI for LARP multi-phase shader & pipeline compiler."""

import json
import re
import tkinter as tk
from pathlib import Path
from tkinter import messagebox, ttk

ROOT_DIR = Path(__file__).resolve().parent
VER_LABEL = ROOT_DIR.name if ROOT_DIR.name not in ("pso-precompiler", "tools") else "custom"
EVIDENCE = ROOT_DIR / "pattern-evidence"
STATE_PATH = EVIDENCE / "progress.json"
LOG_PATH = EVIDENCE / "batch.stderr.log"
JOURNAL_PATH = EVIDENCE / "batches.jsonl"


def fmt(number: int) -> str:
    return f"{int(number):,}".replace(",", ".")


root = tk.Tk()
root.title(f"LARP {VER_LABEL} | Compilador Completo de Shaders & Pipelines")
root.geometry("700x360")
root.configure(bg="#14171d")
root.resizable(True, False)

style = ttk.Style()
style.theme_use("clam")
style.configure(
    "Overall.Horizontal.TProgressbar",
    background="#58d8b0",
    troughcolor="#262b34",
    borderwidth=0,
    thickness=16,
)
style.configure(
    "Batch.Horizontal.TProgressbar",
    background="#6cb6ff",
    troughcolor="#262b34",
    borderwidth=0,
    thickness=10,
)


def make_label(size: int, color: str, bold: bool = False, pad_y: int = 2) -> tk.Label:
    weight = "bold" if bold else "normal"
    lbl = tk.Label(root, bg="#14171d", fg=color, font=("Segoe UI", size, weight), anchor="w")
    lbl.pack(fill="x", padx=22, pady=pad_y)
    return lbl


lbl_phase = make_label(15, "#ffffff", bold=True, pad_y=4)
lbl_subphase = make_label(10, "#9db4cc")
lbl_overall = make_label(11, "#e6edf3")
bar_overall = ttk.Progressbar(root, style="Overall.Horizontal.TProgressbar")
bar_overall.pack(fill="x", padx=22, pady=(4, 10))

lbl_batch = make_label(10, "#b9c8dc")
bar_batch = ttk.Progressbar(root, style="Batch.Horizontal.TProgressbar")
bar_batch.pack(fill="x", padx=22, pady=(2, 8))

lbl_cache = make_label(10, "#58d8b0", bold=True)
lbl_live = make_label(10, "#7ee787")
lbl_mem = make_label(10, "#b9c8dc")
lbl_timer = make_label(10, "#9db4cc")

notified_terminal = False
batch_queued_total = 0
last_batch_key = None
ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")


def last_completed_blobs() -> int:
    if not JOURNAL_PATH.is_file():
        return 0
    try:
        lines = [ln.strip() for ln in JOURNAL_PATH.read_text(encoding="utf-8", errors="replace").splitlines() if ln.strip()]
        if not lines:
            return 0
        return int(json.loads(lines[-1]).get("blobs_total", 0))
    except (OSError, ValueError, TypeError):
        return 0


def parse_live_log(batch_key: tuple) -> dict:
    global batch_queued_total, last_batch_key
    if batch_key != last_batch_key:
        batch_queued_total = 0
        last_batch_key = batch_key
    if not LOG_PATH.is_file():
        return {"status": "Aguardando inicio do lote..."}
    size = LOG_PATH.stat().st_size
    max_read = 2 * 1024 * 1024
    with LOG_PATH.open("rb") as stream:
        if size > max_read:
            head = ANSI_RE.sub("", stream.read(65536).decode("utf-8", errors="replace"))
            stream.seek(size - max_read)
            text = ANSI_RE.sub("", stream.read().decode("utf-8", errors="replace"))
        else:
            text = ANSI_RE.sub("", stream.read().decode("utf-8", errors="replace"))
            head = text[:65536]
    tail = text[-131072:]

    m_q = re.search(r"listed=(\d+)\s+queued=(\d+)\s+quad_mask_variants=(\d+)", head) or re.search(
        r"listed=(\d+)\s+queued=(\d+)\s+quad_mask_variants=(\d+)", tail
    )
    if m_q:
        batch_queued_total = int(m_q.group(2)) + int(m_q.group(3))

    all_rem = [int(x) for x in re.findall(r"(\d+)\s+being made", text)]
    peak_rem = max(all_rem) if all_rem else None
    remaining = all_rem[-1] if all_rem else None

    m_ram = re.findall(r"process (\d+) MB private and resident", tail)
    ram_mb = int(m_ram[-1]) if m_ram else None

    m_vram = re.findall(r"card's own in use (\d+) MB of a budget of (\d+) MB", tail)
    vram_mb = (int(m_vram[-1][0]), int(m_vram[-1][1])) if m_vram else None

    m_done = re.search(
        r"every queued one is made.*?made=(\d+).*?loaded_with_blob=(\d+).*?skipped_with_blob=(\d+).*?created_without_blob=(\d+)",
        tail,
    )
    if m_done:
        return {
            "queued": batch_queued_total,
            "peak_rem": peak_rem,
            "remaining": 0,
            "ram_mb": ram_mb,
            "vram_mb": vram_mb,
            "done_line": (
                f"Lote drenado: {fmt(m_done.group(1))} processados  •  "
                f"{fmt(m_done.group(4))} compilados  •  {fmt(m_done.group(2))} blobs carregados"
            ),
        }

    m_flush = re.search(r"preload done, leaving made=(\d+) blobs_not_written=(\d+)", tail)
    if m_flush:
        return {
            "queued": batch_queued_total,
            "peak_rem": peak_rem,
            "remaining": 0,
            "ram_mb": ram_mb,
            "vram_mb": vram_mb,
            "done_line": f"Preload finalizado (made={fmt(m_flush.group(1))}, pendentes={m_flush.group(2)})",
        }

    return {
        "queued": batch_queued_total,
        "peak_rem": peak_rem,
        "remaining": remaining,
        "ram_mb": ram_mb,
        "vram_mb": vram_mb,
        "done_line": None,
    }


def refresh() -> None:
    global notified_terminal
    try:
        info = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        lbl_phase.config(text=f"Inicializando compilador {VER_LABEL}...")
        lbl_subphase.config(text="Aguardando worker gerar plano e progresso...")
        root.after(1500, refresh)
        return

    phase = info.get("phase", "Iniciando")
    p_idx = int(info.get("phase_index", 0))
    p_tot = int(info.get("phase_total", 7))
    p_title = info.get("phase_title", "")
    done = int(info.get("done", 0))
    total = int(info.get("total", 0))
    p_done = int(info.get("phase_done", 0))
    p_items = int(info.get("phase_items", 0))
    b_start = int(info.get("batch_start", p_done))
    b_end = int(info.get("batch_end", p_done))
    blobs_total = int(info.get("blobs_total", 0))
    published = int(info.get("published", 0))
    shaders_dxil = int(info.get("shaders_dxil", 0))

    lbl_phase.config(text=f"Fase {p_idx}/{p_tot}: {phase}")
    lbl_subphase.config(text=p_title or "Preparando...")

    live = parse_live_log((p_idx, b_start, b_end))
    q_tot = int(info.get("batch_queued") or live.get("queued") or 0)
    rem = info.get("batch_remaining") if info.get("batch_remaining") is not None else live.get("remaining")
    peak_rem = live.get("peak_rem")
    batch_span = max(1, b_end - b_start)
    prev_blobs = last_completed_blobs()
    new_blobs_in_batch = max(0, blobs_total - prev_blobs) if blobs_total >= prev_blobs else 0

    if p_idx <= 1:
        eff_total = max(q_tot, peak_rem or 0)
        bar_done = max(0, eff_total - rem) if (rem is not None and eff_total > 0) else 0
        bar_max = max(1, eff_total)
        done_in_batch = min(batch_span, int(batch_span * bar_done / bar_max)) if eff_total > 0 else 0
    else:
        queue_drop = max(0, peak_rem - rem) if (peak_rem is not None and rem is not None) else 0
        done_in_batch = min(batch_span, max(new_blobs_in_batch, queue_drop))
        bar_done = done_in_batch
        bar_max = batch_span

    if live.get("done_line"):
        done_in_batch = batch_span
        bar_done = bar_max

    effective_done = done + min(batch_span, done_in_batch)
    effective_phase_done = p_done + min(batch_span, done_in_batch)
    pct = (100.0 * effective_done / total) if total > 0 else 0.0
    lbl_overall.config(
        text=f"Progresso geral: {fmt(effective_done)} de {fmt(total)} itens ({pct:.1f}%)  •  Fase atual: {fmt(effective_phase_done)} / {fmt(p_items)}"
    )
    bar_overall.config(maximum=max(1, total), value=effective_done)

    lbl_cache.config(
        text=f"Blobs de driver no cache: {fmt(blobs_total)} ({fmt(published)} novos em lote)  •  Shaders DXIL: {fmt(shaders_dxil)}"
    )

    if live.get("done_line"):
        lbl_live.config(text=live["done_line"])
        bar_batch.config(maximum=batch_span, value=batch_span)
        lbl_batch.config(text=f"Lote {fmt(b_start)}..{fmt(b_end)} finalizado")
    elif rem is not None and bar_max > 0 and (p_idx <= 1 or new_blobs_in_batch > 0 or peak_rem is not None):
        b_pct = 100.0 * bar_done / bar_max
        lbl_batch.config(text=f"Lote {fmt(b_start)}..{fmt(b_end)} ({b_pct:.1f}%): {fmt(bar_done)} / {fmt(bar_max)} pipelines")
        bar_batch.config(maximum=bar_max, value=bar_done)
        if p_idx >= 2 and rem > batch_span:
            lbl_live.config(
                text=f"+{fmt(new_blobs_in_batch)} novos blobs neste lote  •  fila interna LARP: {fmt(rem)} (inclui ~60k do boot ja em cache)"
            )
        else:
            lbl_live.config(text=f"Restam {fmt(rem)} no lote atual (16 threads compilando)...")
    else:
        bar_batch.config(maximum=batch_span, value=0)
        lbl_batch.config(text=f"Lote {fmt(b_start)}..{fmt(b_end)} iniciando...")
        lbl_live.config(text=live.get("status", f"Carregando catalogos e shaders no LARP {VER_LABEL}..."))

    ram_mb = live.get("ram_mb")
    vram_mb = live.get("vram_mb")
    mem_parts = []
    if ram_mb is not None:
        mem_parts.append(f"RAM processo: {ram_mb / 1024:.1f} GiB")
    if vram_mb is not None:
        mem_parts.append(f"VRAM: {vram_mb[0]} / {vram_mb[1]} MiB")
    lbl_mem.config(text="  •  ".join(mem_parts) if mem_parts else "Aguardando telemetria de memoria do LARP...")

    b_sec = int(info.get("batch_seconds", 0))
    tot_sec = int(info.get("seconds", 0))
    elapsed_all = tot_sec + b_sec
    t_txt = f"Tempo do lote: {b_sec // 60}m {b_sec % 60:02d}s  •  Tempo acumulado: {elapsed_all // 60}m"
    if effective_done >= 1000 and total > effective_done and elapsed_all > 30 and phase == "Compilando":
        est_rem = max(0.0, (total - effective_done) * (elapsed_all / effective_done)) / 60.0
        t_txt += f"  •  Estimativa restante: ~{est_rem:.0f} min"
    lbl_timer.config(text=t_txt)

    if phase in {"Concluida", "Interrompida", "Pausada"}:
        if phase == "Pausada":
            msg = f"Compilacao pausada com seguranca ({fmt(done)} / {fmt(total)} itens, {fmt(blobs_total)} blobs). Use o Launcher ou Compile-All-1241.cmd para retomar."
        else:
            msg = info.get("error") or f"Compilacao concluida! {fmt(blobs_total)} blobs no cache e {fmt(shaders_dxil)} shaders DXIL."
        lbl_live.config(text=msg)
        if not notified_terminal:
            notified_terminal = True
            root.update_idletasks()
            messagebox.showinfo(f"LARP {VER_LABEL} | Resultado", msg)
        return

    root.after(1500, refresh)


refresh()
root.mainloop()
