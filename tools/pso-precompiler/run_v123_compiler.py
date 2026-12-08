"""Multi-phase pipeline & shader compiler orchestrator for LARP v1.2.3."""

from __future__ import annotations

import ctypes
import gc
import hashlib
import json
import os
import pickle
import re
import shutil
import struct
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TOOLS = ROOT / "tools"
EVIDENCE = ROOT / "pattern-evidence"
CACHE = ROOT / "cache"
PIPELINES = CACHE / "pipelines"
SHADERS_CACHE = CACHE / "shaders"
BATCH = CACHE / "pattern-batch"
EXE = ROOT / "bin" / "larp.exe"
GAME_DIR_FILE = ROOT / "game-dir.txt"

STATE = EVIDENCE / "progress.json"
CHECK = EVIDENCE / "checkpoint.json"
JOURNAL = EVIDENCE / "batches.jsonl"
COVERAGE = EVIDENCE / "coverage.json"
BASELINE = EVIDENCE / "before.bin"
PLAN_JSON = EVIDENCE / "plan.json"
PLAN_CACHE = EVIDENCE / "plan_cache.pkl"
LOCK = EVIDENCE / "worker.lock"
STOP_REQ = EVIDENCE / "stop.request"

ANSI_RE = re.compile(r"\x1b\[[0-9;]*m")

for _p in (ROOT, TOOLS):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

_DEPS_DIR = TOOLS / "blake3_deps"
try:
    from blake3 import blake3  # noqa: E402
except ImportError:
    sys.modules.pop("blake3", None)
    if _DEPS_DIR.is_dir() and str(_DEPS_DIR) not in sys.path:
        sys.path.append(str(_DEPS_DIR))
    try:
        from blake3 import blake3  # noqa: E402
    except ImportError as _b3_err:
        raise ImportError(
            f"blake3 nao encontrado para este Python ({sys.executable} / "
            f"{sys.version_info.major}.{sys.version_info.minor}). "
            f'Instale com: "{sys.executable}" -m pip install blake3'
        ) from _b3_err

import predict_pipelines_v123 as pred  # noqa: E402


def get_title_exe() -> tuple[Path, Path]:
    candidates: list[Path] = []
    if GAME_DIR_FILE.is_file():
        raw = GAME_DIR_FILE.read_text(encoding="utf-8-sig").splitlines()
        if raw and raw[0].strip():
            p = Path(raw[0].strip())
            candidates.append(p)
            # Portable / Windows To Go drive-letter remap (e.g. E:\... -> C:\... or G:\...)
            if p.drive and ROOT.drive and p.drive.upper() != ROOT.drive.upper():
                candidates.append(Path(ROOT.drive + str(p)[len(p.drive):]))
    candidates.extend([ROOT.parent, ROOT.parent.parent, ROOT.parent.parent.parent])
    for cand in candidates:
        title = cand / "game_scarlett_master.exe"
        if title.is_file():
            return cand, title
    if not GAME_DIR_FILE.is_file():
        raise FileNotFoundError(f"game-dir.txt nao encontrado em {ROOT}")
    raise FileNotFoundError(
        f"Executavel do jogo nao encontrado (game-dir.txt aponta para {candidates[0] if candidates else '?'})."
    )


def atomic(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + ".new")
    temp.write_bytes(data)
    for attempt in range(10):
        try:
            os.replace(temp, path)
            return
        except PermissionError:
            if attempt == 9:
                raise
            time.sleep(0.15)


def save_json(path: Path, value: object) -> None:
    atomic(path, json.dumps(value, ensure_ascii=False, indent=2).encode("utf-8"))


def game_running() -> bool:
    result = subprocess.check_output(
        ["tasklist", "/FI", "IMAGENAME eq larp.exe", "/FO", "CSV", "/NH"],
        creationflags=subprocess.CREATE_NO_WINDOW,
    )
    return b'"larp.exe"' in result.lower()


def scan_blobs(scope: Path | None) -> set[str]:
    if scope is None or not scope.is_dir():
        return set()
    names: set[str] = set()
    with os.scandir(scope) as top:
        for d in top:
            if not d.is_dir() or len(d.name) != 2:
                continue
            with os.scandir(d.path) as sub:
                for f in sub:
                    if f.is_file() and not f.name.endswith(".tmp"):
                        rel = f"{d.name}/{f.name}"
                        if re.fullmatch(r"[0-9a-f]{2}/[0-9a-f]{30}", rel):
                            names.add(rel)
    return names


def count_blobs_fast(scope: Path | None) -> int:
    if scope is None or not scope.is_dir():
        return 0
    total = 0
    with os.scandir(scope) as top:
        for d in top:
            if not d.is_dir() or len(d.name) != 2:
                continue
            with os.scandir(d.path) as sub:
                for f in sub:
                    if f.is_file() and not f.name.endswith(".tmp"):
                        total += 1
    return total


def parse_live_progress_from_log() -> tuple[int | None, int | None]:
    log_path = EVIDENCE / "batch.stderr.log"
    if not log_path.is_file():
        return None, None
    try:
        size = log_path.stat().st_size
        with log_path.open("rb") as f:
            head = ANSI_RE.sub("", f.read(min(size, 65536)).decode("utf-8", errors="replace"))
            if size > 65536:
                f.seek(max(0, size - 131072))
                tail = ANSI_RE.sub("", f.read().decode("utf-8", errors="replace"))
            else:
                tail = head
        m_q = re.search(r"listed=(\d+)\s+queued=(\d+)\s+quad_mask_variants=(\d+)", head) or re.search(
            r"listed=(\d+)\s+queued=(\d+)\s+quad_mask_variants=(\d+)", tail
        )
        queued = (int(m_q.group(2)) + int(m_q.group(3))) if m_q else None
        m_rem = re.findall(r"(\d+)\s+being made", tail)
        rem = int(m_rem[-1]) if m_rem else None
        return queued, rem
    except OSError:
        return None, None


def count_shader_dxils(sh_dir: Path) -> int:
    if not sh_dir.is_dir():
        return 0
    total = 0
    with os.scandir(sh_dir) as top:
        for d in top:
            if not d.is_dir():
                continue
            with os.scandir(d.path) as sub:
                for f in sub:
                    if f.is_file() and not f.name.endswith(".tmp"):
                        total += 1
    return total


def find_prod_scope() -> Path | None:
    if not PIPELINES.is_dir():
        return None
    matches = [p for p in PIPELINES.glob("blobs-windows-*-plain") if p.is_dir()]
    if not matches:
        return None
    if len(matches) == 1:
        return matches[0]

    def _scope_rank(d: Path) -> tuple[float, int]:
        wm = d / "warm-manifest-v1.bin"
        latest = wm.stat().st_mtime if wm.is_file() else d.stat().st_mtime
        count = 0
        try:
            with os.scandir(d) as top:
                for sub in top:
                    if sub.is_dir() and len(sub.name) == 2:
                        try:
                            st = sub.stat()
                            if st.st_mtime > latest:
                                latest = st.st_mtime
                        except OSError:
                            pass
                        with os.scandir(sub.path) as files:
                            count += sum(1 for f in files if f.is_file() and not f.name.endswith(".tmp"))
        except OSError:
            pass
        return (latest, count)

    return max(matches, key=_scope_rank)


def verify_blob(data: bytes) -> bool:
    return (
        data[:8] == b"VICBLOB1"
        and len(data) >= 33
        and int.from_bytes(data[8:16], "little") == len(data) - 32
        and blake3(data[32:]).digest()[:16] == data[16:32]
    )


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


def detect_total_ram_gb() -> float:
    """Return physical system RAM in GiB using Win32 GlobalMemoryStatusEx (fallback 16.0)."""
    try:
        st = _MEMORYSTATUSEX()
        st.dwLength = ctypes.sizeof(_MEMORYSTATUSEX)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)) and st.ullTotalPhys > 0:
            return round(st.ullTotalPhys / (1 << 30), 2)
    except Exception:
        pass
    return 16.0


def recommend_batch_size(ram_gb: float) -> int:
    """Recommend safe non-quad batch size from physical RAM (16 GB->4k, 32 GB->16k, 48 GB->32k, 64+ GB->64k)."""
    if ram_gb <= 16.5:
        return 4096
    if ram_gb <= 32.5:
        return 16384
    if ram_gb <= 48.5:
        return 32768
    return 65536


def _count_framed_fast(path: Path, magic: bytes) -> int:
    if not path.is_file():
        return 0
    count = 0
    try:
        with path.open("rb") as f:
            if f.read(8) != magic:
                return 0
            while hdr := f.read(4):
                if len(hdr) != 4:
                    break
                (sz,) = struct.unpack("<I", hdr)
                if sz <= 0 or sz > (64 << 20):
                    break
                f.seek(sz, 1)
                count += 1
    except OSError:
        pass
    return count


def verify_cache_integrity(game_dir: Path | None = None, full_hash: bool = False, delete_corrupt: bool = False) -> dict:
    """Inspect .dxil shaders, .blob pipeline cache, warm-manifest-v1.bin, and catalogs."""
    valid_dxils = 0
    corrupt_dxils = 0
    dxil_bytes = 0
    if SHADERS_CACHE.is_dir():
        with os.scandir(SHADERS_CACHE) as top:
            for d in top:
                if not d.is_dir():
                    continue
                with os.scandir(d.path) as sub:
                    for f in sub:
                        if not f.is_file():
                            continue
                        if f.name.endswith(".tmp"):
                            continue
                        try:
                            st_size = f.stat().st_size
                            with open(f.path, "rb") as fp:
                                hdr = fp.read(16)
                            ok_sh = st_size >= 32 and (
                                hdr[:4] == b"DXBC" or (hdr[:4] == b"VSH1" and hdr[12:16] == b"DXBC")
                            )
                            if ok_sh:
                                valid_dxils += 1
                                dxil_bytes += st_size
                            else:
                                corrupt_dxils += 1
                                if delete_corrupt:
                                    os.unlink(f.path)
                        except OSError:
                            corrupt_dxils += 1

    prod_scope = find_prod_scope()
    valid_blob_names: set[str] = set()
    corrupt_blobs = 0
    blob_bytes = 0
    if prod_scope is not None and prod_scope.is_dir():
        with os.scandir(prod_scope) as top:
            for d in top:
                if not d.is_dir() or len(d.name) != 2:
                    continue
                with os.scandir(d.path) as sub:
                    for f in sub:
                        if not f.is_file() or f.name.endswith(".tmp"):
                            continue
                        rel = f"{d.name}/{f.name}"
                        try:
                            st_size = f.stat().st_size
                            if full_hash:
                                data = Path(f.path).read_bytes()
                                ok = verify_blob(data)
                            else:
                                with open(f.path, "rb") as fp:
                                    hdr = fp.read(32)
                                ok = (
                                    len(hdr) == 32
                                    and hdr[:8] == b"VICBLOB1"
                                    and st_size >= 33
                                    and int.from_bytes(hdr[8:16], "little") == st_size - 32
                                )
                            if ok:
                                valid_blob_names.add(rel)
                                blob_bytes += st_size
                            else:
                                corrupt_blobs += 1
                                if delete_corrupt:
                                    os.unlink(f.path)
                        except OSError:
                            corrupt_blobs += 1

    recorded: set[str] = set()
    for txt_path in (EVIDENCE / "original.txt", EVIDENCE / "published.txt"):
        if txt_path.is_file():
            try:
                recorded |= {x.strip() for x in txt_path.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip()}
            except OSError:
                pass
    missing_deleted = len(recorded - valid_blob_names) if recorded else 0

    wm_path = (prod_scope / "warm-manifest-v1.bin") if prod_scope else None
    wm_exists = bool(wm_path and wm_path.is_file())
    wm_size = wm_path.stat().st_size if wm_exists else 0
    wm_entries = 0
    if wm_exists and wm_size >= 40:
        try:
            with wm_path.open("rb") as wf:
                if wf.read(8) == b"VICMAN01":
                    wm_entries = (wm_size - 40) // 32
        except OSError:
            pass

    created_shaders_count = _count_framed_fast(PIPELINES / "created-shaders.bin", pred.TAG_SHADERS)
    created_pipelines_count = _count_framed_fast(PIPELINES / "created-pipelines.bin", pred.TAG_PSOS)
    drawn_lines = len((PIPELINES / "drawn-pipelines.txt").read_text(encoding="utf-8", errors="ignore").splitlines()) if (PIPELINES / "drawn-pipelines.txt").is_file() else 0
    quad_lines = len((PIPELINES / "quad-pipelines.txt").read_text(encoding="utf-8", errors="ignore").splitlines()) if (PIPELINES / "quad-pipelines.txt").is_file() else 0
    shaders_rpf_ok = bool(game_dir and (game_dir / "shaders.rpf").is_file())

    if len(valid_blob_names) == 0 and valid_dxils == 0:
        status = "empty"
    elif corrupt_blobs > 0 or corrupt_dxils > 0 or missing_deleted > 0 or (len(valid_blob_names) > 0 and not wm_exists):
        status = "needs_repair"
    else:
        status = "healthy"

    return {
        "status": status,
        "full_hash_checked": full_hash,
        "deleted_corrupt": delete_corrupt,
        "ram_gb": detect_total_ram_gb(),
        "recommended_batch_size": recommend_batch_size(detect_total_ram_gb()),
        "scope": str(prod_scope) if prod_scope else None,
        "valid_blobs": len(valid_blob_names),
        "corrupt_blobs": corrupt_blobs,
        "blobs_gib": round(blob_bytes / (1 << 30), 3),
        "expected_recorded_blobs": len(recorded),
        "missing_deleted_blobs": missing_deleted,
        "valid_dxils": valid_dxils,
        "corrupt_dxils": corrupt_dxils,
        "dxil_gib": round(dxil_bytes / (1 << 30), 3),
        "created_shaders_count": created_shaders_count,
        "created_pipelines_count": created_pipelines_count,
        "drawn_pipelines_count": drawn_lines,
        "quad_pipelines_count": quad_lines,
        "warm_manifest_exists": wm_exists,
        "warm_manifest_bytes": wm_size,
        "warm_manifest_entries": wm_entries,
        "shaders_rpf_found": shaders_rpf_ok,
    }


def link_or_copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if dst.exists():
        try:
            if os.path.samefile(src, dst):
                return
        except OSError:
            pass
        dst.unlink()
    try:
        os.link(src, dst)
    except OSError:
        shutil.copy2(src, dst)


def write_merged_shaders(shaders_map: dict[bytes, bytes], out_path: Path) -> None:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    temp = out_path.with_suffix(".bin.new")
    with temp.open("wb") as f:
        f.write(pred.TAG_SHADERS)
        for sh_le in sorted(shaders_map):
            c = shaders_map[sh_le]
            f.write(int(len(c)).to_bytes(4, "little"))
            f.write(c)
    os.replace(temp, out_path)


def prepare_seed_catalog(plan: dict) -> None:
    PIPELINES.mkdir(parents=True, exist_ok=True)
    shaders_bin = PIPELINES / "created-shaders.bin"
    pipelines_bin = PIPELINES / "created-pipelines.bin"
    quads_txt = PIPELINES / "quad-pipelines.txt"
    drawn_txt = PIPELINES / "drawn-pipelines.txt"

    write_merged_shaders(plan["shaders_map"], shaders_bin)
    atomic(pipelines_bin, pred.frame_records(plan["seed_bodies"]))
    atomic(quads_txt, ("\n".join(plan["observed_quads"]) + "\n").encode("utf-8") if plan["observed_quads"] else b"")
    atomic(drawn_txt, ("\n".join(plan["observed_drawn"]) + "\n").encode("utf-8") if plan["observed_drawn"] else b"")

    if not BASELINE.exists():
        shutil.copy2(pipelines_bin, BASELINE)


def seed_dstorage_cache() -> int:
    dst_ds = CACHE / "dstorage"
    src_ds = ROOT.parent / "1.2.3" / "cache" / "dstorage"
    if not src_ds.is_dir() or dst_ds == src_ds:
        return 0
    dst_ds.mkdir(parents=True, exist_ok=True)
    count = 0
    for r, _dirs, files in os.walk(src_ds):
        rel_dir = Path(r).relative_to(src_ds)
        (dst_ds / rel_dir).mkdir(parents=True, exist_ok=True)
        for fn in files:
            s = Path(r) / fn
            d = dst_ds / rel_dir / fn
            if not d.exists():
                link_or_copy(s, d)
                count += 1
    return count


def seal_warm_manifest(title: Path, console: str, exe_path: Path, plan: dict) -> None:
    """Write merged observed+PS09 catalogs into cache/pipelines and run a fast LARP_PRELOAD=1 seal pass."""
    ps09_phase = next((p for p in plan["phases"] if p["id"] == "ps09_exact_unseen_pairs"), None)
    combined = list(plan["seed_bodies"])
    seen_keys = {pred.key_of(b) for b in combined}
    quads_all = set(plan["observed_quads"])
    if ps09_phase:
        for b in ps09_phase["records"]:
            k = pred.key_of(b)
            if k not in seen_keys:
                seen_keys.add(k)
                combined.append(b)
        quads_all.update(ps09_phase.get("quad_keys", []))

    PIPELINES.mkdir(parents=True, exist_ok=True)
    write_merged_shaders(plan["shaders_map"], PIPELINES / "created-shaders.bin")
    atomic(PIPELINES / "created-pipelines.bin", pred.frame_records(combined))
    atomic(PIPELINES / "quad-pipelines.txt", ("\n".join(sorted(quads_all)) + "\n").encode("utf-8") if quads_all else b"")
    atomic(PIPELINES / "drawn-pipelines.txt", ("\n".join(plan["observed_drawn"]) + "\n").encode("utf-8") if plan["observed_drawn"] else b"")

    proc = launch_larp(title, console, PIPELINES, exe_path, match_gameplay_env=True)
    proc.wait()
    validate_log(False)


UNSEEN_PHASE_IDS = ("ps09_exact_unseen_pairs", "sgd5_unseen_ms_only", "sgd5_unseen_fx_sig_pairs")


def resolve_default_exe() -> Path:
    own = ROOT / "bin" / "larp.exe"
    if own.is_file():
        return own
    cand_1241 = ROOT.parent / "1.2.4.1" / "bin" / "larp.exe"
    if cand_1241.is_file():
        return cand_1241
    cand_1231 = ROOT.parent / "1.2.3.1" / "bin" / "larp.exe"
    if cand_1231.is_file():
        return cand_1231
    return own


def load_or_build_plan(
    game_dir: Path, force_rebuild: bool = False, plan_cache_path: Path = PLAN_CACHE
) -> tuple[dict, str]:
    sources = pred.default_sources(ROOT, game_dir)
    sig_parts = []
    for key in ("pipeline_catalogs", "shader_catalogs", "quad_files", "drawn_files"):
        for p in sources[key]:
            if p.is_file():
                st = p.stat()
                sig_parts.append(f"{p}:{st.st_size}:{st.st_mtime_ns}")
    for key in ("extra_shaders_bin", "shaders_rpf"):
        p = sources[key]
        if p and p.is_file():
            st = p.stat()
            sig_parts.append(f"{p}:{st.st_size}:{st.st_mtime_ns}")
    sig_parts.append(f"script:{(TOOLS / 'predict_pipelines_v123.py').stat().st_mtime_ns}")
    input_sig = hashlib.sha256("\n".join(sig_parts).encode("utf-8")).hexdigest()

    if not force_rebuild and plan_cache_path.is_file():
        cached = None
        try:
            with plan_cache_path.open("rb") as f:
                cached = pickle.load(f)
            if isinstance(cached, dict) and cached.get("input_sig") == input_sig:
                return cached["plan"], cached["plan_sha256"]
        except Exception:
            pass
        cached = None
        gc.collect()

    plan = pred.build_all_phases(ROOT, game_dir)
    h = hashlib.sha256()
    h.update(json.dumps(plan["summary"], sort_keys=True).encode("utf-8"))
    for p in plan["phases"]:
        h.update(p["id"].encode("utf-8"))
        h.update(len(p["records"]).to_bytes(8, "little"))
    plan_sha = h.hexdigest()

    EVIDENCE.mkdir(parents=True, exist_ok=True)
    save_json(PLAN_JSON, {**plan["summary"], "plan_sha256": plan_sha})
    try:
        temp = plan_cache_path.with_suffix(plan_cache_path.suffix + ".new")
        with temp.open("wb") as f:
            pickle.dump({"input_sig": input_sig, "plan_sha256": plan_sha, "plan": plan}, f, protocol=pickle.HIGHEST_PROTOCOL)
        for attempt in range(10):
            try:
                os.replace(temp, plan_cache_path)
                break
            except PermissionError:
                if attempt == 9:
                    raise
                time.sleep(0.15)
    except Exception:
        pass
    return plan, plan_sha


def read_options_frame_rate() -> str:
    opt = ROOT / "options.ini"
    if opt.is_file():
        for line in opt.read_text(encoding="utf-8", errors="ignore").splitlines():
            t = re.sub(r"[;#].*$", "", line).strip()
            if "=" in t:
                k, v = [x.strip().lower() for x in t.split("=", 1)]
                if k == "frame_rate" and v in ("30", "40", "60"):
                    return v
    return "60"


def read_launch_ps1_env(exe_path: Path, dlss_dir: Path, fsr_dir: Path) -> dict[str, str] | None:
    """Extract active $env:LARP_* literals from <exe_bin>\\launch.ps1 so warm-manifest matches gameplay."""
    ps1 = exe_path.parent / "launch.ps1"
    if not ps1.is_file():
        return None
    parsed: dict[str, str] = {
        "LARP_CACHE_DIR": str(CACHE),
        "LARP_DATA_DIR": str(ROOT / "data"),
        "LARP_FRAME_RATE": read_options_frame_rate(),
        "LARP_DLSS_PATH": str(dlss_dir),
        "LARP_FSR_PATH": str(fsr_dir),
    }
    pat = re.compile(r"^\s*\$env:(LARP_[A-Z0-9_]+)\s*=\s*['\"]([^'\"]*)['\"]")
    for line in ps1.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.lstrip().startswith("#"):
            continue
        m = pat.match(line)
        if m:
            parsed[m.group(1)] = m.group(2)
    return parsed


def launch_larp(
    title: Path,
    console: str,
    pipeline_dir: Path,
    exe_path: Path = EXE,
    match_gameplay_env: bool = False,
) -> subprocess.Popen:
    exe_bin = exe_path.parent
    dlss_dir = exe_bin / "dlss" if (exe_bin / "dlss").is_dir() else (ROOT / "bin" / "dlss")
    fsr_dir = exe_bin / "fsr" if (exe_bin / "fsr").is_dir() else (ROOT / "bin" / "fsr")
    env = {k: v for k, v in os.environ.items() if not k.startswith("LARP_")}
    if match_gameplay_env:
        # Read launch.ps1 beside exe_path so warm-manifest-v1.bin matches BOTH stock v1.2.4 and custom v1.2.4.1!
        gameplay_env = read_launch_ps1_env(exe_path, dlss_dir, fsr_dir)
        if gameplay_env is not None:
            env.update(gameplay_env)
        else:
            env.update(
                {
                    "LARP_CACHE_DIR": str(CACHE),
                    "LARP_DATA_DIR": str(ROOT / "data"),
                    "LARP_FRAME_RATE": read_options_frame_rate(),
                    "LARP_DLSS_PATH": str(dlss_dir),
                    "LARP_FSR_PATH": str(fsr_dir),
                    "LARP_DS_TRIGGERS": "0",
                    "LARP_PROMPTS": "auto",
                    "LARP_TRAINER": "1",
                    "LARP_PIPELINE_BLOBS": "1",
                    "LARP_PRELOAD_FLUSH_S": "1800",
                    "LARP_DSTORAGE_STAGING_MB": "128",
                    "LARP_DLSS_CROP_PADDING": "1",
                    "LARP_DESCRIPTOR_STRIPES": "1",
                    "LARP_TEXTURE_AT_CACHE": "1",
                    "LARP_COPY_MEMO": "1",
                    "LARP_OPT_SHADOW_CACHE": "1",
                }
            )
        # Apply only RUNTIME_ONLY + LARP_PRELOAD_* switches on top of launch.ps1's identity:
        env.update(
            {
                "LARP_KEEP_GRAPHICS_PIPELINES": "0",
                "LARP_KEEP_DRAWN_PIPELINES": "0",
                "LARP_PRELOAD": "1",
                "LARP_PRELOAD_THREADS": "16",
                "LARP_PRELOAD_FLUSH_S": "1800",
                "LARP_PIPELINE_HOLD_PRIORITY": "normal",
                "LARP_LOG": "info",
                "NO_COLOR": "1",
            }
        )
    else:
        env.update(
            {
                "LARP_CACHE_DIR": str(CACHE),
                "LARP_DATA_DIR": str(ROOT / "data"),
                "LARP_PIPELINE_CACHE_DIR": str(pipeline_dir),
                "LARP_FRAME_RATE": "60",
                "LARP_DLSS_PATH": str(dlss_dir),
                "LARP_FSR_PATH": str(fsr_dir),
                "LARP_DS_TRIGGERS": "0",
                "LARP_PROMPTS": "auto",
                "LARP_TRAINER": "1",
                "LARP_LOG": "info",
                "LARP_PRELOAD": "1",
                "LARP_PRELOAD_THREADS": "16",
                "LARP_PIPELINE_HOLD_PRIORITY": "normal",
                "LARP_PRELOAD_FLUSH_S": "1800",
                "LARP_KEEP_GRAPHICS_PIPELINES": "0",
                "LARP_KEEP_DRAWN_PIPELINES": "0",
                "LARP_PIPELINE_BLOBS": "1",
                "LARP_DSTORAGE_STAGING_MB": "128",
                "LARP_DLSS_CROP_PADDING": "1",
                "LARP_OPT_SHADOW_CACHE": "1",
                "LARP_DESCRIPTOR_STRIPES": "1",
                "LARP_TEXTURE_AT_CACHE": "1",
                "LARP_COPY_MEMO": "1",
                "LARP_FRAME_GENERATION": "off",
                "LARP_UPSCALER": "off",
                "NO_COLOR": "1",
            }
        )
    arguments = [str(exe_path), "run", str(title), "--execute", "--console", console, "--", "-skipToIIS"]
    stderr_path = EVIDENCE / "batch.stderr.log"
    stdout_path = EVIDENCE / "batch.stdout.log"
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = 0
    with stdout_path.open("wb") as out, stderr_path.open("wb") as err:
        return subprocess.Popen(
            arguments,
            cwd=ROOT,
            env=env,
            stdout=out,
            stderr=err,
            creationflags=subprocess.CREATE_NO_WINDOW,
            startupinfo=startup,
        )


def validate_log(requires_stored_shaders: bool) -> dict:
    raw_text = (EVIDENCE / "batch.stderr.log").read_text(encoding="utf-8", errors="replace")
    text = ANSI_RE.sub("", raw_text)
    if requires_stored_shaders and "without_a_stored_shader=0" not in text:
        raise RuntimeError("Lote reportou shader sem conteiner armazenado (without_a_stored_shader != 0)")
    m_done = re.search(r"preload done, leaving made=(\d+) blobs_not_written=0", text)
    if not m_done:
        raise RuntimeError("Preload nao confirmou conclusao com blobs_not_written=0")
    m_made = re.search(
        r"every queued one is made.*?made=(\d+).*?loaded_with_blob=(\d+).*?skipped_with_blob=(\d+).*?created_without_blob=(\d+)",
        text,
    )
    return {
        "made": int(m_done.group(1)),
        "loaded_with_blob": int(m_made.group(2)) if m_made else None,
        "skipped_with_blob": int(m_made.group(3)) if m_made else None,
        "created_without_blob": int(m_made.group(4)) if m_made else None,
    }


def update_coverage(plan: dict) -> None:
    after = PIPELINES / "created-pipelines.bin"
    if not (BASELINE.exists() and after.exists()):
        return
    base_keys = {pred.key_of(b) for b in pred.iter_pipeline_records(BASELINE)}
    obs_keys = {pred.key_of(b) for b in pred.iter_pipeline_records(after)}
    new_keys = obs_keys - base_keys
    pred_keys = set()
    for p in plan["phases"]:
        if p["id"].startswith("pred_"):
            for b in p["records"]:
                pred_keys.add(pred.key_of(b))
    hits = len(new_keys & pred_keys)
    save_json(
        COVERAGE,
        {
            "baseline_total": len(base_keys),
            "observed_total": len(obs_keys),
            "new_runtime_creations": len(new_keys),
            "predicted_pool": len(pred_keys),
            "exact_hits": hits,
            "hit_fraction": (hits / len(new_keys)) if new_keys else None,
            "updated": datetime.now().isoformat(timespec="seconds"),
        },
    )


def ensure_progress_ui() -> None:
    """Launch the dark-mode progress GUI unless disabled (--no-ui) or already open."""
    ui_script = ROOT / "show_v123_progress.py"
    if not ui_script.is_file():
        return
    try:
        ps_check = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-Command",
                "Get-CimInstance Win32_Process -Filter \"Name='pythonw.exe' or Name='python.exe'\" | Where-Object { $_.CommandLine -like '*show_v123_progress.py*' } | Measure-Object | Select-Object -ExpandProperty Count",
            ],
            capture_output=True,
            text=True,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
        )
        if ps_check.returncode == 0 and int((ps_check.stdout or "0").strip() or "0") > 0:
            return
    except Exception:
        pass
    py_exe = Path(sys.executable)
    pythonw = py_exe.with_name("pythonw.exe")
    runner = str(pythonw if pythonw.is_file() else py_exe)
    subprocess.Popen(
        [runner, str(ui_script)],
        cwd=ROOT,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
    )


def check_stop_requested(
    proc: subprocess.Popen | None,
    check: dict,
    total_items: int,
    p_idx: int,
    phase_total: int,
    phase: dict,
    phase_done: int,
    phase_items: int,
    b_start: int,
    b_end: int,
    blobs_total: int,
    dxil_total: int,
) -> bool:
    """Cooperatively pause compilation when `pattern-evidence/stop.request` exists."""
    if not STOP_REQ.is_file():
        return False
    try:
        STOP_REQ.unlink(missing_ok=True)
    except OSError:
        pass
    if proc is not None and proc.poll() is None:
        try:
            proc.terminate()
            proc.wait(timeout=10)
        except Exception:
            try:
                proc.kill()
                proc.wait(timeout=5)
            except Exception:
                pass
    save_json(
        STATE,
        {
            **check,
            "total": total_items,
            "phase": "Pausada",
            "phase_index": p_idx + 1,
            "phase_total": phase_total,
            "phase_id": phase["id"],
            "phase_title": phase["title"],
            "phase_done": phase_done,
            "phase_items": phase_items,
            "batch_start": b_start,
            "batch_end": b_end,
            "blobs_total": blobs_total,
            "shaders_dxil": dxil_total,
            "updated": datetime.now().isoformat(timespec="seconds"),
        },
    )
    print("Compilacao pausada com seguranca (checkpoint preservado).", flush=True)
    return True


def main() -> int:
    EVIDENCE.mkdir(parents=True, exist_ok=True)
    game_dir, title = get_title_exe()

    args = sys.argv[1:]
    preview = "--preview" in args
    rebuild = "--rebuild" in args
    unseen_only = "--unseen-only" in args
    no_ui = "--no-ui" in args
    verify_flag = "--verify" in args
    verify_hash_flag = "--verify-hash" in args
    repair_flag = "--repair" in args
    reset_progress_flag = "--reset-progress" in args
    wipe_cache_flag = "--wipe-cache" in args
    batch_size_arg = "auto"
    selected_phases: set[str] | None = set(UNSEEN_PHASE_IDS) if unseen_only else None
    exe_path = resolve_default_exe()
    console = "series-x"

    i = 0
    while i < len(args):
        arg = args[i]
        if arg in {"series-s", "series-x"}:
            console = arg
        elif arg == "--console" and i + 1 < len(args):
            i += 1
            console = args[i]
        elif arg == "--phases" and i + 1 < len(args):
            i += 1
            selected_phases = {x.strip() for x in args[i].split(",") if x.strip()}
        elif arg.startswith("--phases="):
            selected_phases = {x.strip() for x in arg.split("=", 1)[1].split(",") if x.strip()}
        elif arg == "--exe" and i + 1 < len(args):
            i += 1
            exe_path = Path(args[i])
        elif arg.startswith("--exe="):
            exe_path = Path(arg.split("=", 1)[1])
        elif arg == "--batch-size" and i + 1 < len(args):
            i += 1
            batch_size_arg = args[i].strip().lower()
        elif arg.startswith("--batch-size="):
            batch_size_arg = arg.split("=", 1)[1].strip().lower()
        elif arg in {
            "--preview",
            "--rebuild",
            "--unseen-only",
            "--no-ui",
            "--verify",
            "--verify-hash",
            "--repair",
            "--reset-progress",
            "--wipe-cache",
        }:
            pass
        elif not arg.startswith("-"):
            raise ValueError(f"Console invalido: {arg}")
        else:
            raise ValueError(f"Argumento desconhecido: {arg}")
        i += 1

    if verify_flag or verify_hash_flag:
        if not repair_flag:
            report = verify_cache_integrity(game_dir, full_hash=verify_hash_flag, delete_corrupt=False)
            print(json.dumps(report, ensure_ascii=False, indent=2))
            return 0

    if console not in {"series-s", "series-x"}:
        raise ValueError(f"Console invalido: {console}")
    if not exe_path.is_file():
        raise FileNotFoundError(f"Executavel do LARP nao encontrado: {exe_path}")

    check_path = CHECK
    plan_cache_path = PLAN_CACHE
    if unseen_only:
        check_path = EVIDENCE / "checkpoint-unseen.json"
        plan_cache_path = EVIDENCE / "plan_cache_unseen.pkl"
    elif selected_phases is not None:
        check_path = EVIDENCE / "checkpoint-custom.json"

    if preview:
        plan, plan_sha = load_or_build_plan(game_dir, force_rebuild=rebuild, plan_cache_path=plan_cache_path)
        print(json.dumps({**plan["summary"], "plan_sha256": plan_sha, "exe": str(exe_path)}, ensure_ascii=False, indent=2))
        return 0

    lock = LOCK.open("a+b")
    try:
        import msvcrt

        lock.seek(0)
        msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        print("Outra compilacao ja esta em andamento.")
        return 2

    try:
        STOP_REQ.unlink(missing_ok=True)
    except OSError:
        pass

    if not no_ui:
        ensure_progress_ui()

    try:
        if game_running():
            save_json(
                STATE,
                {
                    "phase": "Aguardando o jogo fechar",
                    "phase_index": 0,
                    "phase_total": 10,
                    "phase_title": "Preparando plano de compilacao",
                    "done": 0,
                    "total": 0,
                    "published": 0,
                    "blobs_total": 0,
                    "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                    "updated": datetime.now().isoformat(timespec="seconds"),
                },
            )
            while game_running():
                time.sleep(10)

        save_json(
            STATE,
            {
                "phase": "Analisando evidencias e gerando fila",
                "phase_index": 0,
                "phase_total": 10,
                "phase_title": "Carregando catalogos e padroes",
                "done": 0,
                "total": 0,
                "published": 0,
                "blobs_total": 0,
                "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                "updated": datetime.now().isoformat(timespec="seconds"),
            },
        )

        if wipe_cache_flag:
            print("Limpando cache compilado (.blob / .dxil) mantendo data/ intacto...", flush=True)
            for p_dir in (SHADERS_CACHE, BATCH):
                if p_dir.is_dir():
                    shutil.rmtree(p_dir, ignore_errors=True)
            prod_scope_w = find_prod_scope()
            if prod_scope_w is not None and prod_scope_w.is_dir():
                shutil.rmtree(prod_scope_w, ignore_errors=True)
            for p_file in (
                EVIDENCE / "original.txt",
                EVIDENCE / "published.txt",
                JOURNAL,
                BASELINE,
                PIPELINES / "created-pipelines.bin",
                PIPELINES / "created-shaders.bin",
            ):
                p_file.unlink(missing_ok=True)

        if reset_progress_flag or wipe_cache_flag:
            for cp in (CHECK, EVIDENCE / "checkpoint-unseen.json", EVIDENCE / "checkpoint-custom.json"):
                cp.unlink(missing_ok=True)

        if repair_flag:
            print("Verificando integridade (BLAKE3 completo) e limpando arquivos corrompidos antes do reparo...", flush=True)
            rep = verify_cache_integrity(game_dir, full_hash=True, delete_corrupt=True)
            print(
                f"Diagnostico pre-reparo: valid_blobs={rep['valid_blobs']} corrupt_blobs={rep['corrupt_blobs']} "
                f"missing={rep['missing_deleted_blobs']} valid_dxils={rep['valid_dxils']} corrupt_dxils={rep['corrupt_dxils']}",
                flush=True,
            )
            prod_scope_rep = find_prod_scope()
            valid_now = sorted(scan_blobs(prod_scope_rep))
            atomic(EVIDENCE / "original.txt", ("\n".join(valid_now) + ("\n" if valid_now else "")).encode("utf-8"))
            if (EVIDENCE / "published.txt").is_file():
                pub_now = sorted(set(valid_now) & {x.strip() for x in (EVIDENCE / "published.txt").read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip()})
                atomic(EVIDENCE / "published.txt", ("\n".join(pub_now) + ("\n" if pub_now else "")).encode("utf-8"))
            if check_path.is_file():
                check_path.unlink()

        plan, plan_sha = load_or_build_plan(game_dir, force_rebuild=rebuild, plan_cache_path=plan_cache_path)
        all_phases = plan["phases"]
        phases = [p for p in all_phases if selected_phases is None or p["id"] in selected_phases]
        total_items = sum(len(p["records"]) for p in phases)
        phase_total = len(phases)
        ram_gb = detect_total_ram_gb()
        print(
            f"Usando executavel LARP: {exe_path} | fases={phase_total} | itens={total_items} | "
            f"RAM={ram_gb:.1f} GiB | batch_size={batch_size_arg}",
            flush=True,
        )

        initial_check = {
            "plan_sha256": plan_sha,
            "phase_idx": 0,
            "phase_done": 0,
            "done": 0,
            "published": 0,
            "seconds": 0,
            "exe": str(exe_path),
        }
        check = json.loads(check_path.read_text(encoding="utf-8")) if check_path.is_file() else initial_check
        if check.get("plan_sha256") != plan_sha:
            check = initial_check

        seed_dstorage_cache()
        prod_scope = find_prod_scope()
        known_blobs = scan_blobs(prod_scope)
        if not (EVIDENCE / "original.txt").exists() and known_blobs:
            atomic(EVIDENCE / "original.txt", "\n".join(sorted(known_blobs)).encode("utf-8"))
        elif (EVIDENCE / "original.txt").exists():
            known_blobs |= {x.strip() for x in (EVIDENCE / "original.txt").read_text(encoding="utf-8").splitlines() if x.strip()}

        # Ensure seed & batch shaders contain the full merged shaders_map (without mutating created-pipelines.bin when skipped)
        if not (PIPELINES / "created-shaders.bin").is_file() or not (PIPELINES / "created-pipelines.bin").is_file():
            prepare_seed_catalog(plan)
        batch_shaders_synced = False

        started_iso = datetime.now().isoformat(timespec="seconds")

        for p_idx in range(check["phase_idx"], phase_total):
            phase = phases[p_idx]
            records = phase["records"]
            quad_keys = phase["quad_keys"]
            p_len = len(records)

            if p_len == 0:
                check["phase_idx"] = p_idx + 1
                check["phase_done"] = 0
                save_json(check_path, check)
                continue

            if phase["kind"] == "seed":
                prepare_seed_catalog(plan)
                start = 0
                end = p_len
                while game_running():
                    save_json(
                        STATE,
                        {
                            **check,
                            "total": total_items,
                            "phase": "Aguardando o jogo fechar",
                            "phase_index": p_idx + 1,
                            "phase_total": phase_total,
                            "phase_id": phase["id"],
                            "phase_title": phase["title"],
                            "phase_done": 0,
                            "phase_items": p_len,
                            "batch_start": 0,
                            "batch_end": end,
                            "blobs_total": len(known_blobs),
                            "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                            "started_at": started_iso,
                            "updated": datetime.now().isoformat(timespec="seconds"),
                        },
                    )
                    time.sleep(15)

                began = time.monotonic()
                for attempt in range(3):
                    began = time.monotonic()
                    last_scan = 0.0
                    live_blobs = len(known_blobs)
                    live_dxil = count_shader_dxils(SHADERS_CACHE)
                    proc = launch_larp(title, console, PIPELINES, exe_path)
                    paused_mid_seed = False
                    while proc.poll() is None:
                        now_m = time.monotonic()
                        if now_m - last_scan >= 6.0:
                            prod_scope = prod_scope or find_prod_scope()
                            live_blobs = count_blobs_fast(prod_scope)
                            live_dxil = count_shader_dxils(SHADERS_CACHE)
                            last_scan = now_m
                        if check_stop_requested(
                            proc, check, total_items, p_idx, phase_total, phase, 0, p_len, 0, end, live_blobs, live_dxil
                        ):
                            paused_mid_seed = True
                            break
                        b_q, b_rem = parse_live_progress_from_log()
                        save_json(
                            STATE,
                            {
                                **check,
                                "total": total_items,
                                "phase": "Compilando",
                                "phase_index": p_idx + 1,
                                "phase_total": phase_total,
                                "phase_id": phase["id"],
                                "phase_title": phase["title"],
                                "phase_done": 0,
                                "phase_items": p_len,
                                "batch_start": 0,
                                "batch_end": end,
                                "batch_queued": b_q,
                                "batch_remaining": b_rem,
                                "batch_seconds": round(now_m - began),
                                "blobs_total": live_blobs,
                                "shaders_dxil": live_dxil,
                                "started_at": started_iso,
                                "updated": datetime.now().isoformat(timespec="seconds"),
                            },
                        )
                        time.sleep(2)
                    if paused_mid_seed:
                        return 0
                    try:
                        log_stats = validate_log(phase["requires_stored_shaders"])
                        break
                    except RuntimeError:
                        if attempt == 2:
                            raise
                        save_json(
                            STATE,
                            {
                                **check,
                                "total": total_items,
                                "phase": "Repetindo lote",
                                "phase_index": p_idx + 1,
                                "phase_total": phase_total,
                                "phase_id": phase["id"],
                                "phase_title": phase["title"],
                                "phase_done": 0,
                                "phase_items": p_len,
                                "batch_start": 0,
                                "batch_end": end,
                                "blobs_total": len(known_blobs),
                                "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                                "updated": datetime.now().isoformat(timespec="seconds"),
                            },
                        )
                        time.sleep(3)

                prod_scope = find_prod_scope()
                if prod_scope is None:
                    raise RuntimeError("Pasta blobs-windows-*-plain nao foi criada apos Fase 1")
                now_blobs = scan_blobs(prod_scope)
                fresh = now_blobs - known_blobs
                for rel in fresh:
                    if not verify_blob((prod_scope / rel).read_bytes()):
                        raise ValueError(f"Blob invalido: {rel}")
                known_blobs |= fresh
                atomic(EVIDENCE / "original.txt", "\n".join(sorted(known_blobs)).encode("utf-8"))

                elapsed = round(time.monotonic() - began)
                dxil_cnt = count_shader_dxils(SHADERS_CACHE)
                with JOURNAL.open("a", encoding="utf-8") as j:
                    j.write(
                        json.dumps(
                            {
                                "phase": phase["id"],
                                "start": 0,
                                "end": end,
                                "added_blobs": len(fresh),
                                "blobs_total": len(known_blobs),
                                "shaders_dxil": dxil_cnt,
                                "seconds": elapsed,
                                **log_stats,
                            }
                        )
                        + "\n"
                    )
                check["phase_idx"] = p_idx + 1
                check["phase_done"] = 0
                check["done"] += end
                check["published"] += len(fresh)
                check["seconds"] += elapsed
                save_json(check_path, check)
                continue

            # Batch phases (Phases 2..10)
            if prod_scope is None:
                prod_scope = find_prod_scope()
                if prod_scope is None:
                    raise RuntimeError("Pasta blobs-windows-*-plain ausente antes das fases em lote")
            BATCH.mkdir(parents=True, exist_ok=True)
            batch_scope = BATCH / prod_scope.name
            if not batch_scope.exists():
                subprocess.run(
                    ["cmd", "/c", "mklink", "/J", str(batch_scope), str(prod_scope)],
                    check=True,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            if not batch_shaders_synced:
                write_merged_shaders(plan["shaders_map"], BATCH / "created-shaders.bin")
                batch_shaders_synced = True
            atomic(BATCH / "drawn-pipelines.txt", b"")

            quad_set = set(quad_keys)
            default_bs = int(phase.get("batch_size", 8192))
            if batch_size_arg == "max":
                batch_size = max(1, p_len)
            elif batch_size_arg == "auto":
                rec_bs = recommend_batch_size(ram_gb)
                if phase["id"] in ("quad_observed", "pred_quad_variants") or (quad_keys and len(quad_keys) == p_len):
                    batch_size = max(4096, rec_bs // 2)
                else:
                    batch_size = rec_bs
            else:
                try:
                    batch_size = max(256, int(batch_size_arg))
                except ValueError:
                    batch_size = default_bs

            while check["phase_done"] < p_len:
                start = check["phase_done"]
                # Keep fast 256-item smoke check only on small/default batch sizes
                step = 256 if (p_idx == 1 and start == 0 and batch_size < 16384) else batch_size
                end = min(start + step, p_len)

                if check_stop_requested(
                    None, check, total_items, p_idx, phase_total, phase, start, p_len, start, end,
                    len(known_blobs), count_shader_dxils(SHADERS_CACHE)
                ):
                    return 0

                while game_running():
                    save_json(
                        STATE,
                        {
                            **check,
                            "total": total_items,
                            "phase": "Aguardando o jogo fechar",
                            "phase_index": p_idx + 1,
                            "phase_total": phase_total,
                            "phase_id": phase["id"],
                            "phase_title": phase["title"],
                            "phase_done": start,
                            "phase_items": p_len,
                            "batch_start": start,
                            "batch_end": end,
                            "blobs_total": len(known_blobs),
                            "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                            "updated": datetime.now().isoformat(timespec="seconds"),
                        },
                    )
                    time.sleep(15)

                batch_records = records[start:end]
                atomic(BATCH / "created-pipelines.bin", pred.frame_records(batch_records))
                if quad_keys:
                    if len(quad_keys) == p_len:
                        batch_quads = quad_keys[start:end]
                    else:
                        batch_quads = [k for b in batch_records if (k := pred.key_of(b)) in quad_set]
                    atomic(BATCH / "quad-pipelines.txt", ("\n".join(batch_quads) + "\n").encode("utf-8"))
                else:
                    atomic(BATCH / "quad-pipelines.txt", b"")

                for attempt in range(3):
                    began = time.monotonic()
                    last_scan = 0.0
                    live_blobs = len(known_blobs)
                    live_dxil = count_shader_dxils(SHADERS_CACHE)
                    proc = launch_larp(title, console, BATCH, exe_path)
                    paused_mid_batch = False
                    while proc.poll() is None:
                        now_m = time.monotonic()
                        if now_m - last_scan >= 6.0:
                            live_blobs = count_blobs_fast(prod_scope)
                            live_dxil = count_shader_dxils(SHADERS_CACHE)
                            last_scan = now_m
                        if check_stop_requested(
                            proc, check, total_items, p_idx, phase_total, phase, start, p_len, start, end,
                            live_blobs, live_dxil
                        ):
                            paused_mid_batch = True
                            break
                        b_q, b_rem = parse_live_progress_from_log()
                        save_json(
                            STATE,
                            {
                                **check,
                                "total": total_items,
                                "phase": "Compilando",
                                "phase_index": p_idx + 1,
                                "phase_total": phase_total,
                                "phase_id": phase["id"],
                                "phase_title": phase["title"],
                                "phase_done": start,
                                "phase_items": p_len,
                                "batch_start": start,
                                "batch_end": end,
                                "batch_queued": b_q,
                                "batch_remaining": b_rem,
                                "batch_seconds": round(now_m - began),
                                "blobs_total": live_blobs,
                                "shaders_dxil": live_dxil,
                                "updated": datetime.now().isoformat(timespec="seconds"),
                            },
                        )
                        time.sleep(2)
                    if paused_mid_batch:
                        return 0
                    try:
                        log_stats = validate_log(phase["requires_stored_shaders"])
                        break
                    except RuntimeError:
                        if attempt == 2:
                            raise
                        save_json(
                            STATE,
                            {
                                **check,
                                "total": total_items,
                                "phase": "Repetindo lote",
                                "phase_index": p_idx + 1,
                                "phase_total": phase_total,
                                "phase_id": phase["id"],
                                "phase_title": phase["title"],
                                "phase_done": start,
                                "phase_items": p_len,
                                "batch_start": start,
                                "batch_end": end,
                                "blobs_total": len(known_blobs),
                                "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                                "updated": datetime.now().isoformat(timespec="seconds"),
                            },
                        )
                        time.sleep(3)

                now_blobs = scan_blobs(prod_scope)
                fresh = now_blobs - known_blobs
                for rel in fresh:
                    if not verify_blob((prod_scope / rel).read_bytes()):
                        raise ValueError(f"Blob invalido: {rel}")
                known_blobs |= fresh
                atomic(EVIDENCE / "original.txt", "\n".join(sorted(known_blobs)).encode("utf-8"))

                manifest = EVIDENCE / "published.txt"
                published_set = (
                    {x.strip() for x in manifest.read_text(encoding="utf-8").splitlines() if x.strip()}
                    if manifest.is_file()
                    else set()
                )
                published_set |= fresh
                atomic(manifest, "\n".join(sorted(published_set)).encode("utf-8"))

                elapsed = round(time.monotonic() - began)
                dxil_cnt = count_shader_dxils(SHADERS_CACHE)
                with JOURNAL.open("a", encoding="utf-8") as j:
                    j.write(
                        json.dumps(
                            {
                                "phase": phase["id"],
                                "start": start,
                                "end": end,
                                "added_blobs": len(fresh),
                                "blobs_total": len(known_blobs),
                                "shaders_dxil": dxil_cnt,
                                "seconds": elapsed,
                                **log_stats,
                            }
                        )
                        + "\n"
                    )
                check["phase_done"] = end
                check["done"] += end - start
                check["published"] = len(published_set)
                check["seconds"] += elapsed
                save_json(check_path, check)

            check["phase_idx"] = p_idx + 1
            check["phase_done"] = 0
            save_json(check_path, check)

        seal_warm_manifest(title, console, exe_path, plan)
        update_coverage(plan)
        save_json(
            STATE,
            {
                **check,
                "total": total_items,
                "phase": "Concluida",
                "phase_index": phase_total,
                "phase_total": phase_total,
                "phase_id": "done",
                "phase_title": f"Todas as {phase_total} fases concluidas",
                "phase_done": 1,
                "phase_items": 1,
                "blobs_total": len(known_blobs),
                "shaders_dxil": count_shader_dxils(SHADERS_CACHE),
                "updated": datetime.now().isoformat(timespec="seconds"),
            },
        )
        return 0
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}" if str(exc) else type(exc).__name__
        prev = json.loads(STATE.read_text(encoding="utf-8")) if STATE.is_file() else {}
        save_json(
            STATE,
            {
                **prev,
                "phase": "Interrompida",
                "error": err_msg,
                "updated": datetime.now().isoformat(timespec="seconds"),
            },
        )
        raise


if __name__ == "__main__":
    raise SystemExit(main())
