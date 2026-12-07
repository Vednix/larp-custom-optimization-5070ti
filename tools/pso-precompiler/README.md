# Offline PSO & `quad_mask` Precompiler + Empirical Stutter Findings (`v1.2.3`)

## Empirical Findings from Gameplay Captures (`v1.1.12` -> `v1.2.3`)

1. **D3D12 Struct Padding Fragmentation in `created-pipelines.bin` (`Record::subobject`):**
   - `D3D12_DEPTH_STENCIL_DESC1` contains 2 bytes of uninitialized padding at offset `18..20` (between `StencilWriteMask: u8` and `FrontFace`) and optional trailing padding at `56..60`.
   - `D3D12_RENDER_TARGET_BLEND_DESC` contains 3 bytes of uninitialized padding at offset `37..40` (after `RenderTargetWriteMask: u8`).
   - `GraphicsState::read()` ignores those bytes, yet `created::Record::subobject()` writes raw struct bytes into `created-pipelines.bin`, fragmenting identical graphics states into distinct raw byte patterns.
   - **Impact:** Canonicalizing padding bytes raised state-transition prediction recall on unseen gameplay Mesh+Pixel `(1, 7)` PSOs from **3/22 (13.6%)** to **18/22 (81.8%)** and achieved **15/15 (100%)** on Mesh-only `(7,)` PSOs.

2. **`quad_mask` Variant Stutters Are Predictable by Render-Pass Canonical State:**
   - In gameplay captures, >95% of multi-second stalls (`1.6s - 3.6s`) came from uncached `quad_mask` variants (`quad=true, cache=miss`).
   - Across 107 newly observed gameplay `quad_mask` keys, **106/107 (99.1%)** shared one of **25 canonical graphics states** already seen in `quad-pipelines.txt`, matching **7,811** observed pipelines without touching unrelated render passes.
   - Note: `v1.2.3` (`#1640`) prevents frame-blocking waits for non-lasting `quad_mask` variants by falling back to the base pipeline while workers compile in the background; pre-warming these 25 canonical states eliminates even the temporary fallback frames and background CPU/driver spikes.

3. **Potential Upstream Rust PR Improvements (`larpcity/larp`):**
   - `crates/larp-gpu/src/pipeline/created.rs`: Zero padding bytes in `Record::subobject()` for `BLEND` (`8`), `RASTERIZER` (`10`), `DEPTH_STENCIL` (`11`), and `DEPTH_STENCIL1` (`21`) so serialized `VICPSOS1` records stay deterministic across runs.
   - `crates/larp-gpu/src/pipeline/make.rs`: Optional `LARP_PRELOAD_QUAD_STATES=1` mode in `listed()` that also pre-warms `Pending::quad_of` for catalogued pipelines sharing a `GraphicsState::describe()` with any key in `quad-pipelines.txt`.

4. **Offline `PS09` & `SGD5` `fx_hash`/`OSG1`↔`ISG1` Discovery (Phases 8–10):**
   - `PS09` binding metadata embeds the 16-byte `DXBC HASH` part, matching **25,450 / 25,471 (99.92%)** graphics records back to `SGD5` shaders (`531` unseen `Mesh+Pixel` + `31` unseen `Vertex+Pixel` pairs -> **3,280** PSOs in Phase 8).
   - Unseen `Mesh-only` shaders matching observed technique-family states generate **3,804** PSOs (Phase 9).
   - Pairing unseen `SGD5` shaders within the same `fx_hash` (`_<8hex>_Wrapped`) via exact `(prod_fn, ps_fn, OSG1, ISG1, SV_TARGET)` gameplay templates adds **20,000** top-support PSOs (Phase 10).

## Included Offline Tools

- `predict_pipelines_v123.py`: Merges `VICPSHD1`/`VICPSOS1` catalogs and `shaders.rpf` (`PS09` + `SGD5`), normalizes D3D12 padding, validates exact Rust `key_of()` parity against `quad-pipelines.txt`, and builds 10 prioritized compilation batches.
- `run_v123_compiler.py`: Resumable batch orchestrator (`--unseen-only` for Phases 8–10, `--phases`, `--exe`) using `larp.exe` with `LARP_PRELOAD=1` and BLAKE3 `VICBLOB1` verification.
- `inspect_rpf9_pso.py`: `PS09` and `SGD5` scanner/decoder for `shaders.rpf`.
- `show_v123_progress.py`: Live Tkinter progress monitor reading `progress.json` and `batch.stderr.log`.
