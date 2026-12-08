# LARP — Personal Optimized Edition (`v1.2.4.3`)

**English** · **[Português (BR)](README.pt-BR.md)** · **[Original LARP v1.2.4 README](readme.larp.md)**

> [!NOTE]
> **Personal Windows NVIDIA build** tuned for `Ryzen 7 5700X` + `RTX 5070 Ti 16 GB` + `64 GB RAM` + `Windows 11`. Includes a multilingual GUI Launcher (with DualSense/controller controls & High CPU Priority), graphical Save & Checkpoint Manager, 10-phase offline shader precompiler, NVML hardware telemetry, and NVIDIA cache fix. **No support guarantee** for third-party or AMD/Intel setups.

---

## Install & Play (5 Simple Steps)

### Step 1 — Install Python 64-bit
Download **Python 3.10+ (Windows installer 64-bit)** from [python.org](https://www.python.org/downloads/windows/).
- Check **"Add python.exe to PATH"** at the bottom of the installer before clicking Install.
- **Use 64-bit**, not 32-bit.

### Step 2 — Download & Extract
Download `larp-v1.2.4.3-personal-edition-windows.zip` from the **Releases** page and extract it to a clean folder (example: `D:\Games\GTA6\larp-1.2.4.3\`).
- Keep each LARP version in its own folder (`cache\` and `data\` stay isolated inside it).

> [!TIP]
> **Upgrading from an older version?**
> - **From `v1.2.4.1` or `v1.2.4.2` (this fork):** **No shader recompilation needed!** Close the game, create a Quick Backup first, and extract `v1.2.4.3` over your existing folder (replacing `bin\`, `tools\`, `locales\`, `*.cmd`, `*.py`). Your `data\` (saves/settings) and `cache\` (245k `.blob`s) stay 100% intact (only the first boot takes ~15 s to re-seal `warm-manifest-v1.bin`).
> - **From stock `v1.2.4` or `v1.2.3.x`:** Start in a **fresh folder**, transfer saves via **`Manage-Saves.cmd`** (*Export Portable `.zip`* → *Import `.zip`*), and run the 10-phase precompiler once.

### Step 3 — Open `Larp-Launcher.cmd`
Double-click **`Larp-Launcher.cmd`** inside the extracted folder.
- It detects your Windows language automatically (`English`, `Português (BR)`, `Español`).

### Step 4 — Follow Sections 1 → 2 → 3 inside the Launcher
1. **Game Folder:** Click **"Browse..."** and pick the folder containing `game_scarlett_master.exe` and `shaders.rpf`.
2. **Environment Fixes:**
   - If **`blake3`** shows missing, click **"Install blake3 (pip)"**.
   - *(NVIDIA only)* Click **"Fix 4 GB Cap + 2 GB Heap (Admin)"** once and accept UAC.
3. **Offline Precompile:** Leave Batch Size on **`Auto`** and click **"Precompile All (10 Phases)"**.
   - Wait for it to finish (you can **Pause / Resume** anytime, or close the Launcher and let it run in the background).

### Step 5 — Click Play
Choose **Play — Xbox Series X** (recommended for RTX 5070 Ti) or **Play — Xbox Series S**.

---

## Recommended Settings (RTX 5070 Ti, 1440p)

| Option | Recommended Value | Why |
|---|---|---|
| **Console Mode** | **Xbox Series X** *(or Series S for lower VRAM/60 Hz)* | Matches Series S FPS on `v1.2.4.2` with much higher visual fidelity (`~8.2–9.4 GB` VRAM). |
| **Resolution + Upscaler** | **`2560x1440` + `DLSS Quality`** *(or `4K` + `DLSS Performance`)* | 100% clean water & glass reflections (`~76–80 FPS` displayed with MFG 3x). |
| **Frame Gen & Reflex** | **`DLSS 3x`** *(or `2x` on 60 Hz)* + **`Reflex Boost`** | Smooth pacing without edge warping. |
| **Ray Tracing / Extra (`F10`)** | Leave at **`default`** (`motion_blur = off`) | Lowering RT gives **no FPS gain** on CPU-bound 5700X and only hurts visuals. |

> [!WARNING]
> **Avoid `upscaler_mode = ultra quality` at `2560x1440`** ([Issue #1811](https://github.com/larpcity/larp/issues/1811)): verified DX12 captures confirm dark blocky pixelation in water and glass reflections even with Frame Gen off. Use **`Quality`** (1440p) or **`Performance`** (4K).

---

## Common Problems & Instant Fixes

- **`blake3` error even after `pip install blake3`:** Run this exact command in Command Prompt to install into the active Python interpreter:
  ```bat
  python -m pip install --upgrade blake3
  ```
- **`MemoryError` during precompilation:** Uninstall 32-bit Python and install **Python 64-bit** from [python.org](https://www.python.org/downloads/windows/).
- **FPS locked at `20 FPS` (50 ms) with `FG 3x`:** Your game resolution is higher than your Windows/Parsec monitor resolution (which forces 60 Hz VSync). Set game resolution ≤ monitor resolution, or use `FG 2x` on 60 Hz displays.
- **External SSD / Windows To Go drive letter changed:** Just launch normally — `launch.ps1`, the precompiler, and the Launcher automatically detect the new drive letter and update `game-dir.txt`.

---

## Saves, Checkpoints & Moving to Another PC

Open the new dark-mode **Save & Checkpoint Manager GUI** via Section 4 in **`Larp-Launcher.cmd`** or by double-clicking **`Manage-Saves.cmd`**:
- **1-Click Checkpoints:** Create a named checkpoint before experimenting/messing around and roll back in 1 click (*Saves Only* by default, keeping your F10 settings untouched, with an automatic safety backup first).
- **Export / Import Portable `.zip`:** Transfer saves + F10 settings + controls to another PC while preserving the target PC's `game-dir.txt`.

---

## Technical Details & Benchmarks *(Expand for Deep Dive)*

<details>
<summary><strong>1. CPU, Memory & GPU Optimizations + Integrated Upstream PRs</strong></summary>

### Upstream `v1.2.4` (`00af3db5`) + `upstream/main` (`7c24b49b`)
- **Shader translation ([PR #2233](https://github.com/larpcity/larp/pull/2233)):** 27% faster wave32 `larp-shader` translation.
- **Warm Manifest ([PR #2007](https://github.com/larpcity/larp/pull/2007)):** `warm-manifest-v1.bin` skips on-disk `.blob` pipelines in ~60 ms on startup.
- **CPU hot-paths ([PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), [PR #1230](https://github.com/larpcity/larp/pull/1230)):** zero-alloc `execute_own`, redundant backbuffer barrier elision, fixed-function state deduplication, and empty command list skipping.
- **Memory / VRAM / Saves ([PR #2014](https://github.com/larpcity/larp/pull/2014), [PR #1716](https://github.com/larpcity/larp/pull/1716), [PR #1717](https://github.com/larpcity/larp/pull/1717), [PR #1760](https://github.com/larpcity/larp/pull/1760), [PR #2537](https://github.com/larpcity/larp/pull/2537)):** shared heaps for small GPU-owned copies, cache-line coalesced detile/tile, VRAM stability, big-block realloc safety, and XGameSave crash-recovery.

### Always-On Custom Improvements in `v1.2.4.3`
- **New in `v1.2.4.3` (zero shader-cache invalidation vs `v1.2.4.2`):**
  - 8 upstream CPU/perf patches: world `lod_scale` frame hold ([PR #1937](https://github.com/larpcity/larp/pull/1937)), opt-in CPU reverb bypass `LARP_DSP_REVERB=0` ([PR #2023](https://github.com/larpcity/larp/pull/2023)), zero-scratch `copyback` ([PR #2226](https://github.com/larpcity/larp/pull/2226)) and `bufobj` ([PR #2338](https://github.com/larpcity/larp/pull/2338)), in-place draw range compaction, `dstorage` buffer retention, and lock-free `hle/files` drive mask.
  - **`--stream-budget` raise support** (`pager.rs`): explicit `stream_budget` values (e.g. `6236` or `8000` MB on 16 GB GPUs) can now also **raise** Series S above its `3,977 MB` console cap (safely bounded by virtual arena & VRAM headroom).
  - **Launcher & UX:** dark-mode GUI Save & Checkpoint Manager (`manage_saves_gui.py`), PS5 DualSense controls (Adaptive Triggers `off`/`weak`/`medium`/`strong` without disabling haptics/touchpad/lightbar), High CPU Priority toggle (gameplay only), button double-click debounce, and zero-spawn NVML + PDH 5-second hardware telemetry (`logs\sessions\*-hw.csv`).
- **CPU:** Lock-free `TRACK_TLS` (512) / `SHADOW_TLS` (64) in `subrender.rs`, `HostList::stated_many`, `HostList::keep_pair`, and read-first TTAS in `pipeline::bound()`.
- **GPU / Visuals / VRAM:** GPU settle before rebuild allocations ([PR #2785](https://github.com/larpcity/larp/pull/2785)), NVIDIA black/flickering mesh fix ([Issue #433](https://github.com/larpcity/larp/issues/433) / [PR #2811](https://github.com/larpcity/larp/pull/2811)), wave32 tiled shadow fixes ([PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586)), DLSS/NIS sanitization ([PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416), [PR #1558](https://github.com/larpcity/larp/pull/1558)), guaranteed pipeline cache save ([PR #2514](https://github.com/larpcity/larp/pull/2514)), and stability fixes ([PR #709](https://github.com/larpcity/larp/pull/709), [PR #2288](https://github.com/larpcity/larp/pull/2288)).
- **NVIDIA 4 GB Cache Cap ([Issue #2512](https://github.com/larpcity/larp/issues/2512)):** NvAPI `0x00AC8497` check + 1-click `nv-profile --mb 2048 --cache-unlimited` (`Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`).
- **Reverted / Opt-in after real testing:**
  - [PR #2650](https://github.com/larpcity/larp/pull/2650) was **reverted** because dividing `DLSSG.MvecScaleX/Y` broke native NGX pixel-space motion vectors (causing edge warping).
  - Experimental env toggles (`LARP_FRAME_STATS`, `LARP_TIMER_RES_500US`, `LARP_SHORT_SLEEP_US` from [PR #2813](https://github.com/larpcity/larp/pull/2813), `LARP_ASYNC_PIPELINES` from [PR #2673](https://github.com/larpcity/larp/pull/2673), `LARP_OPT_SHADOW_CACHE`, `LARP_COPY_MEMO`, `LARP_TEXTURE_AT_CACHE`, `LARP_DESCRIPTOR_STRIPES`) are **OFF by default** in `bin\launch.ps1` (kept commented for isolated A/B tests) because enabling them together caused SMT/L2 contention (`-9.4%` to `-30%` FPS on 8C/16T).

</details>

<details>
<summary><strong>2. Advanced CLI Precompiler & Compatibility with Stock Official LARP (v1.2.4)</strong></summary>

### Why Offline 10-Phase Precompilation Matters
Reverse-engineering `shaders.rpf` (`tools/pso-precompiler/inspect_rpf9_pso.py`) extracts `25,893` `SGD5` DXBC containers and maps **`25,450 / 25,471` (`99.92%`)** of Rockstar's `PS09` console graphics PSOs back to exact shader pairs offline, plus canonicalizes D3D12 struct padding (`13.6% → 81.8%` Mesh+Pixel recall, `100%` Mesh-only).

### CLI Commands (`tools/pso-precompiler/`)
- **Full 10 phases + warm-manifest seal:** `python run_v123_compiler.py series-x --exe bin\larp.exe --batch-size auto`
- **Verify / Repair:** `--verify` (fast header scan), `--verify-hash` (full BLAKE3 check), `--repair` (deletes corrupt entries and rebuilds missing only).
- **Controls:** `--batch-size <auto|4096|8192|16384|32768|65536|max>`, `--preview`, `--rebuild`, `--reset-progress`, `--wipe-cache`, `--unseen-only`, `--no-ui`.

### Stock Official LARP (`v1.2.4`) Compatibility
- **`run_v123_compiler.py`, `Larp-Launcher.cmd`, and `Manage-Saves.cmd` work 100% with stock `v1.2.4`** (using upstream `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` and auto-reading `bin\launch.ps1`).
- On stock `v1.2.4`, set *Shader Cache Size = Unlimited* manually in NVIDIA Control Panel (since stock lacks `--cache-unlimited`).
- **Never mix `.blob` caches between stock `v1.2.4` and `v1.2.4.2`**: shader translation fixes ([PR #2811](https://github.com/larpcity/larp/pull/2811), [PR #2549](https://github.com/larpcity/larp/pull/2549), [PR #2586](https://github.com/larpcity/larp/pull/2586)) produce different DXIL/blob hashes and Windows keys `%LOCALAPPDATA%\D3DSCache\` per `.exe` path.

</details>

<details>
<summary><strong>3. Benchmarks, Per-Version FPS/Stability & "Is It CPU-Bound?"</strong></summary>

### Deterministic Benchmarks (`v1.2.4.2`, Ryzen 7 5700X + RTX 5070 Ti 16 GB, `0` dropped PSOs / `0` errors)
| Run | Setup | Base FPS (Displayed) | Med / p95 / p99 / Max (ms) | CPU `prep` | GPU % | VRAM | Finding |
|---|---|---:|---|---:|---:|---:|---|
| `C1` | SX `1440p` `DLSS Quality` `FG Off` (512 MiB Heap) | **29.47** | `31.8 / 42.3 / 51.8 / 282.1` | 6.28 ms | 66% | 8.3 GB | Baseline |
| `D1` | SX `1440p` `DLSS Quality` `FG Off` (**2048 MiB Heap**) | **29.47** | **`32.4 / 40.0 / 43.6 / 205.6`** | 6.37 ms | 67% | 8.2 GB | **2048 MiB Heap cut p99 by `-15.8%` & max spike by `-27.1%`** |
| `C3` | SX + `LARP_KEEP_GRAPHICS_PIPELINES=1` | 25.03 | `38.2 / 50.1 / 56.4 / 284.2` | 7.22 ms | 56% | 8.3 GB | **`-15%` regression & 2× slower boot on 8C/16T** |
| `C5` | SX + RT Low (`bvh=low`, `rt_*=low/off`) | 27.65 | `34.7 / 44.5 / 48.1 / 202.5` | 6.53 ms | 62% | 8.2 GB | No FPS gain (CPU-bound), worse visuals |
| `C6` | SX + 4 opt-in TLS/cache toggles ON | 26.70 | `36.1 / 45.9 / 49.6 / 323.0` | 6.53 ms | 61% | 8.3 GB | **`-9.4%` regression on 8C/16T** |
| `C7` | **Series S** `1440p` `DLSS Quality` `FG Off` | 28.37 | `34.1 / 42.6 / 45.3 / 188.5` | 6.10 ms | 60% | 7.5 GB | Clean, ~840 MB less VRAM |
| `C8` | SX `1440p` `Ultra Quality` + Preset `K` + `MFG 3x` | 26.83 (~80.5) | `35.9 / 45.6 / 48.5 / 358.9` | 6.48 ms | 67% | 9.0 GB | **DO NOT USE: blocky water/glass reflections ([Issue #1811](https://github.com/larpcity/larp/issues/1811))** |
| `FINAL` | SX `1440p` `DLSS Quality` `M` + `MFG 3x` + `Reflex Boost` | **25.42 (~76.3)** | `40.2 / 46.6 / 49.0 / 180.7` | 6.77 ms | 68% | 8.8 GB | **Best universal SX+SS config (100% clean)** |
| `D3` | SX **4K** `DLSS Performance` `M` + `MFG 3x` + `Reflex Boost` | **26.88 (~80.6)** | `35.9 / 45.9 / 48.3 / 223.6` | 6.87 ms | 76% | 9.6 GB | **Best SX 4K→1440p supersampling (100% clean)** |

### Version Evolution Summary (`17+` Logged Sessions)
| Version | Stability | Highlights |
|---|---|---|
| **`v1.1.12` / `v1.2.0`** | `29` / `8` crash lines | Early organic catalogs (`19,064` shaders / `88,744` PSOs); `1,175 s` cold compile without warm manifest. |
| **`v1.2.3` / `v1.2.3.1`** | `100%` `.blob` hit (`564/564`), 1 crash in 5h run | First 7-phase offline precompiler (`160,496` `.blob`s); exposed NVIDIA 4 GB cache eviction stalls (`1.6–3.3 s`). |
| **`v1.2.4.1`** | `0` crashes, `0` dropped PSOs | 10-phase precompiler (`231,500+` `.blob`s, `warm-manifest` `94.5k`); initial 10-flag `launch.ps1` regressed `8k–13k` draws to `< 20 FPS`. |
| **`v1.2.4.2`** | `0` crashes, `0` warns, `0` dropped PSOs | Clean `launch.ps1` (`10–17%` faster CPU `prep` than `1.2.3.1`), reverted [PR #2650](https://github.com/larpcity/larp/pull/2650) FG warping, `-1.5 GB` VRAM, PS09/multi-scope/`observed_le`/`blake3` fixes. |
| **`v1.2.4.3` (Current)** | **`0` crashes, `0` warns, `0` dropped PSOs** | 8 upstream CPU commits (`+11.5%` FPS & `-31.7%` CPU `prep` in heavy `10k+` draw scenes on SX), Series S `stream_budget` raise support, GUI Save Manager, DualSense controls, High Priority, and NVML HW telemetry. |

### FAQ: "Is It CPU-Bound?" (Why Are Both CPU % and GPU % Below 100%?)
**Yes — critical-path CPU-bound (2–4 main threads), not all-core CPU-bound.**
- On an 8C/16T CPU, 2–4 pinned threads (game tick + D3D12 command recording/`ExecuteCommandLists`) read only ~25–45% total CPU while leaving the RTX 5070 Ti waiting at ~60–68%.
- Proof: lowering RT (`C5`) gave zero FPS gain; saturating SMT (`C3`/`C6`) immediately dropped GPU utilization and FPS.

</details>

<details>
<summary><strong>4. Credits, Indirect Contributors & Referenced Upstream PRs / Issues</strong></summary>

This personal build builds directly on **[`larpcity/larp`](https://github.com/larpcity/larp)** maintainers and community contributors:

- **Issues:** [larpcity/larp#433](https://github.com/larpcity/larp/issues/433) (NVIDIA stale user-data), [larpcity/larp#1811](https://github.com/larpcity/larp/issues/1811) (>2/3 render scale reflection artifacts), [larpcity/larp#2512](https://github.com/larpcity/larp/issues/2512) (NVIDIA 4 GB global shader cache cap).
- **Pull Requests:** [larpcity/larp#709](https://github.com/larpcity/larp/pull/709), [larpcity/larp#1230](https://github.com/larpcity/larp/pull/1230), [larpcity/larp#1416](https://github.com/larpcity/larp/pull/1416), [larpcity/larp#1448](https://github.com/larpcity/larp/pull/1448), [larpcity/larp#1557](https://github.com/larpcity/larp/pull/1557), [larpcity/larp#1558](https://github.com/larpcity/larp/pull/1558), [larpcity/larp#1716](https://github.com/larpcity/larp/pull/1716), [larpcity/larp#1717](https://github.com/larpcity/larp/pull/1717), [larpcity/larp#1760](https://github.com/larpcity/larp/pull/1760), [larpcity/larp#1937](https://github.com/larpcity/larp/pull/1937), [larpcity/larp#2007](https://github.com/larpcity/larp/pull/2007), [larpcity/larp#2014](https://github.com/larpcity/larp/pull/2014), [larpcity/larp#2023](https://github.com/larpcity/larp/pull/2023), [larpcity/larp#2111](https://github.com/larpcity/larp/pull/2111), [larpcity/larp#2226](https://github.com/larpcity/larp/pull/2226), [larpcity/larp#2233](https://github.com/larpcity/larp/pull/2233), [larpcity/larp#2288](https://github.com/larpcity/larp/pull/2288), [larpcity/larp#2338](https://github.com/larpcity/larp/pull/2338), [larpcity/larp#2514](https://github.com/larpcity/larp/pull/2514), [larpcity/larp#2537](https://github.com/larpcity/larp/pull/2537), [larpcity/larp#2549](https://github.com/larpcity/larp/pull/2549), [larpcity/larp#2586](https://github.com/larpcity/larp/pull/2586), [larpcity/larp#2650](https://github.com/larpcity/larp/pull/2650) *(tested & reverted)*, [larpcity/larp#2673](https://github.com/larpcity/larp/pull/2673), [larpcity/larp#2785](https://github.com/larpcity/larp/pull/2785), [larpcity/larp#2811](https://github.com/larpcity/larp/pull/2811), [larpcity/larp#2813](https://github.com/larpcity/larp/pull/2813).

</details>
