# LARP — Personal Optimized Edition (`v1.2.4.1`) + 10-Phase Offline Precompiler + Launcher & Save Manager

**English** · **[Português (BR)](README.pt-BR.md)** · **[Original LARP v1.2.4 README (Unmodified)](readme.larp.md)**

> [!IMPORTANT]
> **Modified Personal Build — No External Support Guarantee**
> This branch is a **personal modified and precompiled edition** tailored to my own Windows NVIDIA desktop setup (with a unified GUI launcher, 10-phase offline shader/PSO precompiler, cherry-picked stability/CPU PRs, NVIDIA 4 GB cache fix, and Save/Config Manager).
> - **Target hardware:** AMD Ryzen 7 5700X (8C/16T), NVIDIA GeForce RTX 5070 Ti 16 GB (Blackwell), 64 GB RAM, Windows 11.
> - **No support guarantee** is provided for other GPUs (AMD/Intel) or third-party setups.
> - **Original unmodified upstream `v1.2.4` README:** see **[readme.larp.md](readme.larp.md)**.

---

## Table of Contents

1. [Quickstart for New Users (`Larp-Launcher.cmd`)](#1-quickstart-for-new-users-larp-launchercmd)
2. [Technical Discoveries (Why ~89k Real PSOs Were Incomplete)](#2-technical-discoveries-why-89k-real-psos-were-incomplete)
3. [What's New in `v1.2.4` + `v1.2.4.1` Custom Optimizations](#3-whats-new-in-v124--v1241-custom-optimizations)
4. [Advanced CLI Guide — 10-Phase Offline Precompiler](#4-advanced-cli-guide--10-phase-offline-precompiler)
5. [Fixing NVIDIA's 4 GB Shader Cache Cap (`#2512`)](#5-fixing-nvidias-4-gb-shader-cache-cap-2512)
6. [Save & Config Manager (`Manage-Saves.cmd`) & Portable PC Transfers](#6-save--config-manager-manage-savescmd--portable-pc-transfers)
7. [Benchmarks & Empirical Validation](#7-benchmarks--empirical-validation)

---

## 1. Quickstart for New Users (`Larp-Launcher.cmd`)

You **do not need CLI knowledge or an AI assistant** to configure, precompile, back up saves, or play:
1. Install **Python 3.10+** on Windows (*"Add Python to PATH"* enabled).
2. Double-click **`Larp-Launcher.cmd`** in the package root. It **auto-detects your OS language** (`English`, `Português (BR)`, `Español`, extensible via `locales\*.json` with English fallback) and shows RAM-based batch recommendations + hover tooltips + `? FAQ`.
3. In the dark-mode GUI:
   - **Step 1:** Click **"Browse..."** and select your game folder (`game_scarlett_master.exe` + `shaders.rpf`).
   - **Step 2:** If NVIDIA warns about the 4 GB cap, click **"Fix 4 GB Cap + 2 GB Heap (Admin)"**. If `blake3` is missing (used to compute LARP's shader IDs & verify `.blob` integrity), click **"Install blake3 (pip)"**.
   - **Step 3:** Choose your RAM-matched **Batch Size** (or leave `Auto` — `65,536` on `64 GB` RAM) and click **"Precompile All (10 Phases)"**. You can **Pause / Resume**, **Start Over**, **Verify Cache & Shaders**, or **Repair Missing Only** at any time, and closing the Launcher gives the option to keep precompiling cleanly in the background.
   - **Step 4:** Configure **Resolution** (`720p`–`4K` or `21:9`/`32:9` Ultrawide, applied on next game start), **Ray Tracing preset** (`RT Off / Minimal`, `Balanced`, `Console Default`, or `RT Full / Ultra` — available for both **Series X** and **Series S**), **Upscaler Mode**, **Frame Gen**, and **FPS** (`30`/`40`/`60`), then click **Play — Xbox Series X** or **Series S** (runs cleanly without stray blank terminals and includes a live **Console / Log** viewer). Use Section 4 for **1-click Export / Import `.zip`** save transfers.

---

## 2. Technical Discoveries (Why ~89k Real PSOs Were Incomplete)

Even after dozens of hours of play, runtime catalogs (`created-pipelines.bin`) plateaued around ~89k Pipeline State Objects (PSOs) because the engine only registers shaders and PSOs from areas actually drawn on screen.

By reverse-engineering `shaders.rpf` (`tools/pso-precompiler/inspect_rpf9_pso.py`):
- **`SGD5`**: `26,503` zlib-compressed DXBC containers (`25,889` unique hashes; `25,893` merged), complete with `<func>_<8hex_fx_hash>_Wrapped` symbol names and `ISG1` / `OSG1` / `HASH` chunks.
- **`PS09`**: `25,471` Rockstar precompiled Xbox graphics PSO records. The trailing 16 bytes of each binding metadata block (`meta[sz - 28 : sz - 12]`) match **`DXBC HASH[4:20]`** byte-for-byte, mapping **`25,450 / 25,471` (`99.92%`)** of console graphics PSOs back to exact `SGD5` shader pairs offline!
- **D3D12 Padding Canonicalization**: zeroing uninitialized padding bytes in `D3D12_DEPTH_STENCIL_DESC1` and `D3D12_BLEND_DESC` raises cross-run graphics pipeline recall from **13.6% → 81.8%** on Mesh+Pixel and **100%** on Mesh-only.

### NVIDIA's 4 GB Global Cache Cap (`#2512`) & Per-Executable `D3DSCache`
1. Windows/NVIDIA stores a separate `.dxcache` per executable path under `%LOCALAPPDATA%\D3DSCache\`, capped globally at **4096 MB (4 GiB)** by default (`0x00AC8497`). Because LARP's 85k+–228k PSOs exceed 4 GiB, old entries get evicted and NVIDIA synchronously rebuilds pipelines mid-game (`250 ms – 2,297 ms` stalls even with `.blob` files present).
2. `v1.2.4.1` solves both halves: compiling fresh with `1.2.4.1\bin\larp.exe` (populating both `.blob`s and its own `D3DSCache`) + providing 1-click `nv-profile --mb 2048 --cache-unlimited`.

---

## 3. What's New in `v1.2.4` + `v1.2.4.1` Custom Optimizations

### Upstream `v1.2.4` (`00af3db5`) + `upstream/main` (`7c24b49b`)
- **`larp-shader` (`#2233`)**: **27% faster** wave32 shader translation.
- **Warm Manifest (`#2007`)**: `warm-manifest-v1.bin` skips on-disk `.blob` pipelines in ~60 ms on startup.
- **CPU hot-paths (`#1448`, `#1557`, `#1230`)**: zero-alloc `execute_own` fast path, redundant backbuffer barrier elision, fixed-function D3D12 state deduplication, and untouched empty command list skipping.
- **Streamline / Detile / XGameSave (`#2014`, `#1716`, `#1717`, `#1760`)**: VRAM stability and save crash-recovery.

### Custom & Audited PRs Integrated in `v1.2.4.1`
| Area | Source | Effect |
|---|---|---|
| **NVIDIA Stale User-Data (`#433`)** | PR `#2811` | Eliminates black/flickering objects on NVIDIA mesh-shader pipelines via dynamic `USER_ZERO` row indexing. |
| **Wave32 Tiled Shadows** | PR `#2549` + PR `#2586` | Places all **13** unreplaced `CS_ShadowRenderTiled*` shaders in `Rule::LanePairs`. |
| **Async Post-Load PSOs** | PR `#2673` | `LARP_ASYNC_PIPELINES=1` compiles non-lasting graphics PSOs asynchronously after world load. |
| **Guaranteed Cache Persistence** | PR `#2514` | Saves `created-pipelines.bin` & `warm-manifest-v1.bin` on F10 Restart, title exit, and console close. |
| **0.5 ms Timer & Short Sleep** | PR `#2813` | `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` prevents `~1.56 ms` `Sleep(1)` oversleeps in non-audio polling loops. |
| **Multi-Core Recording & TLS Locks** | Based on `5c43fe6` | Lock-free `TRACK_TLS` (512) / `SHADOW_TLS` (64) in `subrender.rs`, `HostList::stated_many`, `HostList::keep_pair`, `LARP_OPT_SHADOW_CACHE=1` (16-slot `KEPT_ANSWERS`), and `pipeline::bound()` TTAS. |
| **DLSS / NIS / Frame Gen** | PR `#2785`, `#2650`, `#2111`, `#1416`, `#1558`, `#1811` | GPU settle across reset before rebuild allocations, native FG MV scale normalization, `LARP_DLSS_CROP_PADDING=1`, NaN/Inf/HDR sanitization, optional `0xD8` bias mask, `scale > 2/3` warning. |
| **NVIDIA 4 GB Cap & Telemetry** | Custom `v1.2.4.1` | NvAPI `GetBaseProfile` (`0x00AC8497`) detection + `--cache-unlimited` in `nv-profile` + advisor warning; `LARP_FRAME_STATS=1` logs `GetProcessTimes` % CPU & waits without GPU timestamp overhead. |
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

### Using This Precompiler & Launcher with Original (Stock) LARP vs `v1.2.4.1`
Can a user run these tools with **official unmodified LARP (`v1.2.4` / `v1.2.3`)**? **Yes** — including isolated `pattern-batch` slicing (because `LARP_PRELOAD=1` and `LARP_PIPELINE_CACHE_DIR` are built into upstream LARP):

| Feature / Tool | Stock Official LARP (`v1.2.4`) | Modified `v1.2.4.1` (This Fork) | Notes |
|---|---|---|---|
| **10-Phase Precompiler (`run_v123_compiler.py`) + Batching** | **Works 100%** | **Works 100%** | Uses upstream `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` and auto-reads `bin\launch.ps1` to match your exact `larp.exe` and `warm-manifest-v1.bin`. |
| **GUI Launcher (`Larp-Launcher.cmd`)** | **Works 100%** | **Works 100%** | Multilingual (`EN`/`PT-BR`/`ES` + `locales/*.json`), RAM batch size, Verify/Repair, Resolution, RT presets (`SX` & `S`), Upscaler, FG, FPS & Console. |
| **Save & Config Manager (`Manage-Saves.cmd`)** | **Works 100%** | **Works 100%** | Local backups, slots, and cross-PC `.zip` transfers use standard `data\7952987A\`, `options.ini`, `controls.ini`. |
| **NVIDIA 2 GB Shader Heap (`nv-profile --mb 2048`)** | **Works 100%** | **Works 100%** | Built into upstream LARP. |
| **NVIDIA Unlimited Cache (`--cache-unlimited`)** | Manual in NVIDIA Control Panel / App | **1-Click Admin CLI** | Stock `larp.exe` lacks `0x00AC8497` NvAPI support; Launcher detects stock builds and reminds you to set *Shader Cache Size = Unlimited* manually. |
| **Stability/CPU Patches (`#2811`, `#2549`+`#2586`, `#2673`, `#2514`, `#2813`, TLS hotpaths, `LARP_FRAME_STATS`)** | Not included | **Included** | Eliminates NVIDIA `#433` black meshes, adds wave32 tiled shadow replacements, async PSOs, 0.5 ms timer, and TLS locks. |

> [!WARNING]
> **Always precompile using the exact same `bin\larp.exe` you play with.** Windows stores `%LOCALAPPDATA%\D3DSCache\` per executable path, `warm-manifest-v1.bin` hashes the `larp.exe` build, and `v1.2.4.1` includes shader translation fixes (`#2811` / `#2549` / `#2586`) that produce different `.dxil`/`.blob` hashes from stock `v1.2.4`. Never copy a `.blob` cache compiled by stock `v1.2.4` into `v1.2.4.1` (or vice versa).

---

## 5. Fixing NVIDIA's 4 GB Shader Cache Cap (`#2512`)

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

## 7. Benchmarks, Version Evolution & Gameplay Coverage (`12.37 h` Logged)

### Version Comparison vs Original (Stock) LARP (`17` Deduplicated Sessions, `12.37 h` Play)
| Version / Setup | Logged Playtime | Known Shaders (`created-shaders.bin`) | Known / Precompiled PSOs | Key Empirical Results & Newly Detected Shaders |
|---|---:|---:|---:|---|
| **Stock LARP (without offline precompiler)** | `0 → 12.37 h` | Organic only: plateaus at `~19,064 / 25,893` (`73.6%`) | Organic only: `60,620` (`7 h`) → `~88,805` (`12.4 h`) | Leaves **`6,829` (`26.4%`) `SGD5` shaders** & **`~139,662` unseen/predicted PSOs** uncompiled until first camera encounter; cold menu hold `1,175.3 s` (`19m 35s` on `v1.2.0`); stock 4 GB NVIDIA cache eviction triggers `1,632 – 2,293 ms` stutters even from `.blob`. |
| **`v1.1.12` (Early Catalog Discovery)** | **`2.08 h`** (`9` sessions) | `19,061 → 19,064` | `88,698 → 88,744` (`368 → 475` `quad_mask`, `3,030 → 3,486` `drawn`) | First warm startup timings **`17.4 – 27.5 s`** (`83,354` skipped with `.blob`), establishing the baseline catalog from Series X & Series S captures. |
| **`v1.2.0` (Endurance + Co-occurrence V1)** | **`7.04 h`** (`2` sessions, incl. `6.96 h` run) | `8,576` organic + `19,064` donor | `60,620` organic + `1,801` Mesh+Pixel test (`57,367` blobs) | Measured `1,175.3 s` cold compile without warm-manifest and confirmed organic discovery plateaus far below the static `shaders.rpf` shader pool. |
| **`v1.2.3` (7-Phase Offline Precompiler)** | Offline baseline (`0 h` extra play) | **`25,893`** (**`+6,829`** extracted from `shaders.rpf` `SGD5`) | **`199,725`** queued → **`160,496` `.blob`s** (`11.20 GiB`) + **`29,983` DXILs** (`1.25 GiB`) | Clean non-VM compile baseline: **`3,570 s` (`59m 30s`)**; reached **100%** of extractable non-geometry-shader `SGD5` DXBC containers. |
| **`v1.2.3.1` (Custom Patches + Play Audit)** | **`3.26 h`** (`6` sessions, SX & SS) | `25,893` seeded (`0` misses) | **`88,805`** base → `89,382` live (`+564` gameplay PSOs tracked) | **`564 / 564` (`100.0%`)** `.blob` hit rate in play (`created_in_play_compiled = 0`, `shader_cache_misses = 0`); warm menu ready in **`16.4 – 18.1 s`** (`82,358 – 83,056` skipped via `warm-manifest-v1.bin`); exposed per-exe `D3DSCache` + NVIDIA 4 GB cap (`2,293.0 ms` max driver stall). |
| **`v1.2.4.1` (This 10-Phase Edition)** | Cumulative **`12.37 h`** seed | **`25,893`** → **`30,032` DXILs** (`1.251 GiB`) | **`228,467`** items → **`166,557` `.blob`s** (`11.59 GiB`, **`+28,742`** unseen Phases 8–10) | Verified healthy (`0` corrupt); `warm-manifest-v1.bin` sealed (**`94,492` entries**, `2.88 MiB`); `D3DSCache` grew `23.217 → 25.645 GiB` (`+2.428 GiB`); `#2811`/`#2549`/`#2586`/`#2673`/`#2514`/`#2813`, `--cache-unlimited`, Launcher & Save Manager. |

### Real Gameplay Coverage Validation (`v1.2.3.1`, 3.26 hours across Series X & Series S)
- **Runtime pipeline blob cache hit rate:** **`564 / 564` (`100.0%`)** of new PSOs encountered in play were already precompiled as `.blob`s on disk (`created_in_play_compiled = 0`, `shader_cache_misses = 0`).
- **Series S vs Series X Bottleneck Profile (Ryzen 7 5700X + RTX 5070 Ti, 1440p DLSS Quality + FG 2x):**
  | Console Mode | Draws / frame (median / max) | CPU `prep` (median / max) | Base FPS (median) | GPU Busy (median) | Peak VRAM |
  |---|---:|---:|---:|---:|---:|
  | **Xbox Series S** | `1,624` / `4,842` (peak `11,320`) | `4.0–7.0 ms` / `18.5 ms` | **`28.1 – 29.0 FPS`** *(30 cap)* | `47% – 66%` | `7.46 GB` |
  | **Xbox Series X** | `5,676 – 6,108` / `14,624` | `7.3–8.9 ms` / `37.0 ms` | **`22.4 – 24.8 FPS`** | `63%` *(CPU-bound headroom)* | `10.84 GB` |

### Clean 7-Phase Precompile Baseline (`v1.2.3`, no concurrent VM)
- **Total compiled items:** `199,725` in **`3,570 s` (`59m 30s`)**
- **Generated artifacts:** `160,496` `.blob`s (`11.20 GiB`) + `29,983` DXIL shaders (`1.25 GiB`)

### Verified `v1.2.4.1` 10-Phase Results
- **Unified plan completed:** **`228,467 / 228,467`** items (`4,404` `drawn-pipelines.txt` keys, `603` initial / `2,406` merged `quad-pipelines.txt` keys, `25,893` DXBC containers in `created-shaders.bin`, `92,095` `created-pipelines.bin` records).
- **Generated & verified artifacts (`--verify`):** **`166,557` `.blob`s** (`11.59 GiB`, `0` corrupt, `0` missing) + **`30,032` DXIL shaders** (`1.251 GiB`, `0` corrupt) + **`warm-manifest-v1.bin`** (`94,492` entries, `3,023,784` bytes).
- **Windows driver cache (`%LOCALAPPDATA%\D3DSCache\`):** grew from `23.217 GiB` to **`25.645 GiB`** (`+2.428 GiB` compiled specifically for `1.2.4.1\bin\larp.exe`).
- *Benchmark methodology note:* active batch runtime was `3,450 s` (`57m 30s`), however a concurrent VM was active on the host during early Phase 1, so that run's wall-clock duration should not be used as a clean speed benchmark vs the `3,570 s` `v1.2.3` baseline.
