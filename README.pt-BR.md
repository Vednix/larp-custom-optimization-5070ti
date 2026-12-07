# LARP — Edição Pessoal Otimizada (`v1.2.4.1`) + Pré-Compilador Offline (10 Fases) + Launcher & Gerenciador de Saves

**[English](README.md)** · **Português (BR)** · **[README Original do LARP v1.2.4 (Inalterado)](readme.larp.md)**

> [!IMPORTANT]
> **Aviso de Versão Modificada e Sem Suporte Externo**
> Esta branch contém uma **versão modificada e otimizada para meu uso pessoal** (launcher unificado, pré-compilador offline de 10 fases, patches selecionados de estabilidade/CPU, correção de cache NVIDIA e gerenciador de saves/configs).
> - **Hardware-alvo:** AMD Ryzen 7 5700X (8C/16T), NVIDIA GeForce RTX 5070 Ti 16 GB (Blackwell), 64 GB RAM, Windows 11.
> - **Não há garantia de suporte** para outros setups, GPUs AMD ou configurações diferentes.
> - **Documentação oficial do LARP `v1.2.4` inalterada:** leia **[readme.larp.md](readme.larp.md)**.

---

## Sumário

1. [Início Rápido para Novos Usuários (`Larp-Launcher.cmd`)](#1-início-rápido-para-novos-usuários-larp-launchercmd)
2. [Por que este fork existe (Descobertas Técnicas)](#2-por-que-este-fork-existe-descobertas-técnicas)
3. [Novidades da `v1.2.4` + Customizações da `v1.2.4.1`](#3-novidades-da-v124--customizações-da-v1241)
4. [Guia Avançado (CLI) — Pré-Compilador Offline (10 Fases)](#4-guia-avançado-cli--pré-compilador-offline-10-fases)
5. [Corrigindo o Limite de 4 GB do Driver NVIDIA (`#2512`)](#5-corrigindo-o-limite-de-4-gb-do-driver-nvidia-2512)
6. [Gerenciador de Saves e Configurações (`Manage-Saves.cmd`)](#6-gerenciador-de-saves-e-configurações-manage-savescmd)
7. [Benchmarks & Evidências Empíricas](#7-benchmarks--evidências-empíricas)

---

## 1. Início Rápido para Novos Usuários (`Larp-Launcher.cmd`)

Você **não precisa saber usar terminal ou IA** para usar este projeto:
1. Instale **Python 3.10+** (marque *"Add Python to PATH"*).
2. Abra **`Larp-Launcher.cmd`** com dois cliques na pasta raiz (ou clique em **English / Português** no topo da janela).
3. Na janela gráfica escura:
   - **Passo 1:** Clique em **"Selecionar pasta..."** e escolha a pasta do jogo (onde fica `game_scarlett_master.exe` e `shaders.rpf`).
   - **Passo 2:** Se aparecer aviso em laranja na linha da NVIDIA, clique em **"Corrigir Limite 4 GB + Heap (Admin)"**. Se `blake3` estiver ausente, clique em **"Instalar blake3 (pip)"**.
   - **Passo 3:** Clique em **"Pré-Compilar Tudo (10 Fases)"** e acompanhe na barra de progresso (ao terminar, o selo `warm-manifest-v1.bin` é gravado automaticamente).
   - **Passo 4:** Escolha o limite de FPS (`30`, `40` ou `60`) e clique em **Jogar — Xbox Series X** ou **Series S**.

---

## 2. Por que este fork existe (Descobertas Técnicas)

### O limite de ~89 mil PSOs em logs reais
Mesmo após dezenas de horas jogando, os catálogos reais (`created-pipelines.bin`) acumulavam apenas ~89 mil *Pipeline State Objects* (PSOs) porque o motor só compila PSOs das áreas e materiais efetivamente renderizados pela câmera.

Analisando os arquivos nativos em `shaders.rpf` (`inspect_rpf9_pso.py`), descobrimos como revelar o restante offline:
- **`SGD5`**: `26.503` registros DXBC compactados em zlib (`25.889` hashes únicos; `25.893` no catálogo mesclado), com nomes `<função>_<8hex_fx_hash>_Wrapped` e partes `ISG1` / `OSG1` / `HASH`.
- **`PS09`**: `25.471` registros gráficos pré-compilados pela Rockstar. Os últimos bytes da tabela de metadados de binding (`meta[sz - 28 : sz - 12]`) batem bit-a-bit com **`HASH[4:20]` do DXBC**, permitindo parear **`25.450 / 25.471` (`99,92%`)** dos gráficos do Xbox de volta aos shaders `SGD5`.
- **Canonicalização de estado D3D12**: zerar bytes de padding não inicializados em `D3D12_DEPTH_STENCIL_DESC1` e `D3D12_BLEND_DESC` eleva o *recall* entre execuções de **13,6% → 81,8%** em Mesh+Pixel e **100%** em Mesh-only.

### O gargalo do cache global de 4 GB da NVIDIA (`#2512`) e `D3DSCache` por `.exe`
1. **Limite padrão de 4 GiB (`0x00AC8497`):** no Windows, cada executável cria seu próprio `.dxcache` em `%LOCALAPPDATA%\D3DSCache\`. Por padrão, o driver NVIDIA limita o cache em disco a **4096 MB (4 GiB)**. Como os 85k–228k PSOs do LARP passam de 4 GB, entradas antigas são expulsas e o driver recompila pipelines de forma síncrona em jogo (`250 ms – 2.297 ms` mesmo carregando `.blob` do disco!).
2. **Solução dupla na `v1.2.4.1`:** compilação direta com `1.2.4.1\bin\larp.exe` + destravamento em 1 clique via `Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd` (`larp.exe nv-profile --mb 2048 --cache-unlimited`).

---

## 3. Novidades da `v1.2.4` + Customizações da `v1.2.4.1`

### Base `v1.2.4` (`00af3db5`) e `upstream/main` (`7c24b49b`)
- **`larp-shader` (`#2233`)**: tradução **27% mais rápida** em wave32 (exige retradução única de shaders da `1.2.3` → `1.2.4`).
- **Warm Manifest (`#2007`)**: `warm-manifest-v1.bin` pula PSOs com `.blob` válido em ~60 ms no startup.
- **CPU hot-paths (`#1448`, `#1557`, `#1230`)**: `execute_own` sem alocações no `present`, elisão de barreira redundante de backbuffer, deduplicação de estados fixos de D3D12 e descarte de command lists vazias.
- **Streamline / Detile / XGameSave (`#2014`, `#1716`, `#1717`, `#1760`)**: estabilidade VRAM e recuperação de saves.

### Patches e PRs integrados na `v1.2.4.1`
| Área | Origem | O que faz |
|---|---|---|
| **Shaders NVIDIA (`#433`)** | PR `#2811` | Evita objetos pretos/piscando em pipelines de mesh shader lendo user-data com índice dinâmico (`USER_ZERO`). |
| **Sombras quadriculadas wave32** | PR `#2549` + PR `#2586` | Coloca todas as **13** variantes sem HLSL (`CS_ShadowRenderTiled*`) em `Rule::LanePairs`. |
| **Zero travadas de PSO em jogo** | PR `#2673` | `LARP_ASYNC_PIPELINES=1` compila graphics PSOs não-duradouros em background após carregar o mundo. |
| **Persistência de cache** | PR `#2514` | Salva `created-pipelines.bin` e `warm-manifest-v1.bin` também em F10 Restart, saída do jogo e fechamento do console. |
| **Timer & Sleep Windows (`500 µs`)** | PR `#2813` | `LARP_TIMER_RES_500US=1` + `LARP_SHORT_SLEEP_US=250` reduz oversleep de loops `Sleep(1)` de `~1,56 ms` para `~0,25 ms` (preservando o pacer de áudio). |
| **CPU recording & locks** | Base `5c43fe6` (adaptada) | Caches TLS sem lock em `subrender.rs` (`TRACK_TLS` 512 slots / `SHADOW_TLS` 64 slots), `HostList::stated_many` (barriers em lote), `HostList::keep_pair`, `LARP_OPT_SHADOW_CACHE=1` (TLS 16 slots em `shadow.rs`) e `pipeline::bound()` TTAS. |
| **DLSS / NIS / Frame Gen** | PR `#2785`, `#2650`, `#2111`, `#1416`, `#1558`, `#1811` | GPU settle antes de rebuild de upscaler, normalização de MV scale no FG, `LARP_DLSS_CROP_PADDING=1`, sanitização NaN/Inf/HDR, máscara reativa `0xD8` opcional e aviso `scale > 2/3`. |
| **NVIDIA 4 GB & Telemetria** | Custom `v1.2.4.1` | Check automático + `--cache-unlimited` no `nv-profile` (`0x00AC8497`); `LARP_FRAME_STATS=1` registra `% CPU` via `GetProcessTimes` e waits/sleeps sem sobrecarga de GPU timestamps. |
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
- **`Compile-All-1241.cmd`** (ou `python run_v123_compiler.py series-x --exe bin\larp.exe`) — compila todas as 10 fases + sela o manifest e abre a janela de progresso automaticamente.
- **`Compile-Unseen.cmd`** (ou `python run_v123_compiler.py --unseen-only series-x`) — compila apenas Fases 8–10.
- Flags opcionais: `--preview`, `--rebuild`, `--phases fase1,fase2`, `--exe <caminho>`, `--no-ui`. Interrupções salvam progresso em `pattern-evidence\checkpoint.json` (retoma do último lote).

---

## 5. Corrigindo o Limite de 4 GB do Driver NVIDIA (`#2512`)

- **Verificar:** `bin\larp.exe nv-profile`
- **Corrigir em 1 clique:** clique em **`Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`** (ou botão no `Larp-Launcher.cmd`), que executa como Administrador:
  ```bat
  bin\larp.exe nv-profile --mb 2048 --cache-unlimited
  ```

---

## 6. Gerenciador de Saves e Configurações (`Manage-Saves.cmd`)

Cada instalação (`1.2.4.1\`) salva **exclusivamente dentro da própria pasta `data\` e `cache\`**.

Use **`Manage-Saves.cmd`** (menu interativo) ou [`tools/save-manager/manage_saves.ps1`](tools/save-manager/manage_saves.ps1) via CLI *(qualquer restauração, troca de slot ou reset cria um backup automático `auto-safety-*.zip` antes)*:

- **Backup:** `Manage-Saves.cmd backup -Label antes-teste`
- **Pacote portátil para outro PC:**
  1. Rode `Manage-Saves.cmd export-portable`
  2. Copie o `.zip` de `backups\portable-gtavi-save-config-*.zip` para a pasta do LARP no outro PC
  3. Rode `Manage-Saves.cmd import-portable -Zip ".\portable-gtavi-save-config-....zip"` (e rode `configure.cmd` ou use o `Larp-Launcher.cmd` se o diretório do jogo mudar)
- **Slots:** `slot-save -Slot nome`, `slot-load -Slot nome`, `slot-new -Slot novo`
- **Redefinir:** `reset-config` (F10 + controles + XML mantendo o save), `reset-save` ou `reset-all`.

---

## 7. Benchmarks & Evidências Empíricas

### Validação de cobertura em gameplay real (`v1.2.3.1`, > 3h de sessão Series X + Series S)
- **Taxa de acerto do cache de pipelines em jogo:** **`564 / 564` (`100,0%`)** dos novos PSOs solicitados em gameplay já estavam em `.blob` no disco (`created_in_play_compiled = 0`, `shader_cache_misses = 0`).
- **Comparação Series S vs Series X (Ryzen 7 5700X + RTX 5070 Ti, 1440p DLSS Quality + FG 2x):**
  | Modo | Draws / frame (mediana / máx) | `prep` CPU (mediana / máx) | FPS base (mediana) | Uso GPU (mediana) | VRAM pico |
  |---|---:|---:|---:|---:|---:|
  | **Xbox Series S** | `1.624` / `4.842` (até `11.320`) | `4,0–7,0 ms` / `18,5 ms` | **`28,1 – 29,0 FPS`** *(cap 30)* | `47% – 66%` | `7,46 GB` |
  | **Xbox Series X** | `5.676 – 6.108` / `14.624` | `7,3–8,9 ms` / `37,0 ms` | **`22,4 – 24,8 FPS`** | `63%` *(folga por gargalo CPU)* | `10,84 GB` |

### Baseline limpo de pré-compilação (7 Fases na `v1.2.3`, sem VM em paralelo)
- **Itens processados (7 fases):** `199.725` em **`3.570 s` (`59m 30s`)**
- **Artefatos gerados:** `160.496` blobs `.blob` (`11,20 GiB`) + `29.983` shaders DXIL (`1,25 GiB`)

### Escopo atualizado da `v1.2.4.1` (10 Fases)
- **Catálogo unificado:** `228.467` itens (`4.404` chaves em `drawn-pipelines.txt`, `603` chaves em `quad-pipelines.txt`, `25.893` containers DXBC).
- *Nota metodológica:* durante o início da Fase 1 da primeira compilação da `v1.2.4.1`, uma VM rodava em paralelo no host; portanto, o tempo de relógio dessa compilação inicial não deve ser comparado diretamente com o baseline limpo de `59m 30s`.
