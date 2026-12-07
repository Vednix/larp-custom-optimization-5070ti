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
import struct
import sys
from collections import Counter, defaultdict
from pathlib import Path

TOOLS_DIR = Path(__file__).resolve().parent
DEPS_DIR = TOOLS_DIR / "blake3_deps"
if str(DEPS_DIR) not in sys.path:
    sys.path.insert(0, str(DEPS_DIR))
if str(TOOLS_DIR) not in sys.path:
    sys.path.insert(0, str(TOOLS_DIR))

from blake3 import blake3  # noqa: E402
import inspect_rpf9_pso  # noqa: E402

TAG_PSOS = b"VICPSOS1"
TAG_SHADERS = b"VICPSHD1"

STAGES = ("vertex", "pixel", "domain", "hull", "geometry", "compute", "amplification", "mesh")
PC_FMT = {118: 45, 119: 46, 120: 47}
STAND_INS = {86: 28, 115: 28, 67: 10}


def default_sources(root_123: Path, game_dir: Path | None = None) -> dict[str, list[Path] | Path | None]:
    larp_enhanced = root_123.parent
    local_app = Path(os.environ.get("LOCALAPPDATA", ""))
    active_1112 = local_app / "LarpOptimization" / "active-v1.1.12" / "cache" / "pipelines"
    v1112 = larp_enhanced / "1.1.12" / "cache" / "pipelines"
    v120 = larp_enhanced / "1.2.0" / "cache" / "pipelines"
    v123 = root_123 / "cache" / "pipelines"
    extra_bin = (
        Path.home()
        / "Documents"
        / "ChatGPT"
        / "Coisas do dia a dia"
        / "larp-optimization"
        / "target"
        / "rpf9-evidence"
        / "archive-extra-shaders.bin"
    )
    shaders_rpf = (game_dir / "shaders.rpf") if game_dir else None
    return {
        "pipeline_catalogs": [
            v123 / "created-pipelines.bin",
            active_1112 / "created-pipelines.bin",
            v1112 / "created-pipelines.bin",
            v120 / "created-pipelines.bin",
        ],
        "shader_catalogs": [
            v123 / "created-shaders.bin",
            active_1112 / "created-shaders.bin",
            v1112 / "created-shaders.bin",
            v120 / "created-shaders.bin",
        ],
        "quad_files": [
            v123 / "quad-pipelines.txt",
            active_1112 / "quad-pipelines.txt",
            v1112 / "quad-pipelines.txt",
            v120 / "quad-pipelines.txt",
        ],
        "drawn_files": [
            v123 / "drawn-pipelines.txt",
            active_1112 / "drawn-pipelines.txt",
            v1112 / "drawn-pipelines.txt",
            v120 / "drawn-pipelines.txt",
        ],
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
        return {"checked": 0, "matched": 0}

    catalog_keys: set[str] = set()
    for cat in pipeline_catalogs:
        if cat.is_file():
            for body in iter_pipeline_records(cat):
                catalog_keys.add(key_of(body))
    matched = len(ref_quads & catalog_keys)
    return {"checked": len(ref_quads), "matched": matched}


def extract_sgd5_from_rpf(shaders_rpf: Path) -> list[bytes]:
    if not shaders_rpf or not shaders_rpf.is_file():
        return []
    out: list[bytes] = []
    seen: set[bytes] = set()
    with shaders_rpf.open("rb") as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        ps09_start, _ = inspect_rpf9_pso.find_ps09(mm)
        groups = [
            m.start()
            for m in __import__("re").compile(b"SGD5").finditer(mm, 16, ps09_start)
            if m.start() % 4096 == 0
        ]
        if not groups:
            return []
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
                out.append(data)
    return out


def merge_all_shaders(
    shader_catalogs: list[Path],
    extra_shaders_bin: Path | None,
    shaders_rpf: Path | None,
) -> tuple[dict[bytes, bytes], set[bytes], list[tuple[int, bytes]]]:
    """Return (sh_le -> container, observed_le_set, extra_rpf9_list[(dxil_kind, sh_le)])."""
    shaders: dict[bytes, bytes] = {}
    observed_le: set[bytes] = set()

    for path in shader_catalogs:
        if not path.is_file():
            continue
        is_seed_v123 = path.parent.parent.parent.name == "1.2.3"
        for container in iter_shader_containers(path):
            sh_le = blake3_short16_bytes(container)
            if not is_seed_v123:
                observed_le.add(sh_le)
            shaders.setdefault(sh_le, container)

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
    if self_test["checked"] > 0 and self_test["matched"] != self_test["checked"]:
        raise RuntimeError(
            f"key_of self-test failed: matched {self_test['matched']}/{self_test['checked']} quad keys"
        )

    shaders_map, observed_sh_le, extra_rpf9 = merge_all_shaders(
        sources["shader_catalogs"],
        sources["extra_shaders_bin"],
        sources["shaders_rpf"],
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
    root_123 = Path(__file__).resolve().parents[1]
    game_dir_file = root_123 / "game-dir.txt"
    game_dir = (
        Path(game_dir_file.read_text(encoding="utf-8-sig").splitlines()[0].strip())
        if game_dir_file.is_file()
        else None
    )
    plan = build_all_phases(root_123, game_dir)
    print(json.dumps(plan["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
