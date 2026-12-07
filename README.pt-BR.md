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
2. Abra **`Larp-Launcher.cmd`** com dois cliques na pasta raiz: ele detecta **automaticamente o idioma do Windows** (`Português (BR)`, `English`, `Español`, expansível via `locales\*.json` com fallback em inglês) e exibe lote recomendado pela RAM, tooltips e botão **`? Ajuda / FAQ`**.
3. Na janela gráfica escura:
   - **Passo 1:** Clique em **"Selecionar pasta..."** e escolha a pasta do jogo (`game_scarlett_master.exe` + `shaders.rpf`).
   - **Passo 2:** Se houver aviso na NVIDIA, clique em **"Corrigir Limite 4 GB + Heap (Admin)"**. Se `blake3` estiver ausente (usado para calcular IDs de shaders e validar `.blobs`), clique em **"Instalar blake3 (pip)"**.
   - **Passo 3:** Escolha o **Tamanho do Lote** (ou deixe `Auto` — `65.536` para `64 GB` RAM) e clique em **"Pré-Compilar Tudo (10 Fases)"**. Você pode **Pausar / Retomar**, **Recomeçar**, **Verificar Cache & Shaders** ou **Reparar Faltantes** a qualquer momento, e fechar a janela oferece a opção de deixar compilando em segundo plano.
   - **Passo 4:** Configure **Resolução** (`720p`–`4K` ou Ultrawide `21:9`/`32:9`, aplicada no próximo início), **Preset de Ray Tracing** (`RT Off / Mínimo`, `Otimizado`, `Padrão Console` ou `Ultra` — disponível tanto para **Series X** quanto **Series S**), **Upscaler**, **Frame Gen** e **FPS** (`30`/`40`/`60`), e clique em **Jogar — Xbox Series X** ou **Series S** (inicia sem abrir janela preta vazia e traz botão **Console / Log** integrado). Use a Seção 4 para **Exportar / Importar `.zip` em 1 clique**.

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
- **`Compile-All-1241.cmd`** (ou `python run_v123_compiler.py series-x --exe bin\larp.exe --batch-size auto`) — compila todas as 10 fases + sela o manifest.
- **`Compile-Unseen.cmd`** (ou `python run_v123_compiler.py --unseen-only series-x`) — compila apenas Fases 8–10.
- **Verificação e Reparo:** `--verify` (checagem rápida de cabeçalhos `.dxil`/`.blob`, deletados e `warm-manifest-v1.bin`), `--verify-hash` (checagem BLAKE3 completa dos `.blobs`), `--repair` (remove corrompidos, pula intactos a ~60 mil/s e recompila SOMENTE os faltantes).
- **Lotes por RAM & Controle:** `--batch-size <auto|4096|8192|16384|32768|65536|max>` (`4k` ≤ 16 GB, `16k` ≤ 32 GB, `32k` ≤ 48 GB, `64k` ≥ 64 GB), `--reset-progress`, `--wipe-cache`, `--preview`, `--rebuild`, `--phases fase1,fase2`, `--exe <caminho>`, `--no-ui`. Checkpoints em `pattern-evidence\checkpoint.json` permitem **Pausar/Retomar** sem perder o progresso.

### Posso usar este pré-compilador e launcher com o LARP original (stock `v1.2.4`)?
**Sim** — inclusive o fatiamento em lotes (`pattern-batch`), pois `LARP_PRELOAD=1` e `LARP_PIPELINE_CACHE_DIR` já existem no LARP oficial:

| Recurso / Ferramenta | LARP Original (Stock `v1.2.4`) | Edição Modificada `v1.2.4.1` | Observação |
|---|---|---|---|
| **Pré-Compilador 10 Fases (`run_v123_compiler.py`) + Lotes** | **Funciona 100%** | **Funciona 100%** | Usa `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` oficiais e lê `bin\launch.ps1` para selar `warm-manifest-v1.bin` igual ao gameplay. |
| **Launcher Gráfico (`Larp-Launcher.cmd`)** | **Funciona 100%** | **Funciona 100%** | Idiomas (`PT-BR`/`EN`/`ES` + `locales\*.json`), lotes por RAM, Verificar/Reparar, Resolução, RT (`SX` & `SS`), Upscaler, FG, FPS e Console. |
| **Gerenciador de Saves (`Manage-Saves.cmd`)** | **Funciona 100%** | **Funciona 100%** | Backups, slots e transferência portátil `.zip` usam `data\7952987A\`, `options.ini` e `controls.ini` padrão. |
| **Heap NVIDIA 2 GB (`nv-profile --mb 2048`)** | **Funciona 100%** | **Funciona 100%** | Comando já existente no LARP oficial. |
| **Cache Ilimitado NVIDIA (`--cache-unlimited`)** | Ajustar manual no Painel NVIDIA / App | **Automático via CLI/Admin** | O binário stock não tem a flag `0x00AC8497`; o launcher detecta o binário stock e avisa para deixar *Cache de Shader = Ilimitado* no Painel NVIDIA. |
| **Patches extras (`#2811`, `#2549`+`#2586`, `#2673`, `#2514`, `#2813`, locks TLS, `LARP_FRAME_STATS`)** | Não incluídos | **Incluídos** | Corrige malhas pretas `#433`, completa sombras quadriculadas wave32, ativa PSOs async, timer 0,5 ms e TLS sem trava. |

> [!WARNING]
> **Compile sempre usando o mesmo `bin\larp.exe` com o qual você vai jogar.** O Windows separa `%LOCALAPPDATA%\D3DSCache\` por caminho de `.exe`, o `warm-manifest-v1.bin` valida a assinatura da build, e a `v1.2.4.1` altera a tradução DXIL de mesh/sombras (`#2811` / `#2549` / `#2586`). Nunca misture cache `.blob` compilado no stock `v1.2.4` com o executável `v1.2.4.1` (nem o contrário).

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

## 7. Benchmarks, Comparativo de Versões & Horas de Jogo (`12,37 h` Registradas)

### Evolução das Versões vs LARP Original (`17` Sessões Únicas, `12,37 h` de Gameplay)
| Versão / Setup | Horas de Jogo | Shaders Conhecidos (`created-shaders.bin`) | PSOs Conhecidos / Compilados | Resultados Empíricos & Novos Shaders Detectados |
|---|---:|---:|---:|---|
| **LARP Original Stock (sem pré-compilador offline)** | `0 → 12,37 h` | Orgânico: estaciona em `~19.064 / 25.893` (`73,6%`) | Orgânico: `60.620` (`7 h`) → `~88.805` (`12,4 h`) | Deixa **`6.829` shaders `SGD5` (`26,4%`)** e **`~139.662` pipelines inéditos/previstos** sem compilar até você visitar a área; menu inicial frio levou `1.175,3 s` (`19m 35s` na `v1.2.0`); limite 4 GB da NVIDIA gera travadas de `1.632 – 2.293 ms` mesmo com `.blob`. |
| **`v1.1.12` (Descoberta Inicial)** | **`2,08 h`** (`9` sessões) | `19.061 → 19.064` | `88.698 → 88.744` (`368 → 475` `quad_mask`, `3.030 → 3.486` `drawn`) | Primeiras medições de startup quente (**`17,4 – 27,5 s`**, pulando `83.354` PSOs), formando o catálogo base em Series X e Series S. |
| **`v1.2.0` (Sessão Longa + Teste V1)** | **`7,04 h`** (`2` sessões, incl. `6,96 h`) | `8.576` orgânicos + `19.064` doador | `60.620` orgânicos + teste `1.801` Mesh+Pixel (`57.367` blobs) | Confirmou espera fria de `1.175,3 s` sem manifest e o teto da descoberta orgânica diante do acervo estático de `shaders.rpf`. |
| **`v1.2.3` (Pré-Compilador 7 Fases)** | Baseline offline (`0 h` extra) | **`25.893`** (**`+6.829`** extraídos de `shaders.rpf` `SGD5`) | **`199.725`** na fila → **`160.496` `.blob`s** (`11,20 GiB`) + **`29.983` DXILs** (`1,25 GiB`) | Baseline limpo sem VM: **`3.570 s` (`59m 30s`)**; atingiu **100%** dos shaders DXBC `SGD5` não-geometry presentes no disco do jogo. |
| **`v1.2.3.1` (Patches + Auditoria em Jogo)** | **`3,26 h`** (`6` sessões, SX & SS) | `25.893` (zero misses) | **`88.805`** base → `89.382` live (`+564` PSOs em gameplay) | **`564 / 564` (`100,0%`)** de acerto `.blob` em jogo (`created_in_play_compiled = 0`, `shader_cache_misses = 0`); menu pronto em **`16,4 – 18,1 s`** (`82.358 – 83.056` pulados via `warm-manifest-v1.bin`); revelou gargalo `D3DSCache` 4 GB (`2.293,0 ms`). |
| **`v1.2.4.1` (Edição Atual — 10 Fases)** | Base acumulada **`12,37 h`** | **`25.893`** → **`30.032` DXILs** (`1,251 GiB`) | **`228.467`** itens → **`166.557` `.blob`s** (`11,59 GiB`, **`+28.742`** inéditos Fases 8–10) | Verificado saudável (`0` corrompidos); `warm-manifest-v1.bin` selado (**`94.492` entradas**, `2,88 MiB`); `D3DSCache` subiu `23,217 → 25,645 GiB` (`+2,428 GiB`); `#2811`/`#2549`/`#2586`/`#2673`/`#2514`/`#2813`, `--cache-unlimited`, Launcher e Save Manager. |

### Comparação Series S vs Series X (`v1.2.3.1`, Ryzen 7 5700X + RTX 5070 Ti, 1440p DLSS Quality + FG 2x)
| Modo | Draws / frame (mediana / máx) | `prep` CPU (mediana / máx) | FPS base (mediana) | Uso GPU (mediana) | VRAM pico |
|---|---:|---:|---:|---:|---:|
| **Xbox Series S** | `1.624` / `4.842` (até `11.320`) | `4,0–7,0 ms` / `18,5 ms` | **`28,1 – 29,0 FPS`** *(cap 30)* | `47% – 66%` | `7,46 GB` |
| **Xbox Series X** | `5.676 – 6.108` / `14.624` | `7,3–8,9 ms` / `37,0 ms` | **`22,4 – 24,8 FPS`** | `63%` *(folga por gargalo CPU)* | `10,84 GB` |

### Resultados Finais Verificados da `v1.2.4.1` (10 Fases)
- **Plano unificado concluído:** **`228.467 / 228.467`** itens (`4.404` chaves em `drawn-pipelines.txt`, `603` iniciais / `2.406` finais em `quad-pipelines.txt`, `25.893` containers DXBC em `created-shaders.bin`, `92.095` registros em `created-pipelines.bin`).
- **Artefatos gerados e validados (`--verify`):** **`166.557` `.blob`s** (`11,59 GiB`, `0` corrompidos, `0` ausentes) + **`30.032` shaders DXIL** (`1,251 GiB`, `0` corrompidos) + **`warm-manifest-v1.bin`** (`94.492` entradas, `3.023.784` bytes).
- **Cache nativo do driver Windows (`%LOCALAPPDATA%\D3DSCache\`):** subiu de `23,217 GiB` para **`25,645 GiB`** (`+2,428 GiB` compilados para `1.2.4.1\bin\larp.exe`).
- *Nota metodológica:* o tempo ativo de processamento dos lotes foi **`3.450 s` (`57m 30s`)**, porém durante o início da Fase 1 havia uma VM rodando em paralelo no host; portanto, esse tempo de relógio não deve ser usado como benchmark limpo de velocidade frente aos `3.570 s` da `v1.2.3`.
