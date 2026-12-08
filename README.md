# LARP — Personal Optimized Edition (`v1.2.4.2`) + 10-Phase Offline Precompiler + Launcher & Save Manager

**English** · **[Português (BR)](README.pt-BR.md)** · **[Original LARP v1.2.4 README (Unmodified)](readme.larp.md)**

> [!IMPORTANT]
> **Modified Personal Build — No External Support Guarantee**
> This branch is a **personal modified and precompiled edition** tailored to my own Windows NVIDIA desktop setup (with a unified GUI launcher, 10-phase offline shader/PSO precompiler, cherry-picked stability/CPU PRs, NVIDIA 4 GB cache fix, and Save/Config Manager).
> - **Target hardware:** AMD Ryzen 7 5700X (8C/16T), NVIDIA GeForce RTX 5070 Ti 16 GB (Blackwell), 64 GB RAM, Windows 11.
> - **No support guarantee** is provided for other GPUs (AMD/Intel) or third-party setups.
> - **Original unmodified upstream `v1.2.4` README:** see **[readme.larp.md](readme.larp.md)**.

---

## Table of Contents

1. [Installation Guide & Quickstart (`Larp-Launcher.cmd`)](#1-installation-guide--quickstart-larp-launchercmd)
2. [Technical Discoveries (Why ~89k Real PSOs Were Incomplete)](#2-technical-discoveries-why-89k-real-psos-were-incomplete)
3. [What's New in `v1.2.4` + `v1.2.4.2` CPU, Memory & GPU Optimizations](#3-whats-new-in-v124--v1242-cpu-memory--gpu-optimizations)
4. [Advanced CLI Guide — 10-Phase Offline Precompiler](#4-advanced-cli-guide--10-phase-offline-precompiler)
5. [Fixing NVIDIA's 4 GB Shader Cache Cap](#5-fixing-nvidias-4-gb-shader-cache-cap)
6. [Save & Config Manager (`Manage-Saves.cmd`) & Portable PC Transfers](#6-save--config-manager-manage-savescmd--portable-pc-transfers)
7. [Benchmarks, Per-Version FPS/Stability & "Is It CPU-Bound?"](#7-benchmarks-per-version-fpsstability--is-it-cpu-bound)
8. [Credits, Indirect Contributors & Referenced Upstream PRs / Issues](#8-credits-indirect-contributors--referenced-upstream-prs--issues)

---

## 1. Installation Guide & Quickstart (`Larp-Launcher.cmd`)

### Prerequisites
- **Windows 10 / 11 (64-bit)** with a D3D12 GPU supporting Mesh Shaders and Barycentrics.
- **Python 3.10+ (64-bit / Windows x64 recommended)** from [python.org](https://www.python.org/downloads/windows/) — check **"Add python.exe to PATH"** during installation. *(Our PS09 bounded-read and streaming-pickle fixes also save ~500+ MiB RAM and protect 32-bit installs, and `Larp-Launcher.cmd` automatically prefers 64-bit Python when installed.)*
- Your extracted Xbox game folder containing **`game_scarlett_master.exe`** and **`shaders.rpf`**.

### Step-by-Step Setup
1. **Download & Extract:** Download the release `.zip` from the Releases page and extract it to a dedicated folder (e.g., `D:\Games\Grand Theft Auto VI\larp-enhanced\1.2.4.2\`). Keep each version in its own folder — this build keeps `cache\` and `data\` **100% self-contained**.
2. **Launch the GUI:** Double-click **`Larp-Launcher.cmd`** in the extracted folder.
   - It **auto-detects your Windows language** (`English`, `Português (BR)`, `Español`, extensible via `locales\*.json` with English fallback) and shows RAM-matched batch sizes, hover tooltips, and `? FAQ`.
   - *(Optional CLI alternative:* run `configure.cmd` once, then launch via `series-x.cmd` or `series-s.cmd`.)
3. **Point to Your Game Folder (Step 1 in Launcher):**
   - Click **"Browse..."** and select the folder containing `game_scarlett_master.exe` and `shaders.rpf` (saved to `game-dir.txt`).
   - **External SSD / Windows To Go note:** If you move the folder across PCs or boot from Windows To Go (where `G:\` or `E:\` becomes `C:\`), `bin\launch.ps1`, `run_v123_compiler.py`, and `larp_launcher.py` **automatically remap the drive letter** or check parent folders (`..\..`) and self-heal `game-dir.txt`.
4. **Environment Checks — NVIDIA 4 GB Cap & `blake3` (Step 2 in Launcher):**
   - **NVIDIA users:** If the Launcher warns about the 4 GB global shader cache cap ([Issue #2512](https://github.com/larpcity/larp/issues/2512)), click **"Fix 4 GB Cap + 2 GB Heap (Admin)"** (or run `Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`).
   - **Python `blake3`:** Required by the precompiler to compute LARP shader IDs and verify `.blob` checksums (`VICBLOB1`). Click **"Install blake3 (pip)"** if prompted.
5. **Offline Shader & PSO Precompilation (Step 3 in Launcher):**
   - Leave **Batch Size** on **`Auto`** (`4k` ≤ 16 GB RAM, `16k` ≤ 32 GB, `32k` ≤ 48 GB, `64k` ≥ 64 GB) and click **"Precompile All (10 Phases)"**.
   - You can **Pause / Resume**, **Start Over**, **Verify Cache & Shaders**, or **Repair Missing Only** at any time; closing the Launcher lets you keep precompiling in the background.
6. **Play (Step 4 in Launcher):**
   - Pick **Resolution** (`720p`–`4K` or `21:9`/`32:9` Ultrawide, applied on next launch), **Ray Tracing preset** (`RT Off / Minimal`, `Balanced`, `Console Default`, or `RT Full / Ultra` — for both **Series X** and **Series S**), **Upscaler Mode**, **Frame Gen**, and **FPS cap** (`30`/`40`/`60`), then click **Play — Xbox Series X** or **Series S**.
   - **Pick the right Upscaler Mode (Confirmed Visual Bug Warning — [Issue #1811](https://github.com/larpcity/larp/issues/1811)):**
     - **Avoid `upscaler_mode = ultra quality` at `2560x1440`** (`1968x1104`, scale `0.77 > 2/3`): verified DX12 swapchain captures confirm dark blocky pixelation in water and glass reflections even with `FG Off` and DLSS Preset `M`.
     - **Recommended 100% clean profiles (RTX 5070 Ti):** **`2560x1440` + `DLSS Quality` + `MFG 3x` + `Reflex Boost`** (`~76 FPS` displayed, universal Series X & Series S) or **`3840x2160` (4K supersampling) + `DLSS Performance` + `MFG 3x` + `Reflex Boost`** (`~80.6 FPS` displayed on Series X, razor-sharp reflections).
     - *Note on 60 Hz displays / Parsec:* keep game `resolution` ≤ active Windows monitor resolution so DXGI keeps `tearing=true`; otherwise `v1.2.4` disables tearing and VSync caps `FG 3x` at `60/3 = 20 FPS`.

### Troubleshooting `blake3` ("Installed with `pip install blake3`, Still Fails")
If you previously saw `ModuleNotFoundError: No module named 'blake3.blake3'` even after running `pip install blake3`, there are two common causes — **both fixed in this release**:
1. **Bundled `cp311` binary shadowing Python 3.12+:** Older precompiler scripts inserted `tools\blake3_deps` (containing a Python 3.11 `.pyd`) at `sys.path[0]`, overriding `site-packages` on Python 3.12/3.13/3.14. Our scripts now try your system Python's `site-packages` **first** and only fall back to `tools\blake3_deps` on `ImportError`.
2. **Multiple Python versions installed (`python` vs `py`):** If `pip install blake3` installed into Python 3.12 while `python` on `PATH` runs Python 3.11 (or vice versa), install explicitly into the interpreter that runs the script:
   ```bat
   python -m pip install --upgrade blake3
   ```
   Verify with `python -c "import sys; from blake3 import blake3; print(sys.version, blake3(b'ok').hexdigest()[:16])"`.

---

## 2. Technical Discoveries (Why ~89k Real PSOs Were Incomplete)

Even after dozens of hours of play, runtime catalogs (`created-pipelines.bin`) plateaued around ~89k Pipeline State Objects (PSOs) because the engine only registers shaders and PSOs from areas actually drawn on screen.

By reverse-engineering `shaders.rpf` (`tools/pso-precompiler/inspect_rpf9_pso.py`):
- **`SGD5`**: `26,503` zlib-compressed DXBC containers (`25,889` unique hashes; `25,893` merged), complete with `<func>_<8hex_fx_hash>_Wrapped` symbol names and `ISG1` / `OSG1` / `HASH` chunks.
- **`PS09`**: `25,471` Rockstar precompiled Xbox graphics PSO records. The trailing 16 bytes of each binding metadata block (`meta[sz - 28 : sz - 12]`) match **`DXBC HASH[4:20]`** byte-for-byte, mapping **`25,450 / 25,471` (`99.92%`)** of console graphics PSOs back to exact `SGD5` shader pairs offline!
- **D3D12 Padding Canonicalization**: zeroing uninitialized padding bytes in `D3D12_DEPTH_STENCIL_DESC1` and `D3D12_BLEND_DESC` raises cross-run graphics pipeline recall from **13.6% → 81.8%** on Mesh+Pixel and **100%** on Mesh-only.

### NVIDIA's 4 GB Global Cache Cap ([Issue #2512](https://github.com/larpcity/larp/issues/2512)) & Per-Executable `D3DSCache`
1. Windows/NVIDIA stores a separate `.dxcache` per executable path under `%LOCALAPPDATA%\D3DSCache\`, capped globally at **4096 MB (4 GiB)** by default (`0x00AC8497`). Because LARP's 85k–228k PSOs exceed 4 GiB, old entries get evicted and NVIDIA synchronously rebuilds pipelines mid-game (`250 ms – 2,297 ms` stalls even with `.blob` files present).
2. `v1.2.4.2` solves both halves: compiling fresh with your target `bin\larp.exe` (populating both `.blob`s and its own `D3DSCache`) + providing 1-click `nv-profile --mb 2048 --cache-unlimited`.

---

## 3. What's New in `v1.2.4` + `v1.2.4.2` CPU, Memory & GPU Optimizations

### Upstream `v1.2.4` (`00af3db5`) + `upstream/main` (`7c24b49b`)
- **`larp-shader` ([PR #2233](https://github.com/larpcity/larp/pull/2233))**: **27% faster** wave32 shader translation.
- **Warm Manifest ([PR #2007](https://github.com/larpcity/larp/pull/2007))**: `warm-manifest-v1.bin` skips on-disk `.blob` pipelines in ~60 ms on startup.
- **CPU hot-paths ([PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), [PR #1230](https://github.com/larpcity/larp/pull/1230))**: zero-alloc `execute_own` fast path, redundant backbuffer barrier elision, fixed-function D3D12 state deduplication, and untouched empty command list skipping.
- **Memory / VRAM / Detile / XGameSave ([PR #2014](https://github.com/larpcity/larp/pull/2014), [PR #1716](https://github.com/larpcity/larp/pull/1716), [PR #1717](https://github.com/larpcity/larp/pull/1717), [PR #1760](https://github.com/larpcity/larp/pull/1760), [PR #2537](https://github.com/larpcity/larp/pull/2537))**: shared heaps for small GPU-owned host copies, cache-line coalesced texture detile/tile, VRAM stability, big-block realloc safety, and save crash-recovery.

### CPU, Memory & GPU Optimization Breakdown in `v1.2.4.2`
- **Always-on CPU improvements (zero regression risk):**
  - Lock-free thread-local subrender caches (`TRACK_TLS` 512 slots / `SHADOW_TLS` 64 slots in `subrender.rs`).
  - Batched barrier recording (`HostList::stated_many`), batched PSO/root retention (`HostList::keep_pair`), and read-first TTAS in `pipeline::bound()`.
  - Upstream [PR #1230](https://github.com/larpcity/larp/pull/1230), [PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), and [PR #2233](https://github.com/larpcity/larp/pull/2233).
- **Always-on Memory & GPU stability improvements:**
  - GPU settle before rebuild allocations on mid-game upscaler/resolution reset ([PR #2785](https://github.com/larpcity/larp/pull/2785)), preventing VRAM spikes.
  - NVIDIA stale user-data fix ([Issue #433](https://github.com/larpcity/larp/issues/433) / [PR #2811](https://github.com/larpcity/larp/pull/2811)), wave32 tiled shadow fixes ([PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586)), DLSS/NIS scalar & HDR sanitization ([PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416)), and `LARP_DLSS_CROP_PADDING=1`. *(Note: [PR #2650](https://github.com/larpcity/larp/pull/2650) was intentionally reverted after live testing showed dividing `DLSSG.MvecScaleX/Y` broke native NGX DLSS-G motion vectors and warped screen edges.)*
  - Automatic NvAPI 4 GB disk-cache detection & `--cache-unlimited` fix ([Issue #2512](https://github.com/larpcity/larp/issues/2512)), plus guaranteed pipeline cache saving on F10 Restart/exit ([PR #2514](https://github.com/larpcity/larp/pull/2514)).
- **Opt-in A/B switches (kept OFF by default in `bin\launch.ps1` after real-world testing):**
  - `LARP_FRAME_STATS=1` (profiling only — activates `FENCES`/`SLEEPS` mutex instrumentation), `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` ([PR #2813](https://github.com/larpcity/larp/pull/2813)), `LARP_OPT_SHADOW_CACHE=1`, `LARP_COPY_MEMO=1`, `LARP_TEXTURE_AT_CACHE=1`, `LARP_DESCRIPTOR_STRIPES=1`, `LARP_ASYNC_PIPELINES=1` ([PR #2673](https://github.com/larpcity/larp/pull/2673)).
  - **Why these are OFF by default:** Live telemetry on an 8C/16T Ryzen 7 5700X showed that enabling all 10 toggles simultaneously saturated all 8 physical cores with SMT contention (`70–79.7%` CPU / `11–12.8` active threads) and thrashed per-core 512 KB L2 caches in `8k–13k` draw scenes, doubling `preparing` time (`7.5–8.1 ms → 11.5–19.1 ms`) and dropping heavy-scene FPS below `20 FPS`. Keeping `bin\launch.ps1` on the clean `v1.2.3.1` runtime switches restores full speed while leaving every toggle available for isolated A/B tests.

### Custom & Audited PRs Integrated in `v1.2.4.2`
| Area | Source | Effect |
|---|---|---|
| **NVIDIA Stale User-Data ([Issue #433](https://github.com/larpcity/larp/issues/433))** | [PR #2811](https://github.com/larpcity/larp/pull/2811) | Eliminates black/flickering objects on NVIDIA mesh-shader pipelines via dynamic `USER_ZERO` row indexing. |
| **Wave32 Tiled Shadows** | [PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586) | Places all **13** unreplaced `CS_ShadowRenderTiled*` shaders in `Rule::LanePairs`. |
| **Async Post-Load PSOs** | [PR #2673](https://github.com/larpcity/larp/pull/2673) | Opt-in `LARP_ASYNC_PIPELINES=1` compiles non-lasting graphics PSOs asynchronously after world load. |
| **Guaranteed Cache Persistence** | [PR #2514](https://github.com/larpcity/larp/pull/2514) | Saves `created-pipelines.bin` & `warm-manifest-v1.bin` on F10 Restart, title exit, and console close. |
| **0.5 ms Timer & Short Sleep** | [PR #2813](https://github.com/larpcity/larp/pull/2813) | Opt-in `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` for non-audio `Sleep(1)` polling loops (off by default to avoid 8-core SMT saturation). |
| **Multi-Core Recording & Locks** | Custom `v1.2.4.1` | Lock-free `TRACK_TLS` (512) / `SHADOW_TLS` (64) in `subrender.rs`, `HostList::stated_many`, `HostList::keep_pair`, `pipeline::bound()` TTAS, plus opt-in `LARP_OPT_SHADOW_CACHE=1`. |
| **DLSS / NIS / Frame Gen** | [PR #2785](https://github.com/larpcity/larp/pull/2785), [PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416), [PR #1558](https://github.com/larpcity/larp/pull/1558), [Issue #1811](https://github.com/larpcity/larp/issues/1811) | GPU settle across reset before rebuild allocations, `LARP_DLSS_CROP_PADDING=1`, NaN/Inf/HDR sanitization, optional `0xD8` bias mask, `scale > 2/3` warning. |
| **Stability & Crash Fixes** | [PR #709](https://github.com/larpcity/larp/pull/709), [PR #2288](https://github.com/larpcity/larp/pull/2288), [PR #2537](https://github.com/larpcity/larp/pull/2537) | Range allocator lock isolation, `wrapping_mul` in `clwb_loop`, safe big-block reallocation ordering. |
| **NVIDIA 4 GB Cap & Telemetry** | [Issue #2512](https://github.com/larpcity/larp/issues/2512) + Custom | NvAPI `GetBaseProfile` (`0x00AC8497`) detection + `--cache-unlimited` in `nv-profile` + advisor warning; opt-in `LARP_FRAME_STATS=1` logs `GetProcessTimes` % CPU & waits. |
| **Offline GNU Build** | Custom `v1.2.4.1` | Agility SDK `.def` exports on MinGW (`apps/larp/build.rs`), `-luuid` link (`crates/larp-gpu/build.rs`), offline build without external `mimalloc`. |

---

## 4. Advanced CLI Guide — 10-Phase Offline Precompiler

Scripts live under [`tools/pso-precompiler/`](tools/pso-precompiler/).

### 10-Phase Breakdown (`228,467` Total Items on `v1.2.4.1`)
| Phase | ID | Source | Items | `quad_mask` |
|---:|---|---|---:|---:|
| 1 | `base_observed` | Merged real gameplay catalogs (`1.1.12` + `1.2.0` + `1.2.3` + `1.2.3.1`) | `88,805` | `603` |
| 2 | `quad_observed` | `quad_mask` variants across observed graphics states | `8,144` | `8,144` |
| 3 | `pred_mesh_only` | Co-occurrence predicted Mesh-only PSOs | `6,426` | `0` |
| 4 | `pred_mesh_pixel` | Co-occurrence predicted Mesh+Pixel PSOs | `62,579` | `0` |
| 5 | `pred_vertex_pixel` | Co-occurrence predicted Vertex+Pixel PSOs | `11,049` | `0` |
| 6 | `extra_rpf9_shaders` | Extra `SGD5` shaders from `shaders.rpf` | `6,634` | `0` |
| 7 | `pred_quad_variants` | `quad_mask` variants for predicted PSOs | `17,736` | `17,736` |
| 8 | `ps09_exact_unseen_pairs` | Exact unseen `PS09` pairs (`99.92%` mapped) | `3,290` | `1,803` |
| 9 | `sgd5_unseen_ms_only` | Unseen `SGD5` Mesh-only shaders | `3,804` | `815` |
| 10 | `sgd5_unseen_fx_sig_pairs` | Unseen `SGD5` pairs matched via `fx_hash` + `OSG1`/`ISG1`/RT | `20,000` | `0` |
| **Seal** | `seal_warm_manifest` | Final `LARP_PRELOAD=1` pass using `launch.ps1`'s exact env to seal `warm-manifest-v1.bin` | — | — |

### Commands
- **`Compile-All-1241.cmd`** (or `python run_v123_compiler.py series-x --exe bin\larp.exe --batch-size auto`) — runs all 10 phases + warm-manifest seal.
- **`Compile-Unseen.cmd`** (or `python run_v123_compiler.py --unseen-only series-x`) — compiles Phases 8–10 only.
- **Integrity & Repair:** `--verify` (fast header scan of `.dxil`, `.blob`, deleted files, `warm-manifest-v1.bin`), `--verify-hash` (full BLAKE3 `.blob` verification), `--repair` (purges corrupt entries, skips valid `.blobs` at ~60k/s, rebuilds ONLY missing shaders/PSOs).
- **RAM-Aware Batching & Control:** `--batch-size <auto|4096|8192|16384|32768|65536|max>` (auto recommends `4k` ≤ 16 GB, `16k` ≤ 32 GB, `32k` ≤ 48 GB, `64k` ≥ 64 GB), `--reset-progress`, `--wipe-cache`, `--preview`, `--rebuild`, `--phases p1,p2`, `--exe <path>`, `--no-ui`. Checkpoints save after every batch in `pattern-evidence\checkpoint.json` (or pause cleanly with `stop.request` / Launcher **Pause**).

### Using This Precompiler & Launcher with Original (Stock) LARP vs `v1.2.4.2`
Can a user run these tools with **official unmodified LARP (`v1.2.4` / `v1.2.3`)**? **Yes** — including isolated `pattern-batch` slicing (because `LARP_PRELOAD=1` and `LARP_PIPELINE_CACHE_DIR` are built into upstream LARP):

| Feature / Tool | Stock Official LARP (`v1.2.4`) | Modified `v1.2.4.2` (This Fork) | Notes |
|---|---|---|---|
| **10-Phase Precompiler (`run_v123_compiler.py`) + Batching** | **Works 100%** | **Works 100%** | Uses upstream `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` and auto-reads `bin\launch.ps1` to match your exact `larp.exe` and `warm-manifest-v1.bin`. |
| **GUI Launcher (`Larp-Launcher.cmd`)** | **Works 100%** | **Works 100%** | Multilingual (`EN`/`PT-BR`/`ES` + `locales/*.json`), RAM batch size, Verify/Repair, Resolution, RT presets (`SX` & `SS`), Upscaler, FG, FPS & Console. |
| **Save & Config Manager (`Manage-Saves.cmd`)** | **Works 100%** | **Works 100%** | Local backups, slots, and cross-PC `.zip` transfers use standard `data\7952987A\`, `options.ini`, `controls.ini`. |
| **NVIDIA 2 GB Shader Heap (`nv-profile --mb 2048`)** | **Works 100%** | **Works 100%** | Built into upstream LARP. |
| **NVIDIA Unlimited Cache (`--cache-unlimited`)** | Manual in NVIDIA Control Panel / App | **1-Click Admin CLI** | Stock `larp.exe` lacks `0x00AC8497` NvAPI support; Launcher detects stock builds and reminds you to set *Shader Cache Size = Unlimited* manually. |
| **Stability/CPU Patches ([PR #2811](https://github.com/larpcity/larp/pull/2811), [PR #2549](https://github.com/larpcity/larp/pull/2549)+[PR #2586](https://github.com/larpcity/larp/pull/2586), [PR #2673](https://github.com/larpcity/larp/pull/2673), [PR #2514](https://github.com/larpcity/larp/pull/2514), [PR #2813](https://github.com/larpcity/larp/pull/2813), TLS hotpaths, `LARP_FRAME_STATS`)** | Not included | **Included** | Eliminates NVIDIA [Issue #433](https://github.com/larpcity/larp/issues/433) black meshes, adds wave32 tiled shadow replacements, async PSOs, 0.5 ms timer, and lock-free TLS hotpaths. |

> [!WARNING]
> **Always precompile using the exact same `bin\larp.exe` you play with.** Windows stores `%LOCALAPPDATA%\D3DSCache\` per executable path, `warm-manifest-v1.bin` hashes the `larp.exe` build, and `v1.2.4.1` includes shader translation fixes ([PR #2811](https://github.com/larpcity/larp/pull/2811) / [PR #2549](https://github.com/larpcity/larp/pull/2549) / [PR #2586](https://github.com/larpcity/larp/pull/2586)) that produce different `.dxil`/`.blob` hashes from stock `v1.2.4`. Never copy a `.blob` cache compiled by stock `v1.2.4` into `v1.2.4.1` (or vice versa).

---

## 5. Fixing NVIDIA's 4 GB Shader Cache Cap

See [Issue #2512](https://github.com/larpcity/larp/issues/2512).

- **Check status:** `bin\larp.exe nv-profile`
- **1-Click Admin Fix:** run **`Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`** (or click Fix in `Larp-Launcher.cmd`), which runs:
  ```bat
  bin\larp.exe nv-profile --mb 2048 --cache-unlimited
  ```

---

## 6. Save & Config Manager (`Manage-Saves.cmd`) & Portable PC Transfers

This edition keeps `data\` and `cache\` **self-contained inside its own folder**.

Run **`Manage-Saves.cmd`** (interactive menu) or [`tools/save-manager/manage_saves.ps1`](tools/save-manager/manage_saves.ps1) *(all destructive actions automatically create `auto-safety-*.zip` first)*:

- **Quick Backup vs Export Portable `.zip`:**
  - **Quick Backup** (`Manage-Saves.cmd backup -Label before-test`): creates a fast timestamped local snapshot inside `backups\`.
  - **Export Portable `.zip`** (`Manage-Saves.cmd export-portable` or **"Export Portable .zip"** in Launcher): lets you pick any destination (USB drive, cloud folder, Desktop) and bundles `data\7952987A\{saves,settings.ini,menu_style.ini,storage\settings}`, `options.ini`, `controls.ini`, `bundle-manifest.json`, and `LEIA-ME-PORTATIL.txt`.
- **Importing / Portable PC Transfer (`import-portable`):**
  1. On your new PC (or after a reinstall), click **"Import .zip / Restore"** in `Larp-Launcher.cmd` or run `Manage-Saves.cmd import-portable -Zip ".\portable-gtavi-save-config-....zip"`.
  2. It automatically takes a safety backup (`auto-safety-before-restore-*.zip`) before replacing saves/configs and **intentionally does NOT overwrite the target PC's `game-dir.txt`** so a different drive letter/path never breaks launching.
- **Named Save Slots:** `slot-save -Slot main`, `slot-load -Slot main`, `slot-new -Slot fresh`
- **Reset:** `reset-config` (resets F10 + controls + XML while keeping saves), `reset-save`, or `reset-all`.

---

## 7. Benchmarks, Per-Version FPS/Stability & "Is It CPU-Bound?"

### Per-Version FPS, Stability & Cache Comparison (Ryzen 7 5700X + RTX 5070 Ti 16 GB)
| Version | Logged Sessions / Playtime | Base FPS (Median / p10) | Stability (Crashes / Stalls) | Peak RAM / VRAM | Cache & Key Takeaway |
|---|---:|---:|---|---:|---|
| **`v1.1.12`** | `9` sessions (`2.08 h`) | SX `27.4–29.8` / `16.5–22.3`<br>SS `29.4–30.0` / `19.1–23.0` | `29` crash lines, `1` stall | `14.87 GiB` RAM | Early organic discovery (`19,064` shaders, `88,744` PSOs); warm startup `17.4–27.5 s`. |
| **`v1.2.0`** | `2` sessions (`7.04 h`) | `30.0` *(menu/light scenes)* | `8` crash lines, `1` stall | `6.52 GiB` RAM | Confirmed `1,175.3 s` cold compile without warm-manifest and organic catalog ceiling. |
| **`v1.2.3`** *(offline)* | 7-phase precompile | — | Clean non-VM run | — | `199,725` items in `3,570 s` (`59m 30s`) → `160,496` `.blob`s (`11.20 GiB`) + `29,983` DXILs (`1.25 GiB`). |
| **`v1.2.3.1`** *(clean baseline)* | `15` sessions (`4.0+ h`, SX & SS) | SX `22.9–35.0` *(by draw load)*<br>SS `28.1–29.0` *(30 cap)* | **`0` crashes / `0` hangs** *(4 GB NV cache eviction stalls `1.6–2.3 s`)* | `10.15 GiB` RAM<br>`11.02 GiB` SX / `9.06 GiB` SS | **`564/564` (`100%`) `.blob` hit rate**; at `~9k` draws: `7.5–8.1 ms` prep, **`27.6–28.0 FPS`**, GPU `80–88%`. |
| **`v1.2.4.1` (initial 10-flag `launch.ps1`)** | `7` sessions (5 SS, 2 SX) | SX `26.2` (`33.2` @ 2–4k draws, **`17.3–19.6` @ 9–11k draws**)<br>SS **`13.8–18.7`** (`7.5–9k` draws) | **`0` crashes**, **`0` dropped PSOs** (`warm-manifest` `94,492`) | `9.75 GiB` RAM<br>`8.97 GiB` VRAM | Beat `1.2.3.1` by **`+3.4 to +5.0 FPS`** at `2k–8k` draws, but stacking all 10 opt-in env flags caused SMT (`70–79.7%` CPU) + L2 thrashing at `8k–13k` draws (`prep` doubled to `11.5–19.1 ms`). |
| **`v1.2.4.2` (current release — clean `launch.ps1` + FG fix)** | Live verified (`0` warns / `0` errs) | SX `prep` **`7.50 ms`** @ 6–8k draws (`-17%` vs `1.2.3.1`), **`9.15 ms`** @ 8–10k (`-10%`) | **`0` crashes**, `231,500` `.blob`s (`0` corrupt) | — | Reverted [PR #2650](https://github.com/larpcity/larp/pull/2650) (fixed DLSS-G edge warping), reverted 10-flag `launch.ps1` to `v1.2.3.1` clean switches + `options.ini` baseline, fixed `blake3` Python 3.12+ precedence & Windows To Go drive remap. |

### Draw-Bucketed A/B Proof: `v1.2.3.1` vs `v1.2.4.1` (Before Cleaning `launch.ps1`)
| Draws / Frame Bucket | `v1.2.3.1` Series X (Clean `launch.ps1`) | `v1.2.4.1` Series X (10 Extra Flags ON) | What Happened |
|---|---:|---:|---|
| `2,000 – 4,000` | `28.2 FPS` (`5.80 ms` prep, GPU `63%`) | **`33.2 FPS`** (`5.30 ms` prep, GPU `73%`) | Always-on `v1.2.4` + `v1.2.4.1` wins (**`+5.0 FPS`**). |
| `4,000 – 6,000` | `25.4 FPS` (`7.15 ms` prep, GPU `65%`) | **`30.4 FPS`** (`6.80 ms` prep, GPU `82%`) | Always-on `v1.2.4` + `v1.2.4.1` wins (**`+5.0 FPS`**). |
| `6,000 – 8,000` | `22.9 FPS` (`9.00 ms` prep, GPU `64%`) | **`26.3 FPS`** (`9.20 ms` prep, GPU `75%`) | Still faster (**`+3.4 FPS`**), `prep` starts rising. |
| `8,000 – 10,000` | `20.8 FPS` (`10.15 ms` prep, GPU `64%`) | `22.3 FPS` (`12.20 ms` prep, GPU `60%`, dips to `17.3 FPS` / `19.1 ms` prep) | 10 stacked flags saturate SMT (`70–79.7%` CPU) and thrash L2 cache, starving the GPU (`51–58%`). |

### FAQ: "Is It CPU-Bound?" (Why Are Both CPU % and GPU % Below 100%?)
A common question when reading the bottleneck table (`GPU Busy ~63%` while Windows Task Manager shows `~25–45%` total CPU): **"Wait — is it CPU-bound?"**

**Yes — it is *critical-path* CPU-bound (few-thread bottleneck), not all-core CPU-bound:**
1. **Why total CPU % stays around 25–45%:** On an 8-core / 16-thread Ryzen 7 5700X, Windows reports aggregate usage across all 16 logical threads. If 2–4 critical threads (the game's main simulation/render thread + LARP's D3D12 command-list recording and `ExecuteCommandLists` submission path) are pinned at 100% while the remaining 12 threads sit idle, total CPU reads only ~25–35% even though the frame cannot finish any faster.
2. **Why GPU % sits around 47–66%:** The RTX 5070 Ti renders each frame quickly and then waits idle for the CPU to finish recording `5,600–14,600` Xbox D3D12.X draw calls (`7.3–10.6 ms` in `preparing` + title CPU tick).
3. **Direct proof from the logs:**
   - Switching to **Xbox Series S** cuts draw calls roughly in half (`~2,200–4,800` draws, `4.0–7.0 ms` prep) and immediately lifts base FPS to the 30 FPS lock without changing resolution.
   - Cranking `rt_dynamic_shadows` / `rt_directional_shadows` / `bvh_quality` to `ultra` adds thousands of extra draw calls and CPU BVH/submission work, dropping FPS to `13.8–19.6 FPS` while GPU utilization stays at `55–66%`.
   - Turning on `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` + `LARP_FRAME_STATS=1` pushed total CPU to `70–79.7%` (11–12.8 active threads), causing SMT contention on the 8 physical cores and immediately *lowering* GPU utilization (`80–88% → 51–58%`) and FPS!

### Real Gameplay Coverage & Verified 10-Phase Precompile Artifacts (`v1.2.4.1`)
- **NVIDIA 2048 MiB Shader Heap + Unlimited Cache ([Issue #2512](https://github.com/larpcity/larp/issues/2512)):** Deterministic A/B testing (`C1` vs `D1` on RTX 5070 Ti + Ryzen 7 5700X) confirmed raising the shader heap from `512 → 2048 MiB` cuts `p99` frame time by **`-15.8%`** (`51.8 → 43.6 ms`) and max hitch by **`-27.1%`** (`282.1 → 205.6 ms`) at identical `29.47 FPS`.
- **Deterministic Static-Scene A/B Summary (`v1.2.4.2`, Series X, Ryzen 7 5700X + RTX 5070 Ti, `0` dropped PSOs / `0` errors):**
  - `D1` (`1440p DLSS Quality`, `FG Off`, **2048 MiB Heap**): **`29.47 FPS`**, `med 32.4 / p95 40.0 / p99 43.6 / max 205.6 ms`, `6.37 ms` prep, `8.2 GB` VRAM.
  - `C3` (`LARP_KEEP_GRAPHICS_PIPELINES=1`): `25.03 FPS` (**`-15%` regression** and `2×` slower boot on 8C/16T).
  - `C6` (4 opt-in TLS/cache toggles ON): `26.70 FPS` (**`-9.4%` regression** on 8C/16T — independently confirming why they stay OFF by default).
  - `FINAL` (`1440p DLSS Quality` Preset `M` + `MFG 3x` + `Reflex Boost`): **`25.42` base (`~76.3` displayed)**, `max 180.7 ms`, `100%` clean visuals.
  - `D3` (`4K DLSS Performance` Preset `M` + `MFG 3x` + `Reflex Boost`): **`26.88` base (`~80.6` displayed)**, `max 223.6 ms`, `100%` clean supersampled visuals.
- **Runtime pipeline blob cache hit rate (`v1.2.3.1`, 3.26 h audit):** **`564 / 564` (`100.0%`)** (`created_in_play_compiled = 0`, `shader_cache_misses = 0`).
- **Unified 10-phase plan completed (`v1.2.4.1`):** **`228,467 / 228,467`** items (`4,404` `drawn-pipelines.txt` keys, `2,406` merged `quad-pipelines.txt` keys, `25,893` DXBC containers in `created-shaders.bin`, `92,095` `created-pipelines.bin` records).
- **Generated & verified artifacts (`--verify`):** **`166,557` `.blob`s** (`11.59 GiB`, `0` corrupt, `0` missing) + **`30,032` DXIL shaders** (`1.251 GiB`, `0` corrupt) + **`warm-manifest-v1.bin`** (`94,492` entries, `3,023,784` bytes).
- **Windows driver cache (`%LOCALAPPDATA%\D3DSCache\`):** grew from `23.217 GiB` to **`25.645 GiB`** (`+2.428 GiB` compiled specifically for `1.2.4.1\bin\larp.exe`).
- *Methodology note:* active batch runtime was `3,450 s` (`57m 30s`), however a concurrent VM was active during early Phase 1, so that run's wall-clock duration should not be compared as a clean speed benchmark against the `3,570 s` `v1.2.3` baseline.

---

## 8. Credits, Indirect Contributors & Referenced Upstream PRs / Issues

This personal build stands directly on the work of the upstream **[`larpcity/larp`](https://github.com/larpcity/larp)** maintainers and community contributors. Every upstream Pull Request and Issue below was used as a direct source, cherry-pick, or technical reference (indirect contributors):

### Upstream Issues Referenced
| Issue | Topic | How It Informed This Edition |
|---|---|---|
| [larpcity/larp#433](https://github.com/larpcity/larp/issues/433) | NVIDIA stale user-data / black flickering objects | Motivated integrating [PR #2811](https://github.com/larpcity/larp/pull/2811) (`USER_ZERO` dynamic row indexing). |
| [larpcity/larp#1811](https://github.com/larpcity/larp/issues/1811) | Upscaler render scale > 2/3 artifacts/limits | Added startup/runtime warning when render scale exceeds `2/3`. |
| [larpcity/larp#2512](https://github.com/larpcity/larp/issues/2512) | NVIDIA 4 GB global shader disk cache eviction stalls | Motivated NvAPI `0x00AC8497` detection, `nv-profile --cache-unlimited`, advisor warning, and 1-click Admin fix script. |

### Upstream Pull Requests Cherry-Picked, Merged or Referenced
| PR | Category | Contribution Summary |
|---|---|---|
| [larpcity/larp#709](https://github.com/larpcity/larp/pull/709) | Stability | Wrap range allocator slot ensure in its own lock. |
| [larpcity/larp#1230](https://github.com/larpcity/larp/pull/1230) | CPU Perf | Skip submitting untouched empty command lists to `ExecuteCommandLists`. |
| [larpcity/larp#1416](https://github.com/larpcity/larp/pull/1416) | DLSS / NIS | Non-finite scalar & linear HDR sanitization in DLSS and NIS. |
| [larpcity/larp#1448](https://github.com/larpcity/larp/pull/1448) | CPU Perf | Fast-path `execute_own` and skip redundant backbuffer barrier on present. |
| [larpcity/larp#1557](https://github.com/larpcity/larp/pull/1557) | CPU Perf | Deduplicate redundant fixed-function state calls and avoid depth-bounds `QI`. |
| [larpcity/larp#1558](https://github.com/larpcity/larp/pull/1558) | DLSS | Optional `0xD8` reactive bias mask toggle (`LARP_DLSS_BIAS_MASK`). |
| [larpcity/larp#1716](https://github.com/larpcity/larp/pull/1716) | Memory / Texture | Macro-tile cache-line coalesced detile/tile and static swizzle LUTs. |
| [larpcity/larp#1717](https://github.com/larpcity/larp/pull/1717) | Memory / VRAM | Place small GPU-owned host copies in shared heaps. |
| [larpcity/larp#1760](https://github.com/larpcity/larp/pull/1760) | Saves | XGameSave reliability and crash-recovery improvements. |
| [larpcity/larp#2007](https://github.com/larpcity/larp/pull/2007) | Pipeline Cache | `warm-manifest-v1.bin`, seeded catalog index, cached root signatures, worker boosts. |
| [larpcity/larp#2014](https://github.com/larpcity/larp/pull/2014) | Streamline / VRAM | Streamline integration and VRAM stability improvements. |
| [larpcity/larp#2111](https://github.com/larpcity/larp/pull/2111) | DLSS | Crop grid padding past output aspect (`LARP_DLSS_CROP_PADDING`). |
| [larpcity/larp#2233](https://github.com/larpcity/larp/pull/2233) | Shader Compiler | 27% faster wave32 `larp-shader` translation. |
| [larpcity/larp#2288](https://github.com/larpcity/larp/pull/2288) | Stability | Use `wrapping_mul` in `clwb_loop` emulation to prevent overflow crash. |
| [larpcity/larp#2514](https://github.com/larpcity/larp/pull/2514) | Pipeline Cache | Persist compiled pipelines on F10 Restart, title exit, and console close. |
| [larpcity/larp#2537](https://github.com/larpcity/larp/pull/2537) | Memory | Drop reallocated big block entry before inner `realloc` frees it. |
| [larpcity/larp#2549](https://github.com/larpcity/larp/pull/2549) | Shaders (Wave32) | Mark see-through tiled shadow shaders as `Rule::LanePairs` on 32-lane GPUs. |
| [larpcity/larp#2586](https://github.com/larpcity/larp/pull/2586) | Shaders (Wave32) | Add remaining `CS_ShadowRenderTiled*` variants to `Rule::LanePairs`. |
| [larpcity/larp#2650](https://github.com/larpcity/larp/pull/2650) | Frame Generation *(Reverted)* | Tested and reverted: dividing `DLSSG.MvecScaleX/Y` breaks native NGX pixel-space motion vectors (edge warping in motion). |
| [larpcity/larp#2673](https://github.com/larpcity/larp/pull/2673) | Pipeline Cache | Opt-in async compilation for non-lasting graphics pipelines after world load (`LARP_ASYNC_PIPELINES`). |
| [larpcity/larp#2785](https://github.com/larpcity/larp/pull/2785) | GPU / VRAM | Settle GPU at frame reset before rebuild allocates (`LARP_RESET_SETTLE`). |
| [larpcity/larp#2811](https://github.com/larpcity/larp/pull/2811) | Shaders (NVIDIA) | Fix reading user data at an unknown row on NVIDIA (`USER_ZERO` dynamic indexing). |
| [larpcity/larp#2813](https://github.com/larpcity/larp/pull/2813) | HLE / Timers | Opt-in 0.5 ms Windows timer resolution and high-resolution short `Sleep(1)` (`LARP_TIMER_RES_500US`, `LARP_SHORT_SLEEP_US`). |
