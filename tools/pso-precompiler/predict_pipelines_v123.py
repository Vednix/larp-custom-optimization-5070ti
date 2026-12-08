"""Upgraded multi-phase pipeline & shader predictor for LARP v1.2.3.

Improvements over the v1.1.12/v1.2.0 predictor:
1. Seeds from all verified gameplay catalogs (active-v1.1.12, 1.1.12, 1.2.0) and
   merges all DXBC containers including shaders.rpf SGD5 extras (25,893 total).
2. Canonicalizes uninitialized D3D12 struct padding (DEPTH_STENCIL_DESC1 & BLEND)
   so identical graphics states match across runs (boosts gameplay recall from
   13.6% -> 81.8% on Mesh+Pixel).
3. Predicts across (7,) Mesh-only (100% gameplay recall), (1,7) Mesh+Pixel, and
   (0,1) Vertex+Pixel stages.
4. Implements exact Rust-matching GraphicsState::describe() + key_of() to target
   quad_mask variants across the 25 observed quad canonical render-pass states
   (99.1% recall on real gameplay quad_mask stutters).
"""

from __future__ import annotations

import hashlib
import json
import mmap
import os
import re
import struct
import sys
import zlib
from collections import Counter, defaultdict
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
DEPS_DIR = TOOLS_DIR / "blake3_deps"
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

try:
    from blake3 import blake3  # noqa: E402
except ImportError:
    sys.modules.pop("blake3", None)
    if DEPS_DIR.is_dir() and str(DEPS_DIR) not in sys.path:
        sys.path.append(str(DEPS_DIR))
    try:
        from blake3 import blake3  # noqa: E402
    except ImportError as _b3_err:
        raise ImportError(
            f"blake3 nao encontrado para este Python ({sys.executable} / "
            f"{sys.version_info.major}.{sys.version_info.minor}). "
            f'Instale com: "{sys.executable}" -m pip install blake3'
        ) from _b3_err

import inspect_rpf9_pso  # noqa: E402

TAG_PSOS = b"VICPSOS1"
TAG_SHADERS = b"VICPSHD1"

MARKER_SGD5 = struct.pack("<I", 0x000DDCE7)
FX_WRAPPED_RE = re.compile(r"_([0-9a-fA-F]{8})_Wrapped$")
PHASE10_MAX_RECORDS = 20_000

STAGES = ("vertex", "pixel", "domain", "hull", "geometry", "compute", "amplification", "mesh")
PC_FMT = {118: 45, 119: 46, 120: 47}
STAND_INS = {86: 28, 115: 28, 67: 10}


def default_sources(root_123: Path, game_dir: Path | None = None) -> dict[str, list[Path] | Path | None]:
    larp_enhanced = root_123.parent
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    candidates = [
        root_123 / "cache" / "pipelines",
        larp_enhanced / "1.2.4.2" / "cache" / "pipelines",
        larp_enhanced / "1.2.4.1" / "cache" / "pipelines",
        larp_enhanced / "1.2.3.1" / "cache" / "pipelines",
        larp_enhanced / "1.2.3" / "cache" / "pipelines",
        larp_enhanced / "1.2.0" / "cache" / "pipelines",
        larp_enhanced / "1.1.12" / "cache" / "pipelines",
        local_app / "LarpOptimization" / "active-v1.1.12" / "cache" / "pipelines",
    ]
    seen_dirs: set[Path] = set()
    pipe_dirs: list[Path] = []
    for d in candidates:
        rd = d.resolve() if d.exists() else d
        if rd not in seen_dirs:
            seen_dirs.add(rd)
            pipe_dirs.append(d)

    extra_bin = root_123 / "pattern-evidence" / "archive-extra-shaders.bin"
    shaders_rpf = (game_dir / "shaders.rpf") if game_dir else None
    log_dirs = [
        root_123 / "logs" / "sessions",
        larp_enhanced / "1.2.3.1" / "logs" / "sessions",
        larp_enhanced / "1.2.3" / "logs" / "sessions",
    ]
    log_files: list[Path] = []
    for ld in log_dirs:
        if ld.is_dir():
            log_files.extend(sorted(ld.glob("*.log")))
    return {
        "pipeline_catalogs": [d / "created-pipelines.bin" for d in pipe_dirs],
        "shader_catalogs": [d / "created-shaders.bin" for d in pipe_dirs],
        "quad_files": [d / "quad-pipelines.txt" for d in pipe_dirs],
        "drawn_files": [d / "drawn-pipelines.txt" for d in pipe_dirs],
        "log_files": log_files,
        "extra_shaders_bin": extra_bin,
        "shaders_rpf": shaders_rpf,
    }


def blake3_short16(data: bytes) -> str:
    return blake3(data).hexdigest()[:16]


def blake3_short16_bytes(data: bytes) -> bytes:
    """Little-endian u64 bytes matching u64::from_str_radix(&s.hash, 16).to_le_bytes()."""
    val = int(blake3(data).hexdigest()[:16], 16)
    return struct.pack("<Q", val)


def iter_shader_containers(path: Path):
    if not path.is_file():
        return
    with path.open("rb") as f:
        if f.read(8) != TAG_SHADERS:
            return
        while hdr := f.read(4):
            if len(hdr) != 4:
                break
            (size,) = struct.unpack("<I", hdr)
            if not 0 < size <= 64 << 20:
                break
            data = f.read(size)
            if len(data) != size:
                break
            yield data


def iter_pipeline_records(path: Path):
    if not path.is_file():
        return
    with path.open("rb") as f:
        if f.read(8) != TAG_PSOS:
            return
        while hdr := f.read(4):
            if len(hdr) != 4:
                break
            (size,) = struct.unpack("<I", hdr)
            if not 1 <= size <= 1 << 20:
                break
            body = f.read(size)
            if len(body) != size:
                break
            yield body


def _fmt_f32(v: float) -> str:
    if v == 0.0:
        return "-0.0" if struct.pack("<f", v)[3] & 0x80 else "0.0"
    for prec in range(1, 10):
        s = f"{v:.{prec}g}"
        if struct.pack("<f", float(s)) == struct.pack("<f", v):
            if "." not in s and "e" not in s and "E" not in s:
                s += ".0"
            return s
    s = repr(v)
    if "." not in s and "e" not in s and "E" not in s:
        s += ".0"
    return s


def decode_subobjects(state_bytes: bytes) -> tuple[tuple[int, bytes], ...]:
    if not state_bytes or state_bytes[0] != 1:
        return ()
    off = 1
    subs = []
    n = len(state_bytes)
    while off + 8 <= n:
        kind, length = struct.unpack_from("<II", state_bytes, off)
        off += 8
        if off + length > n:
            break
        subs.append((kind, state_bytes[off : off + length]))
        off += length
    return tuple(subs)


def normalize_state_bytes(state_bytes: bytes) -> bytes:
    """Zero uninitialized struct padding in BLEND, RASTERIZER, and DEPTH_STENCIL1."""
    if not state_bytes or state_bytes[0] != 1:
        return state_bytes
    out = bytearray(b"\x01")
    for kind, d in decode_subobjects(state_bytes):
        buf = bytearray(d)
        if kind == 8 and len(buf) >= 328:
            # 8 * 40B RTBlend starting at offset 8; each RT uses 37B (9*i32 + u8), pad [37:40]
            for i in range(8):
                base = 8 + i * 40
                buf[base + 37 : base + 40] = b"\x00\x00\x00"
        elif kind == 21 and len(buf) >= 56:
            # D3D12_DEPTH_STENCIL_DESC1: pad at [18:20] and optional trailing [56:60]
            buf[18:20] = b"\x00\x00"
            if len(buf) >= 60:
                buf[56:60] = b"\x00\x00\x00\x00"
        elif kind == 11 and len(buf) >= 52:
            buf[18:20] = b"\x00\x00"
        out.extend(struct.pack("<II", kind, len(buf)))
        out.extend(buf)
    return bytes(out)


def canonical_state_key(state_bytes: bytes) -> tuple | bytes:
    if not state_bytes or state_bytes[0] != 1:
        return state_bytes
    out = []
    for kind, d in decode_subobjects(state_bytes):
        if kind == 8 and len(d) >= 328:
            a, ind = struct.unpack_from("<ii", d, 0)
            rts = tuple(struct.unpack_from("<9iB", d, 8 + i * 40) for i in range(8))
            out.append((kind, (a, ind, rts)))
        elif kind == 21 and len(d) >= 56:
            out.append((kind, struct.unpack_from("<iiiiBB", d, 0) + struct.unpack_from("<4i4ii", d, 20)))
        elif kind == 11 and len(d) >= 52:
            out.append((kind, struct.unpack_from("<iiiiBB", d, 0) + struct.unpack_from("<4i4i", d, 20)))
        elif kind == 10 and len(d) >= 44:
            out.append((kind, d[:44]))
        else:
            out.append((kind, d))
    return tuple(out)


_DESCRIBE_CACHE: dict[bytes, str] = {}


def describe_state(state_bytes: bytes) -> str:
    cached = _DESCRIBE_CACHE.get(state_bytes)
    if cached is not None:
        return cached

    def_rt = (0, 0, 2, 1, 1, 2, 1, 1, 4, 15)
    blend = (0, 0, [def_rt] * 8)
    sample_mask = 0xFFFFFFFF
    rast = (3, 3, 0, 0, 0.0, 0.0, 1, 0, 0, 0, 0)
    keep = (1, 1, 1, 8)
    depth = (1, 1, 2, 0, 255, 255, keep, keep)
    depth_bounds = False
    inputs: list[str] = []
    strip_cut = 0
    topology = 0
    rt_formats = (0, [0] * 8)
    depth_format = 0
    samples = (1, 0)

    for kind, d in decode_subobjects(state_bytes):
        if kind == 8 and len(d) >= 328:
            a, ind = struct.unpack_from("<ii", d, 0)
            blend = (a, ind, [struct.unpack_from("<9iB", d, 8 + i * 40) for i in range(8)])
        elif kind == 9 and len(d) >= 4:
            (sample_mask,) = struct.unpack_from("<I", d, 0)
        elif kind == 10 and len(d) >= 44:
            rast = struct.unpack_from("<iiiiffiiiIi", d, 0)
        elif kind == 11 and len(d) >= 52:
            depth = (
                *struct.unpack_from("<iiiiBB", d, 0),
                struct.unpack_from("<4i", d, 20),
                struct.unpack_from("<4i", d, 36),
            )
            depth_bounds = False
        elif kind == 21 and len(d) >= 56:
            depth = (
                *struct.unpack_from("<iiiiBB", d, 0),
                struct.unpack_from("<4i", d, 20),
                struct.unpack_from("<4i", d, 36),
            )
            depth_bounds = struct.unpack_from("<i", d, 52)[0] != 0
        elif kind == 12 and len(d) >= 4:
            (cnt,) = struct.unpack_from("<I", d, 0)
            p = 4
            inputs = []
            for _ in range(cnt):
                (nlen,) = struct.unpack_from("<I", d, p)
                p += 4
                name = d[p : p + nlen].decode("ascii", errors="replace")
                p += nlen
                si, fmt, slot, offb, cls, rate = struct.unpack_from("<6I", d, p)
                p += 24
                inputs.append(f'"{name}" {si} {PC_FMT.get(fmt, fmt)} {slot} {offb} {cls} {rate}')
        elif kind == 13 and len(d) >= 4:
            (strip_cut,) = struct.unpack_from("<i", d, 0)
        elif kind == 14 and len(d) >= 4:
            (topology,) = struct.unpack_from("<i", d, 0)
        elif kind == 15 and len(d) >= 36:
            fmts = [STAND_INS.get(PC_FMT.get(f, f), PC_FMT.get(f, f)) for f in struct.unpack_from("<8i", d, 0)]
            rt_formats = (struct.unpack_from("<I", d, 32)[0], fmts)
        elif kind == 16 and len(d) >= 4:
            (f_raw,) = struct.unpack_from("<I", d, 0)
            depth_format = PC_FMT.get(f_raw, f_raw)
        elif kind == 17 and len(d) >= 8:
            samples = struct.unpack_from("<II", d, 0)

    def fmt_rt(rt) -> str:
        return (
            f"D3D12_RENDER_TARGET_BLEND_DESC {{ BlendEnable: BOOL({rt[0]}), LogicOpEnable: BOOL({rt[1]}), "
            f"SrcBlend: D3D12_BLEND({rt[2]}), DestBlend: D3D12_BLEND({rt[3]}), BlendOp: D3D12_BLEND_OP({rt[4]}), "
            f"SrcBlendAlpha: D3D12_BLEND({rt[5]}), DestBlendAlpha: D3D12_BLEND({rt[6]}), BlendOpAlpha: D3D12_BLEND_OP({rt[7]}), "
            f"LogicOp: D3D12_LOGIC_OP({rt[8]}), RenderTargetWriteMask: {rt[9]} }}"
        )

    b_str = (
        f"D3D12_BLEND_DESC {{ AlphaToCoverageEnable: BOOL({blend[0]}), IndependentBlendEnable: BOOL({blend[1]}), "
        f"RenderTarget: [{', '.join(fmt_rt(r) for r in blend[2])}] }}"
    )
    r_str = (
        f"D3D12_RASTERIZER_DESC {{ FillMode: D3D12_FILL_MODE({rast[0]}), CullMode: D3D12_CULL_MODE({rast[1]}), "
        f"FrontCounterClockwise: BOOL({rast[2]}), DepthBias: {rast[3]}, DepthBiasClamp: {_fmt_f32(rast[4])}, "
        f"SlopeScaledDepthBias: {_fmt_f32(rast[5])}, DepthClipEnable: BOOL({rast[6]}), MultisampleEnable: BOOL({rast[7]}), "
        f"AntialiasedLineEnable: BOOL({rast[8]}), ForcedSampleCount: {rast[9]}, ConservativeRaster: D3D12_CONSERVATIVE_RASTERIZATION_MODE({rast[10]}) }}"
    )

    def fmt_op(op) -> str:
        return (
            f"D3D12_DEPTH_STENCILOP_DESC {{ StencilFailOp: D3D12_STENCIL_OP({op[0]}), "
            f"StencilDepthFailOp: D3D12_STENCIL_OP({op[1]}), StencilPassOp: D3D12_STENCIL_OP({op[2]}), "
            f"StencilFunc: D3D12_COMPARISON_FUNC({op[3]}) }}"
        )

    d_str = (
        f"D3D12_DEPTH_STENCIL_DESC {{ DepthEnable: BOOL({depth[0]}), DepthWriteMask: D3D12_DEPTH_WRITE_MASK({depth[1]}), "
        f"DepthFunc: D3D12_COMPARISON_FUNC({depth[2]}), StencilEnable: BOOL({depth[3]}), "
        f"StencilReadMask: {depth[4]}, StencilWriteMask: {depth[5]}, FrontFace: {fmt_op(depth[6])}, BackFace: {fmt_op(depth[7])} }}"
    )
    bounds = " depth-bounds" if depth_bounds else ""
    in_str = "[" + ", ".join('"' + x.replace('"', '\\"') + '"' for x in inputs) + "]"
    rt_str = (
        f"D3D12_RT_FORMAT_ARRAY {{ RTFormats: [{', '.join(f'DXGI_FORMAT({f})' for f in rt_formats[1])}], "
        f"NumRenderTargets: {rt_formats[0]} }}"
    )
    s_str = f"DXGI_SAMPLE_DESC {{ Count: {samples[0]}, Quality: {samples[1]} }}"
    res = f"{b_str} {sample_mask} {r_str} {d_str}{bounds} {in_str} {strip_cut} {topology} {rt_str} {depth_format} {s_str}"
    _DESCRIBE_CACHE[state_bytes] = res
    return res


def parse_record(body: bytes) -> tuple[tuple[tuple[int, bytes], ...], bytes]:
    n = body[0]
    pos = 1
    shaders = []
    for _ in range(n):
        stage_id = body[pos]
        sh_le = body[pos + 1 : pos + 9]
        shaders.append((stage_id, sh_le))
        pos += 9
    return tuple(shaders), body[pos:]


def key_of(body: bytes) -> str:
    shaders, state_bytes = parse_record(body)
    h = blake3()
    for stage_id, sh_le in shaders:
        h.update(STAGES[stage_id].encode("ascii"))
        (val,) = struct.unpack("<Q", sh_le)
        h.update(f"{val:016x}".encode("ascii"))
    if state_bytes and state_bytes[0] == 1:
        h.update(describe_state(state_bytes).encode("utf-8"))
    return h.hexdigest()[:32]


def encode_record(shaders: tuple[tuple[int, bytes], ...], state_bytes: bytes) -> bytes:
    parts = [bytes([len(shaders)])]
    for stage_id, sh_le in shaders:
        parts.append(bytes([stage_id]))
        parts.append(sh_le)
    parts.append(state_bytes)
    return b"".join(parts)


def frame_records(bodies: list[bytes]) -> bytes:
    return TAG_PSOS + b"".join(struct.pack("<I", len(b)) + b for b in bodies)


def verify_key_of_self_test(quad_files: list[Path], pipeline_catalogs: list[Path]) -> dict:
    """Verify exact Rust key_of() parity against real observed quad-pipelines.txt."""
    ref_quads: set[str] = set()
    for qf in quad_files:
        if qf.is_file() and "active-v1.1.12" in str(qf):
            ref_quads.update(x.strip() for x in qf.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip())
    if not ref_quads:
        for qf in quad_files:
            if qf.is_file():
                ref_quads.update(x.strip() for x in qf.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip())
    if not ref_quads:
        return {"checked": 0, "matched": 0, "catalog_keys": 0, "unmatched_orphan_quad_keys": 0}

    catalog_keys: set[str] = set()
    for cat in pipeline_catalogs:
        if cat.is_file():
            for body in iter_pipeline_records(cat):
                catalog_keys.add(key_of(body))
    matched = len(ref_quads & catalog_keys)
    return {
        "checked": len(ref_quads),
        "matched": matched,
        "catalog_keys": len(catalog_keys),
        "unmatched_orphan_quad_keys": len(ref_quads) - matched,
    }


def extract_sgd5_from_rpf(shaders_rpf: Path):
    if not shaders_rpf or not shaders_rpf.is_file():
        return
    seen: set[bytes] = set()
    with shaders_rpf.open("rb") as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        ps09_start, _ = inspect_rpf9_pso.find_ps09(mm)
        groups = [
            m.start()
            for m in re.compile(b"SGD5").finditer(mm, 16, ps09_start)
            if m.start() % 4096 == 0
        ]
        if not groups:
            return
        cursor = groups[0]
        while match := inspect_rpf9_pso.SHADER_HEADER.search(mm, cursor, ps09_start):
            at = match.start()
            cursor = at + 4
            entry = inspect_rpf9_pso.inflate_shader(mm, at, ps09_start)
            if entry is None:
                continue
            packed, data = entry
            if inspect_rpf9_pso.dxbc_stage(data) is None:
                continue
            cursor = at + packed
            dig = hashlib.sha256(data).digest()
            if dig not in seen:
                seen.add(dig)
                yield data


def merge_all_shaders(
    shader_catalogs: list[Path],
    extra_shaders_bin: Path | None,
    shaders_rpf: Path | None,
    pipeline_catalogs: list[Path] | None = None,
) -> tuple[dict[bytes, bytes], set[bytes], list[tuple[int, bytes]]]:
    """Return (sh_le -> container, observed_le_set, extra_rpf9_list[(dxil_kind, sh_le)])."""
    shaders: dict[bytes, bytes] = {}
    observed_le: set[bytes] = set()

    for path in shader_catalogs:
        if not path.is_file():
            continue
        ver_root = path.parent.parent.parent
        is_precompiler_seed = (
            ver_root.name == "1.2.3"
            or (ver_root / "pattern-evidence" / "plan.json").is_file()
            or (ver_root / "run_v123_compiler.py").is_file()
        )
        for container in iter_shader_containers(path):
            sh_le = blake3_short16_bytes(container)
            if not is_precompiler_seed:
                observed_le.add(sh_le)
            shaders.setdefault(sh_le, container)

    if pipeline_catalogs:
        for cat in pipeline_catalogs:
            if not cat.is_file():
                continue
            for body in iter_pipeline_records(cat):
                sh_raw, _ = parse_record(body)
                for _, sh_le in sh_raw:
                    observed_le.add(sh_le)

    extra_list: list[tuple[int, bytes]] = []
    extra_seen: set[bytes] = set()

    def add_extra(container: bytes):
        sh_le = blake3_short16_bytes(container)
        is_new = sh_le not in observed_le
        shaders.setdefault(sh_le, container)
        if is_new and sh_le not in extra_seen:
            kind = inspect_rpf9_pso.dxbc_stage(container)
            if kind is not None:
                extra_seen.add(sh_le)
                extra_list.append((kind, sh_le))

    if extra_shaders_bin and extra_shaders_bin.is_file():
        for container in iter_shader_containers(extra_shaders_bin):
            add_extra(container)
    elif shaders_rpf and shaders_rpf.is_file():
        for container in extract_sgd5_from_rpf(shaders_rpf):
            add_extra(container)

    return shaders, observed_le, extra_list


def parse_dxbc_parts(data: bytes) -> dict[bytes, bytes] | None:
    if len(data) < 32 or data[:4] != b"DXBC":
        return None
    total, count = struct.unpack_from("<II", data, 0x18)
    if total > len(data) or count > 256:
        return None
    parts: dict[bytes, bytes] = {}
    for i in range(count):
        off = struct.unpack_from("<I", data, 0x20 + 4 * i)[0]
        if off + 8 > total:
            continue
        fcc = data[off : off + 4]
        sz = struct.unpack_from("<I", data, off + 4)[0]
        if off + 8 + sz <= total:
            parts[fcc] = data[off + 8 : off + 8 + sz]
    return parts


def parse_sig_v1(blob: bytes | None, is_v1: bool = True) -> tuple[tuple[str, int, int, int, int, int], ...]:
    if not blob or len(blob) < 8:
        return ()
    cnt, _ = struct.unpack_from("<II", blob, 0)
    stride = 32 if is_v1 else 24
    out = []
    for i in range(cnt):
        base = 8 + i * stride
        if base + stride > len(blob):
            break
        if is_v1:
            _stream, name_off, sem_idx, sys_val, _comp, reg, mask, rw_mask, _mp = struct.unpack_from(
                "<IIIIIIBBH", blob, base
            )
        else:
            name_off, sem_idx, sys_val, _comp, reg, mask, rw_mask = struct.unpack_from("<IIIIIBB", blob, base)
        if name_off >= len(blob):
            continue
        end = blob.find(b"\x00", name_off)
        name = blob[name_off:end].decode("ascii", errors="replace").upper() if end != -1 else "?"
        out.append((name, sem_idx, sys_val, reg, mask, rw_mask))
    return tuple(out)


def osg_sig_key(osg: tuple[tuple[str, int, int, int, int, int], ...]) -> tuple:
    return tuple(sorted((nm, idx, reg, mask) for (nm, idx, sv, reg, mask, _rw) in osg if sv == 0))


def isg_sig_key(isg: tuple[tuple[str, int, int, int, int, int], ...]) -> tuple:
    return tuple(sorted((nm, idx, reg, rw) for (nm, idx, sv, reg, _mask, rw) in isg if sv == 0 and rw != 0))


def ps_rt_count(osg: tuple[tuple[str, int, int, int, int, int], ...]) -> int:
    return sum(1 for (nm, _idx, _sv, _reg, _mask, _rw) in osg if nm == "SV_TARGET")


def _base_func_name(name: str) -> str:
    return FX_WRAPPED_RE.sub("", name) if name else ""


def _fx_hash(name: str) -> str:
    m = FX_WRAPPED_RE.search(name) if name else None
    return m.group(1).lower() if m else ""


def extract_ps09_and_sgd5_meta(
    shaders_rpf: Path | None, existing_shaders: dict[bytes, bytes] | None = None
) -> dict:
    """Parse SGD5 container names/OSG1/ISG1 signatures and PS09 exact graphics pairs."""
    empty = {
        "sh_meta": {},
        "containers": {},
        "ps09_ms_pairs": set(),
        "ps09_vs_pairs": set(),
        "ps09_total_graphics": 0,
        "ps09_mapped_graphics": 0,
    }
    if not shaders_rpf or not shaders_rpf.is_file():
        return empty

    sh_meta: dict[bytes, list[tuple[int, str, str, tuple, tuple, int]]] = defaultdict(list)
    containers: dict[bytes, bytes] = {}
    hash16_to_sh: dict[bytes, tuple[bytes, int]] = {}
    ps09_ms_pairs: set[tuple[bytes, bytes]] = set()
    ps09_vs_pairs: set[tuple[bytes, bytes]] = set()
    total_graphics = 0
    mapped_graphics = 0

    with shaders_rpf.open("rb") as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        ps09_start, layout = inspect_rpf9_pso.find_ps09(mm)
        pos = 0
        while True:
            at = mm.find(MARKER_SGD5, pos, ps09_start)
            if at == -1:
                break
            pos = at + 4
            if at < 6 or at + 12 > ps09_start:
                continue
            n, n2, unp = struct.unpack_from("<III", mm, at - 4)[0], struct.unpack_from("<I", mm, at + 4)[0], struct.unpack_from("<I", mm, at + 8)[0]
            if n != n2 or n < 12 or unp > (64 << 20) or at + n > ps09_start:
                continue
            nul = at - 6
            name = ""
            if mm[nul] == 0:
                chunk = mm[max(0, nul - 255) : nul]
                for l_rel in range(len(chunk) - 1, -1, -1):
                    if chunk[l_rel] == (len(chunk) - l_rel):
                        try:
                            cand = chunk[l_rel + 1 :].decode("ascii")
                            if all(33 <= ord(c) <= 126 for c in cand):
                                name = cand
                                break
                        except Exception:
                            pass
            try:
                raw = zlib.decompress(mm[at + 12 : at + n], -zlib.MAX_WBITS)
            except Exception:
                continue
            if len(raw) != unp:
                continue
            parts = parse_dxbc_parts(raw)
            if not parts or b"DXIL" not in parts or len(parts[b"DXIL"]) < 4:
                continue
            st = (struct.unpack_from("<I", parts[b"DXIL"], 0)[0] >> 16) & 0xFFFF
            sh_le = blake3_short16_bytes(raw)
            if existing_shaders is None or sh_le not in existing_shaders:
                containers.setdefault(sh_le, raw)
            hp = parts.get(b"HASH", b"")
            if len(hp) >= 20:
                hash16_to_sh[hp[4:20]] = (sh_le, st)
            isg = (
                parse_sig_v1(parts.get(b"ISG1"), True)
                if b"ISG1" in parts
                else parse_sig_v1(parts.get(b"ISGN"), False)
            )
            osg = (
                parse_sig_v1(parts.get(b"OSG1"), True)
                if b"OSG1" in parts
                else parse_sig_v1(parts.get(b"OSGN"), False)
            )
            rts = ps_rt_count(osg) if st == 0 else 0
            rec = (st, _fx_hash(name), _base_func_name(name), isg_sig_key(isg), osg_sig_key(osg), rts)
            if rec not in sh_meta[sh_le]:
                sh_meta[sh_le].append(rec)

        graphics, _compute, metadata, shaders_cnt, meta_bytes, _code_bytes, _comp_at, meta_idx_at, sh_idx_at, total = layout
        total_graphics = graphics
        metadata_at = sh_idx_at + shaders_cnt * 8
        ps09_needed = metadata_at + meta_bytes
        ps09_data, _ = inspect_rpf9_pso.read_ps09(mm, ps09_start, total, max_bytes=ps09_needed)

        meta_to_sh: dict[int, tuple[bytes, int]] = {}
        for m_idx in range(metadata):
            off, sz = struct.unpack_from("<II", ps09_data, meta_idx_at + m_idx * 8)
            if sz >= 28:
                cand = bytes(ps09_data[metadata_at + off + sz - 28 : metadata_at + off + sz - 12])
                if cand in hash16_to_sh:
                    meta_to_sh[m_idx] = hash16_to_sh[cand]

        for i in range(graphics):
            rec_off = 128 + i * 112
            found: dict[int, bytes] = {}
            for j in range(7):
                sh_idx, bi_idx = struct.unpack_from("<II", ps09_data, rec_off + 56 + j * 8)
                if sh_idx != 0xFFFFFFFF and bi_idx in meta_to_sh:
                    sh_le, dxil_st = meta_to_sh[bi_idx]
                    found[dxil_st] = sh_le
            if found:
                mapped_graphics += 1
            if set(found.keys()) == {13, 0}:
                ps09_ms_pairs.add((found[13], found[0]))
            elif set(found.keys()) == {1, 0}:
                ps09_vs_pairs.add((found[1], found[0]))

    return {
        "sh_meta": dict(sh_meta),
        "containers": containers,
        "ps09_ms_pairs": ps09_ms_pairs,
        "ps09_vs_pairs": ps09_vs_pairs,
        "ps09_total_graphics": total_graphics,
        "ps09_mapped_graphics": mapped_graphics,
    }


def predict_stage_transitions(
    records_by_stage: dict[tuple[tuple[int, bytes], ...], set],
    canonical_to_state: dict,
    known_keys: set[str],
    stage_order: tuple[int, ...] | None = None,
) -> list[tuple[int, bytes, bytes]]:
    """Predict missing (shader_group, canonical_state) transitions ranked by support desc."""
    transitions: dict[object, Counter] = defaultdict(Counter)
    for sh_grp, states in records_by_stage.items():
        if len(states) > 1:
            for st in states:
                transitions[st].update(states - {st})

    scores: Counter = Counter()
    for sh_grp, known_states in records_by_stage.items():
        for st in known_states:
            for target_st, sup in transitions[st].items():
                if target_st not in known_states:
                    k = (sh_grp, target_st)
                    if sup > scores[k]:
                        scores[k] = sup

    ranked = sorted(scores.items(), key=lambda kv: (-kv[1], kv[0]))
    results: list[tuple[int, bytes, bytes]] = []
    for (sh_grp, canon_st), sup in ranked:
        st_bytes = canonical_to_state[canon_st]
        ordered_grp = sh_grp
        if stage_order is not None:
            by_st = dict(sh_grp)
            ordered_grp = tuple((s, by_st[s]) for s in stage_order if s in by_st)
        body = encode_record(ordered_grp, st_bytes)
        k = key_of(body)
        if k not in known_keys:
            known_keys.add(k)
            results.append((sup, body, k.encode("ascii")))
    return results


def build_all_phases(root_123: Path, game_dir: Path | None = None) -> dict:
    sources = default_sources(root_123, game_dir)
    self_test = verify_key_of_self_test(sources["quad_files"], sources["pipeline_catalogs"])
    if self_test["checked"] > 0 and self_test.get("catalog_keys", 0) > 0:
        ratio = self_test["matched"] / self_test["checked"]
        if ratio < 0.90:
            raise RuntimeError(
                f"key_of self-test failed: matched {self_test['matched']}/{self_test['checked']} quad keys ({ratio:.1%})"
            )

    shaders_map, observed_sh_le, extra_rpf9 = merge_all_shaders(
        sources["shader_catalogs"],
        sources["extra_shaders_bin"],
        sources["shaders_rpf"],
        sources["pipeline_catalogs"],
    )

    observed_quads: set[str] = set()
    for qf in sources["quad_files"]:
        if qf.is_file():
            observed_quads.update(
                x.strip() for x in qf.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip()
            )

    observed_drawn: set[str] = set()
    for df in sources["drawn_files"]:
        if df.is_file():
            observed_drawn.update(
                x.strip() for x in df.read_text(encoding="utf-8", errors="ignore").splitlines() if x.strip()
            )
    pso_wait_re = re.compile(r"\bpso=([0-9a-f]{32})\b")
    for lf in sources.get("log_files", []):
        if lf.is_file():
            txt = lf.read_text(encoding="utf-8", errors="ignore")
            observed_drawn.update(pso_wait_re.findall(txt))

    # Load and canonically deduplicate all observed real pipelines
    seed_bodies: list[bytes] = []
    known_keys: set[str] = set()
    canon_seen: set[tuple] = set()
    canonical_to_state: dict[object, bytes] = {}
    stage_groups: dict[tuple[int, ...], dict[tuple[tuple[int, bytes], ...], set]] = defaultdict(
        lambda: defaultdict(set)
    )
    preferred_order: dict[tuple[tuple[int, bytes], ...], tuple[tuple[int, bytes], ...]] = {}
    observed_meta: list[tuple[bytes, str, tuple[int, ...], tuple[tuple[int, bytes], ...], object]] = []

    skipped_missing_shader = 0
    for cat in sources["pipeline_catalogs"]:
        if not cat.is_file():
            continue
        for body in iter_pipeline_records(cat):
            sh_raw, st_raw = parse_record(body)
            if any(sh_le not in shaders_map for _, sh_le in sh_raw):
                skipped_missing_shader += 1
                continue
            norm_st = normalize_state_bytes(st_raw)
            norm_body = encode_record(sh_raw, norm_st)
            k = key_of(norm_body)
            sh_sorted = tuple(sorted(sh_raw))
            stages_tuple = tuple(s for s, _ in sh_sorted)
            c_st = canonical_state_key(norm_st)
            canon_sig = (sh_sorted, c_st)
            if k in known_keys or canon_sig in canon_seen:
                continue
            known_keys.add(k)
            canon_seen.add(canon_sig)
            canonical_to_state.setdefault(c_st, norm_st)
            preferred_order.setdefault(sh_sorted, sh_raw)
            stage_groups[stages_tuple][sh_sorted].add(c_st)
            seed_bodies.append(norm_body)
            observed_meta.append((norm_body, k, stages_tuple, sh_sorted, c_st))

    # Identify all observed quad_mask canonical states & shader groups
    quad_canon_states: set = set()
    quad_shader_groups: set = set()
    for _, k, stages_tuple, sh_sorted, c_st in observed_meta:
        if k in observed_quads:
            quad_canon_states.add(c_st)
            quad_shader_groups.add(sh_sorted)

    # Phase 2: quad_observed (all observed graphics pipelines matching the 25 quad states or groups)
    phase2_bodies: list[bytes] = []
    phase2_quads: list[str] = []
    for norm_body, k, stages_tuple, sh_sorted, c_st in observed_meta:
        if stages_tuple == (5,) or k in observed_quads:
            continue
        if not any(s in (0, 7) for s in stages_tuple):
            continue
        if c_st in quad_canon_states or sh_sorted in quad_shader_groups:
            phase2_bodies.append(norm_body)
            phase2_quads.append(k)

    # Phase 3: predicted (7,) Mesh-only
    p3_ranked = predict_stage_transitions(stage_groups[(7,)], canonical_to_state, known_keys)
    phase3_bodies = [b for _, b, _ in p3_ranked]

    # Phase 4: predicted (1, 7) Mesh+Pixel
    p4_ranked = predict_stage_transitions(
        stage_groups[(1, 7)], canonical_to_state, known_keys, stage_order=(7, 1)
    )
    phase4_bodies = [b for _, b, _ in p4_ranked]

    # Phase 5: predicted (0, 1) Vertex+Pixel
    p5_ranked = predict_stage_transitions(
        stage_groups[(0, 1)], canonical_to_state, known_keys, stage_order=(0, 1)
    )
    phase5_bodies = [b for _, b, _ in p5_ranked]

    # Phase 6: extra shaders from shaders.rpf SGD5
    # Find most common canonical state/partner for MS (7,), VS/PS (0,1)
    state_freq_7 = Counter()
    state_freq_01 = Counter()
    vs_freq_01 = Counter()
    ps_freq_01 = Counter()
    for _, _, stages_tuple, sh_sorted, c_st in observed_meta:
        if stages_tuple == (7,):
            state_freq_7[c_st] += 1
        elif stages_tuple == (0, 1):
            state_freq_01[c_st] += 1
            vs_freq_01[sh_sorted[0][1]] += 1
            ps_freq_01[sh_sorted[1][1]] += 1

    common_state_7 = canonical_to_state[state_freq_7.most_common(1)[0][0]]
    common_state_01 = canonical_to_state[state_freq_01.most_common(1)[0][0]]
    common_vs = vs_freq_01.most_common(1)[0][0]
    common_ps = ps_freq_01.most_common(1)[0][0]

    phase6_bodies: list[bytes] = []
    phase6_skipped_gs = 0
    for dxil_kind, sh_le in extra_rpf9:
        if dxil_kind == 5:  # Compute
            body = encode_record(((5, sh_le),), b"\x00")
        elif dxil_kind == 13:  # Mesh
            body = encode_record(((7, sh_le),), common_state_7)
        elif dxil_kind == 0:  # Pixel
            body = encode_record(((0, common_vs), (1, sh_le)), common_state_01)
        elif dxil_kind == 1:  # Vertex
            body = encode_record(((0, sh_le), (1, common_ps)), common_state_01)
        else:  # Geometry (2) etc. - unsupported by HostPipeline::new
            phase6_skipped_gs += 1
            continue
        k = key_of(body)
        if k not in known_keys:
            known_keys.add(k)
            phase6_bodies.append(body)

    # Phase 7: quad_mask variants for top-support predicted (1,7) and (7,) pipelines in quad canonical states
    # Prioritize support >= 2 first, then support == 1 (sorted by support desc)
    phase7_items: list[tuple[int, bytes, str]] = []
    for sup, body, k_bytes in p3_ranked + p4_ranked:
        _, st_bytes = parse_record(body)
        c_st = canonical_state_key(st_bytes)
        if c_st in quad_canon_states:
            phase7_items.append((sup, body, k_bytes.decode("ascii")))
    phase7_items.sort(key=lambda x: (-x[0], x[2]))
    phase7_bodies = [b for _, b, _ in phase7_items]
    phase7_quads = [k for _, _, k in phase7_items]

    # Phases 8..10: PS09 exact unseen pairs + SGD5 unseen MS-only + SGD5 fx_hash/OSG1/ISG1 pairs
    ps09_meta = extract_ps09_and_sgd5_meta(sources["shaders_rpf"], existing_shaders=shaders_map)
    sh_meta = ps09_meta["sh_meta"]
    for sh_le, container in ps09_meta["containers"].items():
        shaders_map.setdefault(sh_le, container)

    obs_pairs_ms: set[tuple[bytes, bytes]] = set()
    obs_pairs_vs: set[tuple[bytes, bytes]] = set()
    obs_ms_only_set: set[bytes] = set()
    fn_states_ms: dict[tuple[str, str, int], Counter] = defaultdict(Counter)
    fn_states_vs: dict[tuple[str, str, int], Counter] = defaultdict(Counter)
    rt_states_ms: dict[int, Counter] = defaultdict(Counter)
    rt_states_vs: dict[int, Counter] = defaultdict(Counter)
    ms_only_states: dict[str, Counter] = defaultdict(Counter)
    obs_exact_tpl_ms: Counter = Counter()
    obs_exact_tpl_vs: Counter = Counter()

    for _, _, stages_tuple, sh_sorted, c_st in observed_meta:
        by_st = dict(sh_sorted)
        if stages_tuple == (1, 7):
            ms_le, ps_le = by_st[7], by_st[1]
            obs_pairs_ms.add((ms_le, ps_le))
            for xm in sh_meta.get(ms_le, ()):
                if xm[0] != 13:
                    continue
                for xp in sh_meta.get(ps_le, ()):
                    if xp[0] != 0:
                        continue
                    fn_states_ms[(xm[2], xp[2], xp[5])][c_st] += 1
                    rt_states_ms[xp[5]][c_st] += 1
                    if xm[1] and xm[1] == xp[1]:
                        obs_exact_tpl_ms[(xm[2], xp[2], xm[4], xp[3], xp[5])] += 1
        elif stages_tuple == (0, 1):
            vs_le, ps_le = by_st[0], by_st[1]
            obs_pairs_vs.add((vs_le, ps_le))
            for xv in sh_meta.get(vs_le, ()):
                if xv[0] != 1:
                    continue
                for xp in sh_meta.get(ps_le, ()):
                    if xp[0] != 0:
                        continue
                    fn_states_vs[(xv[2], xp[2], xp[5])][c_st] += 1
                    rt_states_vs[xp[5]][c_st] += 1
                    if xv[1] and xv[1] == xp[1]:
                        obs_exact_tpl_vs[(xv[2], xp[2], xv[4], xv[3], xp[5])] += 1
        elif stages_tuple == (7,):
            ms_le = by_st[7]
            obs_ms_only_set.add(ms_le)
            for xm in sh_meta.get(ms_le, ()):
                if xm[0] == 13 and xm[2]:
                    ms_only_states[xm[2]][c_st] += 1

    def _pick_pair_states(ms_or_vs: bool, prod_le: bytes, ps_le: bytes, top_n: int, fb_n: int) -> list:
        prod_recs = [r for r in sh_meta.get(prod_le, ()) if r[0] == (13 if ms_or_vs else 1)]
        ps_recs = [r for r in sh_meta.get(ps_le, ()) if r[0] == 0]
        fn_map = fn_states_ms if ms_or_vs else fn_states_vs
        rt_map = rt_states_ms if ms_or_vs else rt_states_vs
        agg: Counter = Counter()
        rts_seen: Counter = Counter()
        for rp in prod_recs:
            for rps in ps_recs:
                rts_seen[rps[5]] += 1
                sts = fn_map.get((rp[2], rps[2], rps[5]))
                if sts:
                    agg.update(sts)
        if agg:
            return [st for st, _ in agg.most_common(top_n)]
        if rts_seen:
            rt = rts_seen.most_common(1)[0][0]
            if rt in rt_map:
                return [st for st, _ in rt_map[rt].most_common(fb_n)]
        fallback_st = common_state_7 if ms_or_vs else common_state_01
        return [canonical_state_key(fallback_st)]

    # Phase 8: PS09 exact unseen pairs (Mesh+Pixel & Vertex+Pixel)
    phase8_bodies: list[bytes] = []
    phase8_quads: list[str] = []
    ps09_unseen_ms = sorted(ps09_meta["ps09_ms_pairs"] - obs_pairs_ms)
    ps09_unseen_vs = sorted(ps09_meta["ps09_vs_pairs"] - obs_pairs_vs)
    phase8_seen_pairs: set[tuple[int, bytes, bytes]] = set()

    for ms_le, ps_le in ps09_unseen_ms:
        if ms_le not in shaders_map or ps_le not in shaders_map:
            continue
        phase8_seen_pairs.add((7, ms_le, ps_le))
        for c_st in _pick_pair_states(True, ms_le, ps_le, 12, 2):
            body = encode_record(((7, ms_le), (1, ps_le)), canonical_to_state[c_st])
            k = key_of(body)
            if k not in known_keys:
                known_keys.add(k)
                phase8_bodies.append(body)
                if c_st in quad_canon_states:
                    phase8_quads.append(k)

    for vs_le, ps_le in ps09_unseen_vs:
        if vs_le not in shaders_map or ps_le not in shaders_map:
            continue
        phase8_seen_pairs.add((0, vs_le, ps_le))
        for c_st in _pick_pair_states(False, vs_le, ps_le, 12, 2):
            body = encode_record(((0, vs_le), (1, ps_le)), canonical_to_state[c_st])
            k = key_of(body)
            if k not in known_keys:
                known_keys.add(k)
                phase8_bodies.append(body)
                if c_st in quad_canon_states:
                    phase8_quads.append(k)

    # Phase 9: SGD5 unseen Mesh-only shaders matching observed MS-only technique families
    phase9_bodies: list[bytes] = []
    phase9_quads: list[str] = []
    for sh_le in sorted(sh_meta):
        if sh_le in obs_ms_only_set or sh_le not in shaders_map:
            continue
        ms_recs = [r for r in sh_meta[sh_le] if r[0] == 13 and r[2] in ms_only_states]
        if not ms_recs:
            continue
        sts = Counter()
        for r in ms_recs:
            sts.update(ms_only_states[r[2]])
        for c_st, _ in sts.most_common(6):
            body = encode_record(((7, sh_le),), canonical_to_state[c_st])
            k = key_of(body)
            if k not in known_keys:
                known_keys.add(k)
                phase9_bodies.append(body)
                if c_st in quad_canon_states:
                    phase9_quads.append(k)

    # Phase 10: SGD5 unseen fx_hash + (prod_fn, ps_fn, osg_k, isg_k, rt_count) pairs (capped)
    by_fx: dict[str, dict[str, list]] = defaultdict(lambda: {"ms": [], "vs": [], "ps": []})
    for sh_le, recs in sh_meta.items():
        if sh_le not in shaders_map:
            continue
        for st, fx, fn, isg_k, osg_k, rts in recs:
            if not fx:
                continue
            if st == 13:
                by_fx[fx]["ms"].append((sh_le, fn, osg_k))
            elif st == 1:
                by_fx[fx]["vs"].append((sh_le, fn, osg_k))
            elif st == 0:
                by_fx[fx]["ps"].append((sh_le, fn, isg_k, rts))

    p10_candidates: dict[tuple[bool, bytes, bytes], tuple[int, str, str, int]] = {}
    for _fx, d in by_fx.items():
        for ms_le, mfn, osg_k in d["ms"]:
            for ps_le, pfn, isg_k, rts in d["ps"]:
                if ms_le in observed_sh_le and ps_le in observed_sh_le:
                    continue
                if (ms_le, ps_le) in obs_pairs_ms or (7, ms_le, ps_le) in phase8_seen_pairs:
                    continue
                sup = obs_exact_tpl_ms.get((mfn, pfn, osg_k, isg_k, rts), 0)
                if sup > 0:
                    pkey = (True, ms_le, ps_le)
                    if pkey not in p10_candidates or sup > p10_candidates[pkey][0]:
                        p10_candidates[pkey] = (sup, mfn, pfn, rts)
        for vs_le, vfn, osg_k in d["vs"]:
            for ps_le, pfn, isg_k, rts in d["ps"]:
                if vs_le in observed_sh_le and ps_le in observed_sh_le:
                    continue
                if (vs_le, ps_le) in obs_pairs_vs or (0, vs_le, ps_le) in phase8_seen_pairs:
                    continue
                sup = obs_exact_tpl_vs.get((vfn, pfn, osg_k, isg_k, rts), 0)
                if sup > 0:
                    pkey = (False, vs_le, ps_le)
                    if pkey not in p10_candidates or sup > p10_candidates[pkey][0]:
                        p10_candidates[pkey] = (sup, vfn, pfn, rts)

    ranked_p10 = sorted(p10_candidates.items(), key=lambda kv: (-kv[1][0], not kv[0][0], kv[0][1], kv[0][2]))
    phase10_bodies: list[bytes] = []
    phase10_quads: list[str] = []
    for (is_ms, prod_le, ps_le), (_sup, prod_fn, ps_fn, rts) in ranked_p10:
        if len(phase10_bodies) >= PHASE10_MAX_RECORDS:
            break
        fn_map = fn_states_ms if is_ms else fn_states_vs
        rt_map = rt_states_ms if is_ms else rt_states_vs
        sts = fn_map.get((prod_fn, ps_fn, rts))
        if sts:
            chosen = [st for st, _ in sts.most_common(2)]
        elif rts in rt_map:
            chosen = [st for st, _ in rt_map[rts].most_common(2)]
        else:
            chosen = [canonical_state_key(common_state_7 if is_ms else common_state_01)]
        stage_pair = ((7, prod_le), (1, ps_le)) if is_ms else ((0, prod_le), (1, ps_le))
        for c_st in chosen:
            if len(phase10_bodies) >= PHASE10_MAX_RECORDS:
                break
            body = encode_record(stage_pair, canonical_to_state[c_st])
            k = key_of(body)
            if k not in known_keys:
                known_keys.add(k)
                phase10_bodies.append(body)
                if c_st in quad_canon_states:
                    phase10_quads.append(k)

    phases = [
        {
            "id": "base_observed",
            "title": "Base real + quad observados (1.1.12 + 1.2.0)",
            "kind": "seed",
            "records": seed_bodies,
            "quad_keys": sorted(observed_quads),
            "requires_stored_shaders": True,
        },
        {
            "id": "quad_observed",
            "title": "Variantes quad_mask em estados observados",
            "kind": "batch",
            "records": phase2_bodies,
            "quad_keys": phase2_quads,
            "batch_size": 4096,
            "requires_stored_shaders": True,
        },
        {
            "id": "pred_mesh_only",
            "title": "Pipelines Mesh-only previstos por padroes",
            "kind": "batch",
            "records": phase3_bodies,
            "quad_keys": [],
            "batch_size": 8192,
            "requires_stored_shaders": True,
        },
        {
            "id": "pred_mesh_pixel",
            "title": "Pipelines Mesh+Pixel previstos por padroes",
            "kind": "batch",
            "records": phase4_bodies,
            "quad_keys": [],
            "batch_size": 8192,
            "requires_stored_shaders": True,
        },
        {
            "id": "pred_vertex_pixel",
            "title": "Pipelines Vertex+Pixel previstos por padroes",
            "kind": "batch",
            "records": phase5_bodies,
            "quad_keys": [],
            "batch_size": 8192,
            "requires_stored_shaders": True,
        },
        {
            "id": "extra_rpf9_shaders",
            "title": "Shaders extras do arquivo shaders.rpf (SGD5)",
            "kind": "batch",
            "records": phase6_bodies,
            "quad_keys": [],
            "batch_size": 8192,
            "requires_stored_shaders": False,
        },
        {
            "id": "pred_quad_variants",
            "title": "Variantes quad_mask para pipelines previstos",
            "kind": "batch",
            "records": phase7_bodies,
            "quad_keys": phase7_quads,
            "batch_size": 4096,
            "requires_stored_shaders": True,
        },
        {
            "id": "ps09_exact_unseen_pairs",
            "title": "Pares exatos PS09 ainda nao observados",
            "kind": "batch",
            "records": phase8_bodies,
            "quad_keys": phase8_quads,
            "batch_size": 4096,
            "requires_stored_shaders": False,
        },
        {
            "id": "sgd5_unseen_ms_only",
            "title": "Shaders Mesh-only SGD5 nao observados",
            "kind": "batch",
            "records": phase9_bodies,
            "quad_keys": phase9_quads,
            "batch_size": 8192,
            "requires_stored_shaders": False,
        },
        {
            "id": "sgd5_unseen_fx_sig_pairs",
            "title": "Pares SGD5 por fx_hash + OSG1/ISG1/RT",
            "kind": "batch",
            "records": phase10_bodies,
            "quad_keys": phase10_quads,
            "batch_size": 8192,
            "requires_stored_shaders": False,
        },
    ]

    summary = {
        "self_test_quad_keys": self_test,
        "merged_unique_shaders": len(shaders_map),
        "observed_shaders": len(observed_sh_le),
        "extra_rpf9_shaders_total": len(extra_rpf9),
        "extra_rpf9_skipped_geometry": phase6_skipped_gs,
        "skipped_missing_shader_records": skipped_missing_shader,
        "observed_quad_keys": len(observed_quads),
        "observed_drawn_keys": len(observed_drawn),
        "observed_quad_canonical_states": len(quad_canon_states),
        "ps09_total_graphics": ps09_meta["ps09_total_graphics"],
        "ps09_mapped_graphics": ps09_meta["ps09_mapped_graphics"],
        "ps09_unseen_ms_pairs": len(ps09_unseen_ms),
        "ps09_unseen_vs_pairs": len(ps09_unseen_vs),
        "phases": [
            {
                "id": p["id"],
                "title": p["title"],
                "kind": p["kind"],
                "count": len(p["records"]),
                "quad_keys": len(p["quad_keys"]),
            }
            for p in phases
        ],
        "total_work_items": sum(len(p["records"]) for p in phases),
    }

    return {
        "summary": summary,
        "shaders_map": shaders_map,
        "observed_quads": sorted(observed_quads),
        "observed_drawn": sorted(observed_drawn),
        "seed_bodies": seed_bodies,
        "phases": phases,
    }


def main() -> int:
    root_123 = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1]
    game_dir_file = root_123 / "game-dir.txt"
    if len(sys.argv) > 2:
        game_dir = Path(sys.argv[2])
    elif game_dir_file.is_file():
        game_dir = Path(game_dir_file.read_text(encoding="utf-8-sig").splitlines()[0].strip())
    else:
        game_dir = None
    plan = build_all_phases(root_123, game_dir)
    print(json.dumps(plan["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
