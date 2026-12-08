# LARP — Edição Pessoal Otimizada (`v1.2.4.2`) + Pré-Compilador Offline (10 Fases) + Launcher & Gerenciador de Saves

**[English](README.md)** · **Português (BR)** · **[README Original do LARP v1.2.4 (Inalterado)](readme.larp.md)**

> [!IMPORTANT]
> **Aviso de Versão Modificada e Sem Suporte Externo**
> Esta branch contém uma **versão modificada e otimizada para meu uso pessoal** (launcher unificado, pré-compilador offline de 10 fases, patches selecionados de estabilidade/CPU, correção de cache NVIDIA e gerenciador de saves/configs).
> - **Hardware-alvo:** AMD Ryzen 7 5700X (8C/16T), NVIDIA GeForce RTX 5070 Ti 16 GB (Blackwell), 64 GB RAM, Windows 11.
> - **Não há garantia de suporte** para outros setups, GPUs AMD ou configurações diferentes.
> - **Documentação oficial do LARP `v1.2.4` inalterada:** leia **[readme.larp.md](readme.larp.md)**.

---

## Sumário

1. [Guia de Instalação & Início Rápido (`Larp-Launcher.cmd`)](#1-guia-de-instalação--início-rápido-larp-launchercmd)
2. [Por que este fork existe (Descobertas Técnicas)](#2-por-que-este-fork-existe-descobertas-técnicas)
3. [Novidades da `v1.2.4` + Otimizações de CPU, Memória e GPU na `v1.2.4.2`](#3-novidades-da-v124--otimizações-de-cpu-memória-e-gpu-na-v1242)
4. [Guia Avançado (CLI) — Pré-Compilador Offline (10 Fases)](#4-guia-avançado-cli--pré-compilador-offline-10-fases)
5. [Corrigindo o Limite de 4 GB do Driver NVIDIA](#5-corrigindo-o-limite-de-4-gb-do-driver-nvidia)
6. [Gerenciador de Saves e Configurações (`Manage-Saves.cmd`)](#6-gerenciador-de-saves-e-configurações-manage-savescmd)
7. [Benchmarks, Comparativo de FPS/Estabilidade e "Ele está CPU-Bound?"](#7-benchmarks-comparativo-de-fpsestabilidade-e-ele-está-cpu-bound)
8. [Créditos, Contribuidores Indiretos & PRs / Issues de Referência](#8-créditos-contribuidores-indiretos--prs--issues-de-referência)

---

## 1. Guia de Instalação & Início Rápido (`Larp-Launcher.cmd`)

### Pré-requisitos
- **Windows 10 / 11 (64 bits)** com GPU D3D12 compatível com *Mesh Shaders* e *Barycentrics*.
- **Python 3.10+ (64 bits / Windows x64 recomendado)** instalado via [python.org](https://www.python.org/downloads/windows/) — marque **"Add python.exe to PATH"** durante a instalação. *(Nossas otimizações de leitura limitada do PS09 e pickle em streaming também economizam ~500+ MiB de RAM e protegem instalações 32 bits; o `Larp-Launcher.cmd` prioriza automaticamente Python 64 bits.)*
- Sua pasta do jogo (dump Xbox) contendo **`game_scarlett_master.exe`** e **`shaders.rpf`**.

### Passo a Passo de Instalação
1. **Baixe e extraia:** Baixe o arquivo `.zip` na aba *Releases* e extraia em uma pasta própria (ex.: `D:\Games\Grand Theft Auto VI\larp-enhanced\1.2.4.2\`). Mantenha cada versão separada — esta edição mantém `cache\` e `data\` **100% isolados** na própria pasta.
2. **Abra o Launcher gráfico:** Dê dois cliques em **`Larp-Launcher.cmd`** na pasta raiz.
   - Ele **detecta automaticamente o idioma do Windows** (`Português (BR)`, `English`, `Español`, expansível via `locales\*.json` com fallback em inglês) e traz tamanho de lote recomendado pela RAM, tooltips e botão **`? Ajuda / FAQ`**.
   - *(Alternativa via terminal/atalho:* execute `configure.cmd` uma vez e depois abra o jogo por `series-x.cmd` ou `series-s.cmd`.)
3. **Selecione a pasta do jogo (Passo 1 no Launcher):**
   - Clique em **"Selecionar pasta..."** e aponte para a pasta com `game_scarlett_master.exe` e `shaders.rpf` (salvo em `game-dir.txt`).
   - **SSD Externo / Windows To Go:** Se você mover o SSD entre PCs ou iniciar via Windows To Go (onde `G:\` ou `E:\` vira `C:\`), os scripts `bin\launch.ps1`, `run_v123_compiler.py` e `larp_launcher.py` **detectam automaticamente a nova letra da unidade** (ou as pastas pai `..\..`) e corrigem o `game-dir.txt` sozinhos.
4. **Checagens do Ambiente — Limite de 4 GB NVIDIA & `blake3` (Passo 2 no Launcher):**
   - **Usuários NVIDIA:** Se aparecer aviso do limite global de 4 GB ([Issue #2512](https://github.com/larpcity/larp/issues/2512)), clique em **"Corrigir Limite 4 GB + Heap (Admin)"** (ou execute `Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`).
   - **Python `blake3`:** Usado pelo pré-compilador para calcular IDs de shaders do LARP e validar a integridade dos `.blob`s (`VICBLOB1`). Clique em **"Instalar blake3 (pip)"** se estiver ausente.
5. **Pré-Compilação Offline de Shaders e PSOs (Passo 3 no Launcher):**
   - Deixe o **Tamanho do Lote** em **`Auto`** (`4k` ≤ 16 GB RAM, `16k` ≤ 32 GB, `32k` ≤ 48 GB, `64k` ≥ 64 GB) e clique em **"Pré-Compilar Tudo (10 Fases)"**.
   - Você pode **Pausar / Retomar**, **Recomeçar**, **Verificar Cache & Shaders** ou **Reparar Faltantes** a qualquer momento; ao fechar o Launcher, é possível continuar compilando em segundo plano.
6. **Jogar (Passo 4 no Launcher):**
   - Ajuste **Resolução** (`720p`–`4K` ou Ultrawide `21:9`/`32:9`, aplicada no próximo início), **Preset de Ray Tracing** (`RT Off / Mínimo`, `Otimizado`, `Padrão Console` ou `Ultra` — para **Series X** e **Series S**), **Upscaler**, **Frame Gen** e **FPS** (`30`/`40`/`60`), e clique em **Jogar — Xbox Series X** ou **Series S**.
   - **Aviso visual confirmado ([Issue #1811](https://github.com/larpcity/larp/issues/1811)):** evite **`upscaler_mode = ultra quality` em `2560x1440`** (`1968x1104`, escala `0,77 > 2/3`) — capturas DX12 isoladas confirmam blocos escuros pixelados em reflexos de água e vidro mesmo com `FG Off` e Preset `M`. Prefira **`1440p + DLSS Quality + MFG 3x + Reflex Boost`** (`~76 FPS`, 100% limpo em SX/SS) ou **`4K + DLSS Performance + MFG 3x + Reflex Boost`** (`~80,6 FPS` em SX com supersampling limpo). *(Em telas 60 Hz/Parsec, mantenha a resolução do jogo ≤ à do monitor ativo para preservar `tearing=true`.)*

### Solução de Problemas do `blake3` ("Rodei `pip install blake3` e continuou dando erro")
Se você já viu o erro `ModuleNotFoundError: No module named 'blake3.blake3'` mesmo após rodar `pip install blake3`, existem duas causas comuns — **ambas corrigidas nesta versão**:
1. **Binário `cp311` embutido sobrescrevendo Python 3.12+:** Scripts antigos colocavam `tools\blake3_deps` (compilado só para Python 3.11) no topo do `sys.path`, impedindo o Python 3.12/3.13/3.14 de carregar o `blake3` instalado via `pip`. Agora os scripts tentam o `site-packages` do sistema **primeiro** e só usam `tools\blake3_deps` como fallback.
2. **Mais de um Python instalado no Windows (`python` vs `py`):** Se o `pip install blake3` instalou no Python 3.12 mas o comando `python` do PATH abre o Python 3.11 (ou vice-versa), instale diretamente no interpretador ativo:
   ```bat
   python -m pip install --upgrade blake3
   ```
   Valide com `python -c "import sys; from blake3 import blake3; print(sys.version, blake3(b'ok').hexdigest()[:16])"`.

---

## 2. Por que este fork existe (Descobertas Técnicas)

### O limite de ~89 mil PSOs em logs reais
Mesmo após dezenas de horas jogando, os catálogos reais (`created-pipelines.bin`) acumulavam apenas ~89 mil *Pipeline State Objects* (PSOs) porque o motor só compila PSOs das áreas e materiais efetivamente renderizados pela câmera.

Analisando os arquivos nativos em `shaders.rpf` (`inspect_rpf9_pso.py`), descobrimos como revelar o restante offline:
- **`SGD5`**: `26.503` registros DXBC compactados em zlib (`25.889` hashes únicos; `25.893` no catálogo mesclado), com nomes `<função>_<8hex_fx_hash>_Wrapped` e partes `ISG1` / `OSG1` / `HASH`.
- **`PS09`**: `25.471` registros gráficos pré-compilados pela Rockstar. Os últimos bytes da tabela de metadados de binding (`meta[sz - 28 : sz - 12]`) batem bit-a-bit com **`HASH[4:20]` do DXBC**, permitindo parear **`25.450 / 25.471` (`99,92%`)** dos gráficos do Xbox de volta aos shaders `SGD5`.
- **Canonicalização de estado D3D12**: zerar bytes de padding não inicializados em `D3D12_DEPTH_STENCIL_DESC1` e `D3D12_BLEND_DESC` eleva o *recall* entre execuções de **13,6% → 81,8%** em Mesh+Pixel e **100%** em Mesh-only.

### O gargalo do cache global de 4 GB da NVIDIA ([Issue #2512](https://github.com/larpcity/larp/issues/2512)) e `D3DSCache` por `.exe`
1. **Limite padrão de 4 GiB (`0x00AC8497`):** no Windows, cada executável cria seu próprio `.dxcache` em `%LOCALAPPDATA%\D3DSCache\`. Por padrão, o driver NVIDIA limita o cache em disco a **4096 MB (4 GiB)**. Como os 85k–228k PSOs do LARP passam de 4 GB, entradas antigas são expulsas e o driver recompila pipelines de forma síncrona em jogo (`250 ms – 2.297 ms` mesmo carregando `.blob` do disco!).
2. **Solução dupla na `v1.2.4.2`:** compilação direta com o seu `bin\larp.exe` + destravamento em 1 clique via `Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd` (`larp.exe nv-profile --mb 2048 --cache-unlimited`).

---

## 3. Novidades da `v1.2.4` + Otimizações de CPU, Memória e GPU na `v1.2.4.2`

### Base `v1.2.4` (`00af3db5`) e `upstream/main` (`7c24b49b`)
- **`larp-shader` ([PR #2233](https://github.com/larpcity/larp/pull/2233))**: tradução **27% mais rápida** em wave32 (exige retradução única de shaders da `1.2.3` → `1.2.4`).
- **Warm Manifest ([PR #2007](https://github.com/larpcity/larp/pull/2007))**: `warm-manifest-v1.bin` pula PSOs com `.blob` válido em ~60 ms no startup.
- **CPU hot-paths ([PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), [PR #1230](https://github.com/larpcity/larp/pull/1230))**: `execute_own` sem alocações no `present`, elisão de barreira redundante de backbuffer, deduplicação de estados fixos de D3D12 e descarte de command lists vazias.
- **Memória / VRAM / Detile / XGameSave ([PR #2014](https://github.com/larpcity/larp/pull/2014), [PR #1716](https://github.com/larpcity/larp/pull/1716), [PR #1717](https://github.com/larpcity/larp/pull/1717), [PR #1760](https://github.com/larpcity/larp/pull/1760), [PR #2537](https://github.com/larpcity/larp/pull/2537))**: heaps compartilhados para cópias GPU pequenas, detile/tile alinhado à linha de cache, estabilidade VRAM, segurança de realocação de blocos grandes e recuperação de saves.

### O que foi otimizado em CPU, Memória e GPU na `v1.2.4.2`?
- **Otimizações de CPU sempre ativas (sem risco de regressão):**
  - Caches thread-local sem lock em `subrender.rs` (`TRACK_TLS` 512 slots / `SHADOW_TLS` 64 slots).
  - Registro de barriers em lote (`HostList::stated_many`), retenção combinada de PSO+root (`HostList::keep_pair`) e leitura TTAS antes de `swap` em `pipeline::bound()`.
  - Caminhos quentes do upstream ([PR #1230](https://github.com/larpcity/larp/pull/1230), [PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), [PR #2233](https://github.com/larpcity/larp/pull/2233)).
- **Otimizações de Memória e GPU sempre ativas:**
  - `GPU settle` antes de realocar recursos ao trocar upscaler/resolução ([PR #2785](https://github.com/larpcity/larp/pull/2785)), evitando picos de VRAM.
  - Correção de objetos pretos/piscando em NVIDIA ([Issue #433](https://github.com/larpcity/larp/issues/433) / [PR #2811](https://github.com/larpcity/larp/pull/2811)), sombras quadriculadas wave32 ([PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586)), sanitização de escalares/HDR no DLSS/NIS ([PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416)) e `LARP_DLSS_CROP_PADDING=1`. *(Obs.: o [PR #2650](https://github.com/larpcity/larp/pull/2650) foi revertido após testes reais mostrarem que dividir `DLSSG.MvecScaleX/Y` distorcia as bordas no DLSS-G nativo.)*
  - Checagem NvAPI do limite de 4 GB + `--cache-unlimited` ([Issue #2512](https://github.com/larpcity/larp/issues/2512)) e salvamento garantido do cache no F10 Restart/saída ([PR #2514](https://github.com/larpcity/larp/pull/2514)).
- **Flags experimentais A/B (agora DESLIGADAS por padrão em `bin\launch.ps1` após testes reais):**
  - `LARP_FRAME_STATS=1` (apenas profiling — ativa mutexes de `FENCES`/`SLEEPS`), `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` ([PR #2813](https://github.com/larpcity/larp/pull/2813)), `LARP_OPT_SHADOW_CACHE=1`, `LARP_COPY_MEMO=1`, `LARP_TEXTURE_AT_CACHE=1`, `LARP_DESCRIPTOR_STRIPES=1`, `LARP_ASYNC_PIPELINES=1` ([PR #2673](https://github.com/larpcity/larp/pull/2673)).
  - **Por que foram desligadas por padrão:** Testes reais no Ryzen 7 5700X (8C/16T) provaram que ligar as 10 flags juntas saturou os 8 núcleos físicos com contenção SMT (`70–79,7%` de CPU / `11–12,8` threads ativas) e estourava a cache L2 de 512 KB/núcleo em cenas de `8k–13k` draws, dobrando o tempo de `preparing` (`7,5–8,1 ms → 11,5–19,1 ms`) e derrubando cenas densas para `< 20 FPS`. Voltando o `bin\launch.ps1` para a base limpa da `v1.2.3.1`, mantemos todos os ganhos sem regressão e deixamos cada flag comentada para testes A/B isolados.

### Patches e PRs integrados na `v1.2.4.2`
| Área | Origem | O que faz |
|---|---|---|
| **Shaders NVIDIA ([Issue #433](https://github.com/larpcity/larp/issues/433))** | [PR #2811](https://github.com/larpcity/larp/pull/2811) | Evita objetos pretos/piscando em pipelines de mesh shader lendo user-data com índice dinâmico (`USER_ZERO`). |
| **Sombras quadriculadas wave32** | [PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586) | Coloca todas as **13** variantes sem HLSL (`CS_ShadowRenderTiled*`) em `Rule::LanePairs`. |
| **PSOs async pós-load** | [PR #2673](https://github.com/larpcity/larp/pull/2673) | Opcional (`LARP_ASYNC_PIPELINES=1`): compila graphics PSOs não-duradouros em background após carregar o mundo. |
| **Persistência de cache** | [PR #2514](https://github.com/larpcity/larp/pull/2514) | Salva `created-pipelines.bin` e `warm-manifest-v1.bin` também em F10 Restart, saída do jogo e fechamento do console. |
| **Timer & Sleep Windows (`500 µs`)** | [PR #2813](https://github.com/larpcity/larp/pull/2813) | Opcional (`LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250`): reduz oversleep de `Sleep(1)` (desligado por padrão para evitar contenção SMT em CPUs 8C/16T). |
| **CPU recording & locks** | Custom `v1.2.4.1` | Caches TLS sem lock em `subrender.rs` (`TRACK_TLS` 512 / `SHADOW_TLS` 64), `HostList::stated_many`, `HostList::keep_pair`, `pipeline::bound()` TTAS e flag opcional `LARP_OPT_SHADOW_CACHE=1`. |
| **DLSS / NIS / Frame Gen** | [PR #2785](https://github.com/larpcity/larp/pull/2785), [PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416), [PR #1558](https://github.com/larpcity/larp/pull/1558), [Issue #1811](https://github.com/larpcity/larp/issues/1811) | GPU settle antes de rebuild de upscaler, `LARP_DLSS_CROP_PADDING=1`, sanitização NaN/Inf/HDR, máscara reativa `0xD8` opcional e aviso `scale > 2/3`. |
| **Estabilidade & Crash Fixes** | [PR #709](https://github.com/larpcity/larp/pull/709), [PR #2288](https://github.com/larpcity/larp/pull/2288), [PR #2537](https://github.com/larpcity/larp/pull/2537) | Isolamento de lock no alocador de faixas, `wrapping_mul` em `clwb_loop` e ordem segura de realocação de blocos grandes. |
| **NVIDIA 4 GB & Telemetria** | [Issue #2512](https://github.com/larpcity/larp/issues/2512) + Custom | Check automático + `--cache-unlimited` no `nv-profile` (`0x00AC8497`); `LARP_FRAME_STATS=1` opcional registra `% CPU` via `GetProcessTimes` e waits/sleeps. |
| **Build GNU offline** | Custom `v1.2.4.1` | Exports `.def` de Agility SDK em GNU (`apps/larp/build.rs`), link `-luuid` (`crates/larp-gpu/build.rs`) e build sem dependência externa `mimalloc`. |

---

## 4. Guia Avançado (CLI) — Pré-Compilador Offline (10 Fases)

Os scripts estão em [`tools/pso-precompiler/`](tools/pso-precompiler/).

### Estrutura das 10 Fases (`228.467` PSOs na `1.2.4.1`)
| Fase | ID | Origem | Quantidade | `quad_mask` |
|---:|---|---|---:|---:|
| 1 | `base_observed` | Catálogos reais acumulados (`1.1.12` + `1.2.0` + `1.2.3` + `1.2.3.1`) | `88.805` | `603` |
| 2 | `quad_observed` | Variantes `quad_mask` em estados gráficos observados | `8.144` | `8.144` |
| 3 | `pred_mesh_only` | Pipelines Mesh-only previstos por coocorrência | `6.426` | `0` |
| 4 | `pred_mesh_pixel` | Pipelines Mesh+Pixel previstos por coocorrência | `62.579` | `0` |
| 5 | `pred_vertex_pixel` | Pipelines Vertex+Pixel previstos por coocorrência | `11.049` | `0` |
| 6 | `extra_rpf9_shaders` | Shaders extras do `shaders.rpf` (`SGD5`) | `6.634` | `0` |
| 7 | `pred_quad_variants` | Variantes `quad_mask` para pipelines previstos | `17.736` | `17.736` |
| 8 | `ps09_exact_unseen_pairs` | Pares exatos `PS09` inéditos (`99,92%` mapeados) | `3.290` | `1.803` |
| 9 | `sgd5_unseen_ms_only` | Shaders Mesh-only inéditos do `SGD5` | `3.804` | `815` |
| 10 | `sgd5_unseen_fx_sig_pairs` | Pares `SGD5` inéditos via `fx_hash` + `OSG1`/`ISG1`/RT | `20.000` | `0` |
| **Final** | `seal_warm_manifest` | Passada `LARP_PRELOAD=1` com o mesmo ambiente de `launch.ps1` para selar `warm-manifest-v1.bin` | — | — |

### Comandos
- **`Compile-All-1241.cmd`** (ou `python run_v123_compiler.py series-x --exe bin\larp.exe --batch-size auto`) — compila todas as 10 fases + sela o manifest.
- **`Compile-Unseen.cmd`** (ou `python run_v123_compiler.py --unseen-only series-x`) — compila apenas Fases 8–10.
- **Verificação e Reparo:** `--verify` (checagem rápida de cabeçalhos `.dxil`/`.blob`, deletados e `warm-manifest-v1.bin`), `--verify-hash` (checagem BLAKE3 completa dos `.blobs`), `--repair` (remove corrompidos, pula intactos a ~60 mil/s e recompila SOMENTE os faltantes).
- **Lotes por RAM & Controle:** `--batch-size <auto|4096|8192|16384|32768|65536|max>` (`4k` ≤ 16 GB, `16k` ≤ 32 GB, `32k` ≤ 48 GB, `64k` ≥ 64 GB), `--reset-progress`, `--wipe-cache`, `--preview`, `--rebuild`, `--phases fase1,fase2`, `--exe <caminho>`, `--no-ui`. Checkpoints em `pattern-evidence\checkpoint.json` permitem **Pausar/Retomar** sem perder o progresso.

### Posso usar este pré-compilador e launcher com o LARP original (stock `v1.2.4`)?
**Sim** — inclusive o fatiamento em lotes (`pattern-batch`), pois `LARP_PRELOAD=1` e `LARP_PIPELINE_CACHE_DIR` já existem no LARP oficial:

| Recurso / Ferramenta | LARP Original (Stock `v1.2.4`) | Edição Modificada `v1.2.4.2` | Observação |
|---|---|---|---|
| **Pré-Compilador 10 Fases (`run_v123_compiler.py`) + Lotes** | **Funciona 100%** | **Funciona 100%** | Usa `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` oficiais e lê `bin\launch.ps1` para selar `warm-manifest-v1.bin` igual ao gameplay. |
| **Launcher Gráfico (`Larp-Launcher.cmd`)** | **Funciona 100%** | **Funciona 100%** | Idiomas (`PT-BR`/`EN`/`ES` + `locales\*.json`), lotes por RAM, Verificar/Reparar, Resolução, RT (`SX` & `SS`), Upscaler, FG, FPS e Console. |
| **Gerenciador de Saves (`Manage-Saves.cmd`)** | **Funciona 100%** | **Funciona 100%** | Backups, slots e transferência portátil `.zip` usam `data\7952987A\`, `options.ini` e `controls.ini` padrão. |
| **Heap NVIDIA 2 GB (`nv-profile --mb 2048`)** | **Funciona 100%** | **Funciona 100%** | Comando já existente no LARP oficial. |
| **Cache Ilimitado NVIDIA (`--cache-unlimited`)** | Ajustar manual no Painel NVIDIA / App | **Automático via CLI/Admin** | O binário stock não tem a flag `0x00AC8497`; o launcher detecta o binário stock e avisa para deixar *Cache de Shader = Ilimitado* no Painel NVIDIA. |
| **Patches extras ([PR #2811](https://github.com/larpcity/larp/pull/2811), [PR #2549](https://github.com/larpcity/larp/pull/2549)+[PR #2586](https://github.com/larpcity/larp/pull/2586), [PR #2673](https://github.com/larpcity/larp/pull/2673), [PR #2514](https://github.com/larpcity/larp/pull/2514), [PR #2813](https://github.com/larpcity/larp/pull/2813), locks TLS, `LARP_FRAME_STATS`)** | Não incluídos | **Incluídos** | Corrige malhas pretas [Issue #433](https://github.com/larpcity/larp/issues/433), completa sombras quadriculadas wave32, ativa PSOs async, timer 0,5 ms e TLS sem trava. |

> [!WARNING]
> **Compile sempre usando o mesmo `bin\larp.exe` com o qual você vai jogar.** O Windows separa `%LOCALAPPDATA%\D3DSCache\` por caminho de `.exe`, o `warm-manifest-v1.bin` valida a assinatura da build, e a `v1.2.4.1` altera a tradução DXIL de mesh/sombras ([PR #2811](https://github.com/larpcity/larp/pull/2811) / [PR #2549](https://github.com/larpcity/larp/pull/2549) / [PR #2586](https://github.com/larpcity/larp/pull/2586)). Nunca misture cache `.blob` compilado no stock `v1.2.4` com o executável `v1.2.4.1` (nem o contrário).

---

## 5. Corrigindo o Limite de 4 GB do Driver NVIDIA

Referência: [Issue #2512](https://github.com/larpcity/larp/issues/2512).

- **Verificar:** `bin\larp.exe nv-profile`
- **Corrigir em 1 clique:** clique em **`Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`** (ou botão no `Larp-Launcher.cmd`), que executa como Administrador:
  ```bat
  bin\larp.exe nv-profile --mb 2048 --cache-unlimited
  ```

---

## 6. Gerenciador de Saves e Configurações (`Manage-Saves.cmd`)

Cada instalação (`1.2.4.2\`) salva **exclusivamente dentro da própria pasta `data\` e `cache\`**.

Use **`Manage-Saves.cmd`** (menu interativo), a Seção 4 do **`Larp-Launcher.cmd`**, ou [`tools/save-manager/manage_saves.ps1`](tools/save-manager/manage_saves.ps1) via CLI *(qualquer restauração, troca de slot ou reset cria um backup automático `auto-safety-*.zip` antes)*:

- **Diferença entre Backup Rápido vs Exportar `.zip` Portátil:**
  - **Backup Rápido** (`Manage-Saves.cmd backup -Label antes-teste`): tira um retrato instantâneo e salva direto em `backups\` dentro da própria pasta do LARP.
  - **Exportar `.zip` Portátil** (`Manage-Saves.cmd export-portable` ou **"Exportar .zip Portátil"** no Launcher): abre o diálogo para salvar onde quiser (pendrive, Área de Trabalho, nuvem) e empacota saves + `settings.ini` + `menu_style.ini` + `storage\settings` + `options.ini` + `controls.ini` + `bundle-manifest.json` + guia `LEIA-ME-PORTATIL.txt`.
- **Como Importar no outro PC (ou restaurar depois):**
  1. Feche o jogo (`larp.exe` precisa estar parado).
  2. Clique em **"Importar .zip / Restaurar"** no `Larp-Launcher.cmd` (ou rode `Manage-Saves.cmd import-portable -Zip ".\portable-gtavi-save-config-....zip"`).
  3. Ele cria automaticamente um `auto-safety-before-restore-*.zip` antes de sobrescrever e **preserva o `game-dir.txt` da máquina destino**, evitando quebrar caminhos de disco diferentes entre PCs.
- **Slots:** `slot-save -Slot nome`, `slot-load -Slot nome`, `slot-new -Slot novo`
- **Redefinir:** `reset-config` (F10 + controles + XML mantendo o save), `reset-save` ou `reset-all`.

---

## 7. Benchmarks, Comparativo de FPS/Estabilidade e "Ele está CPU-Bound?"

### Comparativo por Versão — FPS, Estabilidade e Cache (Ryzen 7 5700X + RTX 5070 Ti 16 GB)
| Versão | Sessões / Tempo | FPS Base (Mediana / p10) | Estabilidade (Crashes / Travadas) | Pico RAM / VRAM | Cache & Conclusão Empírica |
|---|---:|---:|---|---:|---|
| **`v1.1.12`** | `9` sessões (`2,08 h`) | SX `27,4–29,8` / `16,5–22,3`<br>SS `29,4–30,0` / `19,1–23,0` | `29` linhas de crash, `1` stall | `14,87 GiB` RAM | Descoberta orgânica inicial (`19.064` shaders, `88.744` PSOs); startup quente `17,4–27,5 s`. |
| **`v1.2.0`** | `2` sessões (`7,04 h`) | `30,0` *(menus/cenas leves)* | `8` linhas de crash, `1` stall | `6,52 GiB` RAM | Confirmou compilação fria de `1.175,3 s` sem manifest e o teto orgânico frente ao `shaders.rpf`. |
| **`v1.2.3`** *(offline)* | Pré-compilação 7 fases | — | Execução limpa sem VM | — | `199.725` itens em `3.570 s` (`59m 30s`) → `160.496` `.blob`s (`11,20 GiB`) + `29.983` DXILs (`1,25 GiB`). |
| **`v1.2.3.1`** *(base limpa)* | `15` sessões (`4,0+ h`, SX & SS) | SX `22,9–35,0` *(conforme draws)*<br>SS `28,1–29,0` *(cap 30)* | **`0` crashes / `0` travamentos** *(stalls 4 GB NV `1,6–2,3 s`)* | `10,15 GiB` RAM<br>`11,02 GiB` SX / `9,06 GiB` SS | **`564/564` (`100%`) acerto `.blob`**; com `~9k` draws: `7,5–8,1 ms` prep, **`27,6–28,0 FPS`**, GPU `80–88%`. |
| **`v1.2.4.1` (`launch.ps1` inicial c/ 10 flags)** | `7` sessões (5 SS, 2 SX) | SX `26,2` (`33,2` em 2–4k draws, **`17,3–19,6` em 9–11k draws**)<br>SS **`13,8–18,7`** (`7,5–9k` draws) | **`0` crashes**, **`0` PSOs descartados** (`warm-manifest` `94.492`) | `9,75 GiB` RAM<br>`8,97 GiB` VRAM | Superou `1.2.3.1` em **`+3,4 a +5,0 FPS`** entre `2k–8k` draws, mas as 10 flags empilhadas causaram contenção SMT (`70–79,7%` CPU) + L2 em `8k–13k` draws (`prep` dobrou para `11,5–19,1 ms`). |
| **`v1.2.4.2` (release atual — `launch.ps1` limpo + fix FG)** | Validada ao vivo (`0` warns / `0` erros) | SX `prep` **`7,50 ms`** em 6–8k draws (`-17%` vs `1.2.3.1`), **`9,15 ms`** em 8–10k (`-10%`) | **`0` crashes**, `231.500` `.blob`s (`0` corrompidos) | — | Revertido [PR #2650](https://github.com/larpcity/larp/pull/2650) (fim da distorção nas bordas do Frame Gen), `launch.ps1` limpo na base `v1.2.3.1` + `options.ini`, fix definitivo do `blake3` (Python 3.12+) e auto-remap portátil (Windows To Go). |

### Prova por Faixa de Draw Calls: `v1.2.3.1` vs `v1.2.4.1` (Antes de Limpar o `launch.ps1`)
| Faixa de Draws / Frame | `v1.2.3.1` Series X (`launch.ps1` limpo) | `v1.2.4.1` Series X (10 Flags Extras Ligadas) | O que aconteceu |
|---|---:|---:|---|
| `2.000 – 4.000` | `28,2 FPS` (`5,80 ms` prep, GPU `63%`) | **`33,2 FPS`** (`5,30 ms` prep, GPU `73%`) | Otimizações sempre-ativas da `v1.2.4` + `v1.2.4.1` vencem (**`+5,0 FPS`**). |
| `4.000 – 6.000` | `25,4 FPS` (`7,15 ms` prep, GPU `65%`) | **`30,4 FPS`** (`6,80 ms` prep, GPU `82%`) | Otimizações sempre-ativas vencem (**`+5,0 FPS`**). |
| `6.000 – 8.000` | `22,9 FPS` (`9,00 ms` prep, GPU `64%`) | **`26,3 FPS`** (`9,20 ms` prep, GPU `75%`) | Ainda mais rápido (**`+3,4 FPS`**), `prep` começa a subir. |
| `8.000 – 10.000` | `20,8 FPS` (`10,15 ms` prep, GPU `64%`) | `22,3 FPS` (`12,20 ms` prep, GPU `60%`, quedas a `17,3 FPS` / `19,1 ms` prep) | As 10 flags juntas saturam o SMT (`70–79,7%` CPU) e estouram a cache L2, deixando a GPU ociosa (`51–58%`). |

### FAQ: "Ele está CPU-Bound?" (Por que CPU % e GPU % ficam abaixo de 100%?)
Uma dúvida muito comum ao ver os logs (`Uso GPU ~63%` enquanto o Gerenciador de Tarefas mostra só `~25–45%` de CPU total): **"Ué, mas ele está CPU-bound?"**

**Sim — é um gargalo de CPU no *caminho crítico* (poucas threads), não de 100% em todos os núcleos:**
1. **Por que o uso total de CPU parece baixo (25–45%):** No Ryzen 7 5700X (8 núcleos / 16 threads), o Windows soma todos os 16 threads lógicos. Se 2 a 4 threads críticas (loop principal/render do jogo + gravação de command lists D3D12 e `ExecuteCommandLists` do LARP) estiverem em 100% enquanto as outras 12 threads ficam ociosas, o total mostra ~25–35%, mas o frame não consegue terminar mais rápido.
2. **Por que a GPU fica em 47–66%:** A RTX 5070 Ti renderiza o frame depressa e fica esperando a CPU terminar de traduzir e submeter de `5.600` a `14.600` draw calls D3D12.X (`7,3–10,6 ms` só no `preparing` + simulação do jogo).
3. **Prova direta pelos logs:**
   - Trocar para **Xbox Series S** corta os draw calls quase pela metade (`~2.200–4.800` draws, `4,0–7,0 ms` de prep) e trava nos 30 FPS sem nem mexer na resolução.
   - Subir `rt_dynamic_shadows` / `rt_directional_shadows` / `bvh_quality` para `ultra` multiplica os draw calls e o trabalho de BVH na CPU, derrubando o FPS para `13,8–19,6 FPS` com a GPU ainda folgada em `55–66%`.
   - Ligar `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` + `LARP_FRAME_STATS=1` elevou a CPU para `70–79,7%` (11–12,8 threads ativas), criando contenção SMT nos 8 núcleos físicos e *derrubando* o uso da GPU (`80–88% → 51–58%`) e o FPS!

### Validação de Cobertura e Artefatos Finais da `v1.2.4.1` (10 Fases)
- **Heap NVIDIA de 2048 MiB + Cache Ilimitado ([Issue #2512](https://github.com/larpcity/larp/issues/2512)):** Testes A/B determinísticos (`C1` vs `D1` no Ryzen 7 5700X + RTX 5070 Ti) confirmaram que subir o shader heap de `512 → 2048 MiB` reduz o `p99` em **`-15,8%`** (`51,8 → 43,6 ms`) e o maior pico em **`-27,1%`** (`282,1 → 205,6 ms`) mantendo `29,47 FPS`.
- **Resumo de Benchmarks Determinísticos (`v1.2.4.2`, Series X, `0` PSOs descartados / `0` erros):**
  - `D1` (`1440p DLSS Quality`, `FG Off`, **Heap 2048 MiB**): **`29,47 FPS`**, `med 32,4 / p95 40,0 / p99 43,6 / máx 205,6 ms`, `6,37 ms` prep, `8,2 GB` VRAM.
  - `C3` (`LARP_KEEP_GRAPHICS_PIPELINES=1`): `25,03 FPS` (**`-15%` de regressão** e boot `2×` mais lento em 8C/16T).
  - `C6` (4 toggles TLS/cache ligados): `26,70 FPS` (**`-9,4%` de regressão** em 8C/16T — confirmando por que ficam OFF por padrão).
  - `FINAL` (`1440p DLSS Quality` Preset `M` + `MFG 3x` + `Reflex Boost`): **`25,42` base (`~76,3` exibidos)**, `máx 180,7 ms`, visual 100% limpo.
  - `D3` (`4K DLSS Performance` Preset `M` + `MFG 3x` + `Reflex Boost`): **`26,88` base (`~80,6` exibidos)**, `máx 223,6 ms`, supersampling 100% limpo.
- **Acerto de `.blob` em gameplay real (`v1.2.3.1`, 3,26 h):** **`564 / 564` (`100,0%`)** (`created_in_play_compiled = 0`, `shader_cache_misses = 0`).
- **Plano unificado concluído (`v1.2.4.1`):** **`228.467 / 228.467`** itens (`4.404` chaves em `drawn-pipelines.txt`, `2.406` chaves mescladas em `quad-pipelines.txt`, `25.893` containers DXBC em `created-shaders.bin`, `92.095` registros em `created-pipelines.bin`).
- **Artefatos gerados e validados (`--verify`):** **`166.557` `.blob`s** (`11,59 GiB`, `0` corrompidos, `0` ausentes) + **`30.032` shaders DXIL** (`1,251 GiB`, `0` corrompidos) + **`warm-manifest-v1.bin`** (`94.492` entradas, `3.023.784` bytes).
- **Cache nativo do driver Windows (`%LOCALAPPDATA%\D3DSCache\`):** subiu de `23,217 GiB` para **`25,645 GiB`** (`+2,428 GiB` compilados para `1.2.4.1\bin\larp.exe`).
- *Nota metodológica:* o tempo ativo de processamento dos lotes foi **`3.450 s` (`57m 30s`)**, porém durante o início da Fase 1 havia uma VM rodando em paralelo no host; portanto, esse tempo de relógio não deve ser usado como benchmark limpo frente aos `3.570 s` da `v1.2.3`.

---

## 8. Créditos, Contribuidores Indiretos & PRs / Issues de Referência

Esta edição pessoal se apoia diretamente no trabalho dos mantenedores e da comunidade do repositório oficial **[`larpcity/larp`](https://github.com/larpcity/larp)**. Todos os Pull Requests e Issues abaixo foram usados como base, cherry-pick ou referência técnica (contribuidores indiretos):

### Issues de Referência (Upstream)
| Issue | Tema | Como contribuiu para esta edição |
|---|---|---|
| [larpcity/larp#433](https://github.com/larpcity/larp/issues/433) | User-data obsoleto em NVIDIA / objetos pretos piscando | Motivou a integração do [PR #2811](https://github.com/larpcity/larp/pull/2811) (indexação dinâmica `USER_ZERO`). |
| [larpcity/larp#1811](https://github.com/larpcity/larp/issues/1811) | Limites e artefatos de escala de upscaler > 2/3 | Adicionou aviso automático quando a escala excede `2/3`. |
| [larpcity/larp#2512](https://github.com/larpcity/larp/issues/2512) | Travadas por expulsão do limite global de 4 GB do cache NVIDIA | Motivou detecção NvAPI `0x00AC8497`, `nv-profile --cache-unlimited`, aviso no advisor e script Admin de 1 clique. |

### Pull Requests Integrados, Mesclados ou Usados como Referência
| PR | Categoria | Resumo da Contribuição |
|---|---|---|
| [larpcity/larp#709](https://github.com/larpcity/larp/pull/709) | Estabilidade | Isola a garantia de slot do alocador de faixas em seu próprio lock. |
| [larpcity/larp#1230](https://github.com/larpcity/larp/pull/1230) | Desempenho CPU | Evita submeter command lists vazias/intocadas ao `ExecuteCommandLists`. |
| [larpcity/larp#1416](https://github.com/larpcity/larp/pull/1416) | DLSS / NIS | Sanitização de escalares não-finitos e entradas HDR lineares no DLSS e NIS. |
| [larpcity/larp#1448](https://github.com/larpcity/larp/pull/1448) | Desempenho CPU | Caminho rápido em `execute_own` e elisão de barreira redundante de backbuffer no present. |
| [larpcity/larp#1557](https://github.com/larpcity/larp/pull/1557) | Desempenho CPU | Deduplicação de chamadas de estado fixo D3D12 e remoção de `QI` redundante de depth-bounds. |
| [larpcity/larp#1558](https://github.com/larpcity/larp/pull/1558) | DLSS | Toggle opcional da máscara reativa `0xD8` (`LARP_DLSS_BIAS_MASK`). |
| [larpcity/larp#1716](https://github.com/larpcity/larp/pull/1716) | Memória / Textura | Detile/tile coalescido por linha de cache em macro-tiles e tabelas estáticas de swizzle. |
| [larpcity/larp#1717](https://github.com/larpcity/larp/pull/1717) | Memória / VRAM | Alocação de pequenas cópias GPU-owned em heaps compartilhados. |
| [larpcity/larp#1760](https://github.com/larpcity/larp/pull/1760) | Saves | Melhorias de confiabilidade e recuperação de saves no `XGameSave`. |
| [larpcity/larp#2007](https://github.com/larpcity/larp/pull/2007) | Cache de Pipelines | `warm-manifest-v1.bin`, índice de catálogo, cache de root signatures e boosts de workers. |
| [larpcity/larp#2014](https://github.com/larpcity/larp/pull/2014) | Streamline / VRAM | Integração Streamline e melhorias de estabilidade de VRAM. |
| [larpcity/larp#2111](https://github.com/larpcity/larp/pull/2111) | DLSS | Recorte do padding de grade além da proporção de saída (`LARP_DLSS_CROP_PADDING`). |
| [larpcity/larp#2233](https://github.com/larpcity/larp/pull/2233) | Compilador Shader | Tradução `larp-shader` 27% mais rápida em wave32. |
| [larpcity/larp#2288](https://github.com/larpcity/larp/pull/2288) | Estabilidade | Uso de `wrapping_mul` na emulação de `clwb_loop` evitando crash por overflow. |
| [larpcity/larp#2514](https://github.com/larpcity/larp/pull/2514) | Cache de Pipelines | Persistência garantida dos pipelines compilados em F10 Restart, saída e fechamento do console. |
| [larpcity/larp#2537](https://github.com/larpcity/larp/pull/2537) | Memória | Remove entrada de bloco grande realocado antes da liberação interna do `realloc`. |
| [larpcity/larp#2549](https://github.com/larpcity/larp/pull/2549) | Shaders (Wave32) | Marca shaders transparentes de sombra quadriculada como `Rule::LanePairs` em GPUs 32-lane. |
| [larpcity/larp#2586](https://github.com/larpcity/larp/pull/2586) | Shaders (Wave32) | Inclui as variantes restantes de `CS_ShadowRenderTiled*` em `Rule::LanePairs`. |
| [larpcity/larp#2650](https://github.com/larpcity/larp/pull/2650) | Frame Generation *(Revertido)* | Testado e revertido: dividir `DLSSG.MvecScaleX/Y` quebra os vetores de movimento em pixels do NGX nativo (distorção nas bordas). |
| [larpcity/larp#2673](https://github.com/larpcity/larp/pull/2673) | Cache de Pipelines | Compilação assíncrona opcional de pipelines gráficos não-duradouros pós-load (`LARP_ASYNC_PIPELINES`). |
| [larpcity/larp#2785](https://github.com/larpcity/larp/pull/2785) | GPU / VRAM | Aguarda a GPU estabilizar no reset de frame antes da realocação (`LARP_RESET_SETTLE`). |
| [larpcity/larp#2811](https://github.com/larpcity/larp/pull/2811) | Shaders (NVIDIA) | Corrige leitura de user-data em linha desconhecida pelo driver NVIDIA (`USER_ZERO`). |
| [larpcity/larp#2813](https://github.com/larpcity/larp/pull/2813) | HLE / Timers | Resolução de timer de 0,5 ms e `Sleep(1)` de alta precisão opcionais (`LARP_TIMER_RES_500US`, `LARP_SHORT_SLEEP_US`). |
