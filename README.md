# larp — Fork Pessoal & Pré-Compilador de Shaders / PSOs (`my-precompiler`)

> [!IMPORTANT]
> **Versão modificada para uso pessoal — sem garantia de suporte para outros setups.**
>
> Este repositório é um fork pessoal de [`larpcity/larp`](https://github.com/larpcity/larp) otimizado especificamente para o meu ambiente (**AMD Ryzen 7 5700X • NVIDIA GeForce RTX 5070 Ti 16 GB Blackwell driver `621.47` • 64 GB RAM • Windows 11**). Ele **não** garante compatibilidade ou suporte para outras GPUs (como AMD Radeon, séries RTX 20/30/40 ou Linux/Proton).
>
> 📄 **Procurando a documentação original inalterada do upstream?** Veja **[`readme-main.md`](readme-main.md)**.

**Este repositório não contém arquivos, código ou assets do jogo.** Você precisa fornecer sua própria cópia legalmente obtida.

---

## Visão do Projeto

Hoje esta branch reúne dois pilares:
1. **Suíte de pré-compilação offline (`tools/pso-precompiler/`):** ferramentas baseadas em evidências reais de execução para descobrir, prever e pré-compilar shaders, pipelines (`VICPSOS1` / `VICBLOB1`) e variantes `quad_mask` fora da sessão de gameplay.
2. **Build pessoal otimizado (`v1.2.3.1-unofficial`):** código baseado em `larpcity/larp` (`upstream/main` @ `ecbd66eb`) com correções pontuais de sombras, DLSS, gerenciamento de VRAM e compatibilidade de build, **mantendo 100% da identidade do cache de shaders `v1.2.3` intacta**.

**Direção futura:** o objetivo principal deste fork é evoluir cada vez mais como um **pré-compilador e acelerador de cache de shaders/PSOs para o LARP oficial**, coletando dados empíricos, padrões de estados gráficos (`GraphicsState`) e otimizações de compilação/residency — e submetendo descobertas relevantes de volta ao projeto upstream via Pull Request.

---

## Setup de Referência & Ambiente Alvo

| Componente | Especificação Testada |
|---|---|
| **CPU** | AMD Ryzen 7 5700X (8 núcleos / 16 threads) |
| **GPU / VRAM** | NVIDIA GeForce RTX 5070 Ti (16 GB GDDR7, arquitetura Blackwell) |
| **Driver NVIDIA** | `32.0.16.2147` (**621.47**) |
| **RAM** | 64 GB DDR4 |
| **Perfil Console / Saída** | Xbox Series X (`series-x.cmd`), `2560x1440`, `DLSS Quality` (`0.667` -> `1712x960` interno) |
| **SO & Toolchain** | Windows 11 • Rust `1.99.1` (`x86_64-pc-windows-gnu`, WinLibs GCC + MinGW `.def` exports) |

---

## Dados Empíricos de Shaders, Pipelines & `quad_mask`

Os números abaixo foram extraídos diretamente de capturas reais de gameplay (`v1.1.12` -> `v1.2.0` -> `v1.2.3`) e da análise do catálogo binário (`VICPSHD1` / `VICPSOS1` / `shaders.rpf`):

### 1. Inventário do Catálogo & `shaders.rpf` (`SGD5`)
- **Shaders observados em execuções (`v1.1.12` + `v1.2.0`):** `19.064`
- **Shaders adicionais extraídos de `shaders.rpf` (`SGD5`):** `6.829` (com `195` shaders de geometria ignorados na predição) -> **`25.893` shaders únicos mesclados** (`29.983` arquivos DXIL gerados no cache considerando variantes por estado/quad).
- **Pipelines reais observados (`created-pipelines.bin`):** `88.752` (`88.744` da base inicial + `8` capturados em runtime).
- **Pipelines `drawn-pipelines.txt` (usados em draws reais):** `3.486`.
- **Chaves `quad_mask` observadas:** `475` chaves distribuídas em apenas **`25` estados gráficos canônicos**.

### 2. Fragmentação por Padding de Structs D3D12 em `created-pipelines.bin`
Na serialização bruta em `Record::subobject()` (`crates/larp-gpu/src/pipeline/created.rs`), bytes de padding não inicializados de structs D3D12 eram gravados diretamente no disco:
- `D3D12_DEPTH_STENCIL_DESC1`: **2 bytes** de padding em `[18..20]` (entre `StencilWriteMask: u8` e `FrontFace`) e trailing padding opcional em `[56..60]`.
- `D3D12_RENDER_TARGET_BLEND_DESC`: **3 bytes** de padding em `[37..40]` (após `RenderTargetWriteMask: u8`).

Embora `GraphicsState::read()` ignore esses bytes ao criar o PSO, gravar bytes aleatórios fragmentava estados idênticos em chaves binárias diferentes:
- **Normalizando os bytes de padding** em [`predict_pipelines_v123.py`](tools/pso-precompiler/predict_pipelines_v123.py), o recall de predição de transições de estado em PSOs `Mesh+Pixel (1, 7)` saltou de **3/22 (13,6%) para 18/22 (81,8%)** e atingiu **15/15 (100%)** em PSOs `Mesh-only (7,)`.

### 3. Padrões de Stutter em `quad_mask`
- Em capturas reais de gameplay, **>95% dos engasgos multi-segundo (`1,6 s – 3,6 s`)** vieram de variantes `quad_mask` em cache miss (`quad=true, cache=miss`).
- De `107` novas chaves `quad_mask` observadas durante o jogo, **106/107 (99,1%)** pertenciam a exatamente os mesmos **`25` estados canônicos** já vistos em `quad-pipelines.txt`.
- O pré-compilador cruza esses 25 estados com os shaders observados (`7.811` variantes em shaders observados + `17.034` variantes em pipelines previstos) **sem** explodir combinações com passes irrelevantes.

### 4. Preservação de Identidade do Cache (`v1.2.3` <-> `v1.2.3.1`)
- O cache de shaders ([`crates/larp-gpu/src/shader_cache.rs`](crates/larp-gpu/src/shader_cache.rs)) calcula a identidade do tradutor sobre [`larp_shader::sources()`](crates/larp-shader/src/lib.rs#L48-L89) + `shader_cache.rs`.
- Tabelas por hash como [`crates/larp-shader/src/emit/by_hash/whole.rs`](crates/larp-shader/src/emit/by_hash/whole.rs) ficam **fora** de `sources()`, sendo incluídas apenas na chave individual dos hashes afetados.
- **Resultado prático:** é possível aplicar correções de regras em shaders específicos (como os 3 shaders `Alpha` do PR `#2549`) mantendo **100% dos ~12,45 GiB** do cache anterior válidos e evitando rebuild global.

---

## Benchmarks

### Pré-Compilação Offline em 7 Fases (`v1.2.3` no Ryzen 7 5700X + RTX 5070 Ti 621.47)

Dados medidos diretamente de `pattern-evidence/batches.jsonl` e `progress.json` na compilação completa sobre o catálogo real + predições:

| Fase | Descrição | Itens | Tempo | +Blobs | Blobs Totais | DXIL Acumulados |
|---|---|---:|---:|---:|---:|---:|
| 1. `base_observed` | Base real (`1.1.12` + `1.2.0`) + `quad` observados | 88.744 | 2.143 s (`35m 43s`) | +76.218 | 77.018 | 19.367 |
| 2. `quad_observed` | Variantes `quad_mask` em estados observados | 7.811 | 625 s (`10m 25s`) | +6.588 | 83.606 | 22.771 |
| 3. `pred_mesh_only` | Pipelines `Mesh-only` previstos por padrões | 6.411 | 19 s | +2.272 | 85.878 | 22.771 |
| 4. `pred_mesh_pixel` | Pipelines `Mesh+Pixel` previstos por padrões | 62.088 | 231 s (`3m 51s`) | +47.101 | 132.979 | 22.771 |
| 5. `pred_vertex_pixel` | Pipelines `Vertex+Pixel` previstos por padrões | 11.003 | 40 s | +10.778 | 143.757 | 22.771 |
| 6. `pred_quad_variants` | Variantes `quad_mask` para pipelines previstos | 17.034 | 221 s (`3m 41s`) | +15.256 | 159.013 | 23.355 |
| 7. `extra_rpf9_shaders` | Shaders extras do `shaders.rpf` (`SGD5`) | 6.634 | 291 s (`4m 51s`) | +1.483 | **160.496** | **29.983** |
| **Total** | **Todas as 7 fases concluídas** | **199.725** | **3.570 s (`59m 30s`)** | **+159.696** | **160.496** *(11,20 GiB)* | **29.983** *(1,25 GiB)* |

- **Tamanho final do cache em disco:** `~12,45 GiB` (`cache\pipelines` = `11,20 GiB` em `160.496` arquivos `VICBLOB1`; `cache\shaders` = `1,25 GiB` em `29.983` arquivos DXIL).
- **Higiene do catálogo:** `created-pipelines.bin` preservado em **`88.752`** registros reais (as predições gravam blobs no cache de driver sem poluir o `created-pipelines.bin` usado no carregamento normal).

### Achados de Performance & VRAM em Gameplay (`RTX 5070 Ti 16 GB`)

| Cenário / Configuração | Sintoma / Medição Observada | Causa Raiz & Mitigação Aplicada |
|---|---|---|
| `3840x2160` + `upscaler_mode = native` + `LARP_KEPT_MIPS_MB = 2048` + SSD USB (`G:`) | `18 (55) fps`, **VRAM `13,8 / 14,6 GB`** (`objetos de textura = 4,3 GB`), **`1,8 GB` compartilhado**, corrupção na metade inferior | 4K + DLAA nativo (> `2/3`, Issue `#1811`) + teto artificial de 2 GB para mips retidos (4× acima do teto nativo `128..512 MiB` em `mips.rs`) + SSD externo USB |
| **`2560x1440` + `upscaler_mode = quality` (`0.667`) + teto nativo de mips + `LARP_DSTORAGE_STAGING_MB = 128` + SSD NVMe (`D:`)** | *(Base recomendada / em validação na `v1.2.3.1`)* | Elimina estouro de render targets (> `2/3`), libera ~1,5 GB de VRAM de mips retidos, adiciona residency WDDM (`#1450`) e elimina quedas USB |

*(Novas medições comparativas capturadas em `logs\sessions\` serão adicionadas aqui conforme os testes na `v1.2.3.1`.)*

---

## Como Agilizar a Compilação e Otimizar o Cache

### 1. Usando o Pré-Compilador Offline (`tools/pso-precompiler/`)
Documentação técnica detalhada das ferramentas em [`tools/pso-precompiler/README.md`](tools/pso-precompiler/README.md):
- **`predict_pipelines_v123.py`**: mescla catálogos `VICPSHD1` / `VICPSOS1` e `shaders.rpf` (`SGD5`), normaliza paddings D3D12, valida paridade `key_of()` 100% com o Rust e gera o plano em 7 fases.
- **`run_v123_compiler.py`**: executa lotes resumíveis com checkpoint (`checkpoint.json`), `LARP_PRELOAD=1` e verificação BLAKE3 dos blobs gravados.
- **`show_v123_progress.py`**: monitor ao vivo em Tkinter lendo `progress.json` e `batch.stderr.log`.

### 2. Variáveis de Ambiente Recomendadas (`launch.ps1`)
- `LARP_PIPELINE_BLOBS=1` — reutiliza blobs compilados do driver (`VICBLOB1`) entre execuções.
- `LARP_KEEP_DRAWN_PIPELINES=1` — mantém residentes os pipelines efetivamente desenhados (`drawn-pipelines.txt`).
- `LARP_DSTORAGE_STAGING_MB=128` — evita picos desnecessários de staging I/O de DirectStorage.
- `LARP_DLSS_CROP_PADDING=1` — recorta linhas de padding da grade de 16 px fora do aspect ratio antes do DLSS/FG (`PR #2111`).
- Evitar sobrescrever `LARP_KEPT_MIPS_MB` com valores altos (ex.: `2048`): o padrão nativo do LARP já escala conforme a VRAM disponível (`128..512 MiB`).
- Testes A/B opcionais para reflexos/SSR e DLSS:
  - `LARP_DLSS_BIAS_MASK=1` — ativa envio da máscara reativa `0xD8` como `DLSS.Input.Bias.Current.Color.Mask` (`PR #1558`; desligado por padrão para evitar shimmer no Preset M).
  - `LARP_DLSS_PRESET=K` — alterna o preset Transformer do DLSS.
  - `LARP_QUAD_PREWARM=1` / `LARP_KEEP_WORLD_LOAD=1` — opções experimentais herdadas de `upstream/main`.

---

## Releases & Pontos de Partida

Usamos tags/releases no fork apenas para congelar **pontos de partida reproduzíveis**:

### `v1.2.3.1-unofficial` (Ponto de partida atual)
- **Base:** `upstream/main` (`ecbd66eb`, 75 commits após `v1.2.3`), restaurando os fontes de `larp_shader::sources()` para `v1.2.3` (evita invalidar o cache de `12,45 GiB`) e revertendo `mimalloc` (`feb3edc1`) para compilação offline limpa em MinGW GNU.
- **Melhorias de memória, I/O e cache incluídas:**
  - Prioridades WDDM de residência de VRAM em camadas (`#1450`, `residency.rs`).
  - Notificação correta de leituras mip descartadas no DirectStorage (`#2231`).
  - Warm manifest de pipelines, catálogo indexado, cache de root signatures e teto de blobs em memória (`#2007`, `#2074`).
  - Cópias pequenas em heaps compartilhados (`#1717`), fast-paths lock-free (`#1537`, `#1526`, `#1602`), correção de travamento ao fechar `F10` (`#1254`).
- **Correções visuais & DLSS/FG portadas de PRs abertos:**
  - **`PR #2549`:** `Rule::LanePairs` para os 3 shaders de sombra transparente em tiles (`ab5455fc6abb804f`, `31d703207b51549a`, `1d44a723bdebbf27`) — corrige escadinha 16×16 em hosts 32-lane NVIDIA.
  - **`PR #2111`:** recorte de padding da grade no DLSS/FG (`LARP_DLSS_CROP_PADDING=1`).
  - **`PR #1416`:** sanitização de `NaN`/`±Inf` e HDR linear no DLSS e NIS.
  - **`PR #1558`:** suporte opt-in à máscara reativa `0xD8` (`LARP_DLSS_BIAS_MASK=1`).
  - **`PR #2014`:** estabilidade de Streamline DLSS-G/MFG sob `WARN_OUT_OF_VRAM`, reset pós-stall e auto-rearm.
  - **Diagnóstico Issue `#1811`:** aviso único quando escala de render ultrapassa `2/3` (`upscaler_mode` acima de `quality`).
- **Toolchain GNU (`x86_64-pc-windows-gnu`):** exportação PE `DATA` de `D3D12SDKVersion` e `D3D12SDKPath` via `.def` em [`apps/larp/build.rs`](apps/larp/build.rs) e link de `-luuid` em [`crates/larp-gpu/build.rs`](crates/larp-gpu/build.rs).
- **SHA-256 (`larp.exe` `--release` local):** `766C7E06C8A86186DF588814AD17387C629347C1B8235B13D0DF23D813BA0F80`
