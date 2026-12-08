# LARP — Edição Pessoal Otimizada (`v1.2.4.3`)

**[English](README.md)** · **Português (BR)** · **[README Original do LARP v1.2.4](readme.larp.md)**

> [!NOTE]
> **Versão pessoal para Windows NVIDIA** ajustada para `Ryzen 7 5700X` + `RTX 5070 Ti 16 GB` + `64 GB RAM` + `Windows 11`. Inclui Launcher gráfico multilíngue (com controles DualSense/PS5 e Prioridade Alta CPU), Gerenciador Gráfico de Saves/Checkpoints, pré-compilador offline (10 fases), telemetria NVML e correção de cache NVIDIA. **Sem garantia de suporte** para outros PCs ou GPUs AMD/Intel.

---

## Como Instalar e Jogar (5 Passos Simples)

### Passo 1 — Instale o Python 64 bits
Baixe o **Python 3.10+ (Windows installer 64-bit)** em [python.org](https://www.python.org/downloads/windows/).
- Marque **"Add python.exe to PATH"** na parte de baixo antes de instalar.
- **Instale a versão 64-bit** (não use 32-bit).

### Passo 2 — Baixe e Extraia
Baixe `larp-v1.2.4.3-personal-edition-windows.zip` na aba **Releases** e extraia em uma pasta limpa (ex.: `D:\Games\GTA6\larp-1.2.4.3\`).
- Mantenha cada versão em sua própria pasta (`cache\` e `data\` ficam 100% isolados nela).

> [!TIP]
> **Atualizando de uma versão anterior?**
> - **Da `v1.2.4.1` ou `v1.2.4.2` (deste fork):** **Não precisa recompilar shaders!** Feche o jogo, faça um Backup Rápido antes e extraia a `v1.2.4.3` por cima da sua pasta (substituindo `bin\`, `tools\`, `locales\`, `*.cmd`, `*.py`). Sua pasta `data\` (saves/configs) e `cache\` (245k `.blob`s) ficam 100% preservados (só o 1º boot leva ~15 s extras para re-selar o `warm-manifest-v1.bin`).
> - **Do LARP Stock `v1.2.4` ou da `v1.2.3.x`:** Comece em uma **pasta limpa**, traga seus saves pelo **`Manage-Saves.cmd`** (*Exportar Portátil `.zip`* → *Importar `.zip`*) e rode a pré-compilação de 10 fases uma vez.

### Passo 3 — Abra o `Larp-Launcher.cmd`
Dê dois cliques em **`Larp-Launcher.cmd`** dentro da pasta extraída.
- Ele detecta o idioma do Windows automaticamente (`Português (BR)`, `English`, `Español`).

### Passo 4 — Siga a ordem 1 → 2 → 3 dentro do Launcher
1. **Pasta do Jogo:** Clique em **"Selecionar pasta..."** e escolha a pasta que contém `game_scarlett_master.exe` e `shaders.rpf`.
2. **Correções do Ambiente:**
   - Se **`blake3`** aparecer ausente, clique em **"Instalar blake3 (pip)"**.
   - *(Somente NVIDIA)* Clique em **"Corrigir Limite 4 GB + Heap (Admin)"** uma vez e aceite o UAC.
3. **Pré-Compilação Offline:** Deixe o Tamanho do Lote em **`Auto`** e clique em **"Pré-Compilar Tudo (10 Fases)"**.
   - Aguarde concluir (você pode **Pausar / Retomar** quando quiser, ou fechar a janela deixando compilar em segundo plano).

### Passo 5 — Jogue
Clique em **Jogar — Xbox Series X** (recomendado na RTX 5070 Ti) ou **Jogar — Xbox Series S**.

---

## Configuração Recomendada (RTX 5070 Ti, 1440p)

| Opção | Valor Recomendado | Por quê |
|---|---|---|
| **Console** | **Xbox Series X** *(ou Series S para menos VRAM/60 Hz)* | Entrega o mesmo FPS do Series S na `v1.2.4.2` com visual muito superior (`~8,2–9,4 GB` VRAM). |
| **Resolução + Upscaler** | **`2560x1440` + `DLSS Quality`** *(ou `4K` + `DLSS Performance`)* | Reflexos na água e vidros 100% limpos (`~76–80 FPS` exibidos com MFG 3x). |
| **Frame Gen & Reflex** | **`DLSS 3x`** *(ou `2x` em tela 60 Hz)* + **`Reflex Boost`** | Fluidez máxima sem distorção nas bordas. |
| **Ray Tracing / Extras (`F10`)** | Deixe em **`default`** (`motion_blur = off`) | Reduzir RT **não dá ganho de FPS** no 5700X (gargalo CPU) e só piora o visual. |

> [!WARNING]
> **Não use `upscaler_mode = ultra quality` em `2560x1440`** ([Issue #1811](https://github.com/larpcity/larp/issues/1811)): capturas DX12 comprovam blocos escuros pixelados nos reflexos de água e vidro mesmo com Frame Gen desligado. Use **`Quality`** (1440p) ou **`Performance`** (4K).

---

## Problemas Comuns & Solução Rápida

- **Erro de `blake3` mesmo após `pip install blake3`:** Rode no Prompt de Comando para instalar no interpretador ativo:
  ```bat
  python -m pip install --upgrade blake3
  ```
- **`MemoryError` na pré-compilação:** Desinstale o Python 32-bit e instale o **Python 64-bit** em [python.org](https://www.python.org/downloads/windows/).
- **FPS travado em `20 FPS` (50 ms) com `FG 3x`:** A resolução do jogo está maior que a do monitor/Parsec (ativando VSync 60 Hz). Deixe a resolução do jogo ≤ à do monitor ou use `FG 2x` em telas 60 Hz.
- **SSD Externo / Windows To Go mudou a letra do drive:** Apenas abra normalmente — `launch.ps1`, pré-compilador e Launcher detectam a nova letra e corrigem o `game-dir.txt` sozinhos.

---

## Saves, Checkpoints & Troca de PC

Abra o novo **Gerenciador Gráfico de Saves & Checkpoints** (tema escuro) pela Seção 4 do **`Larp-Launcher.cmd`** ou dando duplo clique em **`Manage-Saves.cmd`**:
- **Checkpoints em 1 Clique (Modo Baderna):** crie um checkpoint nomeado antes de testar/fazer baderna e volte com 1 clique (modo *Só Saves* por padrão, preservando suas configs F10 e criando backup automático antes).
- **Exportar / Importar `.zip` Portátil:** leve saves + configurações F10 + controles para outro PC preservando o `game-dir.txt` local.

---

## Detalhes Técnicos & Benchmarks *(Clique para Expandir)*

<details>
<summary><strong>1. Otimizações de CPU, Memória e GPU + PRs Integrados</strong></summary>

### Base Upstream `v1.2.4` (`00af3db5`) + `upstream/main` (`7c24b49b`)
- **Tradução de shaders ([PR #2233](https://github.com/larpcity/larp/pull/2233)):** tradução `larp-shader` 27% mais rápida em wave32.
- **Warm Manifest ([PR #2007](https://github.com/larpcity/larp/pull/2007)):** `warm-manifest-v1.bin` pula PSOs com `.blob` válido em ~60 ms no startup.
- **Caminhos quentes de CPU ([PR #1448](https://github.com/larpcity/larp/pull/1448), [PR #1557](https://github.com/larpcity/larp/pull/1557), [PR #1230](https://github.com/larpcity/larp/pull/1230)):** `execute_own` sem alocações, elisão de barreira redundante de backbuffer, deduplicação de estado fixo D3D12 e descarte de command lists vazias.
- **Memória / VRAM / Saves ([PR #2014](https://github.com/larpcity/larp/pull/2014), [PR #1716](https://github.com/larpcity/larp/pull/1716), [PR #1717](https://github.com/larpcity/larp/pull/1717), [PR #1760](https://github.com/larpcity/larp/pull/1760), [PR #2537](https://github.com/larpcity/larp/pull/2537)):** heaps compartilhados para cópias pequenas, detile/tile alinhado à linha de cache, estabilidade de VRAM, segurança em realocação de blocos grandes e recuperação de saves no `XGameSave`.

### Melhorias Sempre Ativas na `v1.2.4.3`
- **Novidades da `v1.2.4.3` (zero invalidação do cache de shaders em relação à `v1.2.4.2`):**
  - 8 commits de CPU/perf do upstream: trava de `lod_scale` por frame ([PR #1937](https://github.com/larpcity/larp/pull/1937)), bypass opcional de reverb DSP na CPU `LARP_DSP_REVERB=0` ([PR #2023](https://github.com/larpcity/larp/pull/2023)), `copyback` ([PR #2226](https://github.com/larpcity/larp/pull/2226)) e `bufobj` ([PR #2338](https://github.com/larpcity/larp/pull/2338)) sem alocações temporárias, compactação in-place em `draw`, retenção de buffer em `dstorage` e drive mask sem lock em `hle/files`.
  - **Suporte a aumentar `--stream-budget`** (`pager.rs`): valores explícitos de `stream_budget` (ex.: `6236` ou `8000` MB em GPUs de 16 GB) agora podem **elevar** o Series S acima do limite original de `3.977 MB` (com trava segura pela arena virtual e VRAM).
  - **Launcher & UX:** Gerenciador Gráfico de Saves/Checkpoints (`manage_saves_gui.py`), controles DualSense PS5 (Adaptive Triggers `off`/`weak`/`medium`/`strong` mantendo haptics/touchpad/lightbar), Prioridade Alta na CPU (só no jogo), trava contra cliques duplos e telemetria NVML + PDH sem spawn a cada 5s (`logs\sessions\*-hw.csv`).
- **CPU:** Caches sem lock `TRACK_TLS` (512) / `SHADOW_TLS` (64) em `subrender.rs`, `HostList::stated_many`, `HostList::keep_pair` e leitura TTAS em `pipeline::bound()`.
- **GPU / Visual / VRAM:** `GPU settle` antes de realocar no reset ([PR #2785](https://github.com/larpcity/larp/pull/2785)), correção de objetos pretos/piscando em NVIDIA ([Issue #433](https://github.com/larpcity/larp/issues/433) / [PR #2811](https://github.com/larpcity/larp/pull/2811)), sombras quadriculadas wave32 ([PR #2549](https://github.com/larpcity/larp/pull/2549) + [PR #2586](https://github.com/larpcity/larp/pull/2586)), sanitização DLSS/NIS ([PR #2111](https://github.com/larpcity/larp/pull/2111), [PR #1416](https://github.com/larpcity/larp/pull/1416), [PR #1558](https://github.com/larpcity/larp/pull/1558)), salvamento garantido de cache ([PR #2514](https://github.com/larpcity/larp/pull/2514)) e estabilidade ([PR #709](https://github.com/larpcity/larp/pull/709), [PR #2288](https://github.com/larpcity/larp/pull/2288)).
- **Limite de 4 GB NVIDIA ([Issue #2512](https://github.com/larpcity/larp/issues/2512)):** detecção NvAPI `0x00AC8497` + fix em 1 clique `nv-profile --mb 2048 --cache-unlimited` (`Set-NVIDIA-Unlimited-Cache-RunAsAdmin.cmd`).
- **Revertidos / Opcionais após testes reais:**
  - [PR #2650](https://github.com/larpcity/larp/pull/2650) foi **revertido** porque dividir `DLSSG.MvecScaleX/Y` quebrava os vetores de movimento em pixels do NGX nativo (distorção nas bordas).
  - Flags experimentais (`LARP_FRAME_STATS`, `LARP_TIMER_RES_500US`, `LARP_SHORT_SLEEP_US` do [PR #2813](https://github.com/larpcity/larp/pull/2813), `LARP_ASYNC_PIPELINES` do [PR #2673](https://github.com/larpcity/larp/pull/2673), `LARP_OPT_SHADOW_CACHE`, `LARP_COPY_MEMO`, `LARP_TEXTURE_AT_CACHE`, `LARP_DESCRIPTOR_STRIPES`) vêm **DESLIGADAS por padrão** em `bin\launch.ps1` (comentadas para testes A/B isolados), pois ligadas juntas geravam contenção SMT/L2 (`-9,4%` a `-30%` FPS em 8C/16T).

</details>

<details>
<summary><strong>2. Guia Avançado (CLI) & Compatibilidade com LARP Oficial (Stock v1.2.4)</strong></summary>

### Por que Pré-Compilar em 10 Fases
A engenharia reversa de `shaders.rpf` (`tools/pso-precompiler/inspect_rpf9_pso.py`) extrai `25.893` containers DXBC `SGD5` e mapeia **`25.450 / 25.471` (`99,92%`)** dos PSOs gráficos `PS09` da Rockstar de volta aos pares exatos de shaders offline, além de canonicalizar padding D3D12 (`13,6% → 81,8%` recall em Mesh+Pixel, `100%` em Mesh-only).

### Comandos CLI (`tools/pso-precompiler/`)
- **10 fases completas + selagem:** `python run_v123_compiler.py series-x --exe bin\larp.exe --batch-size auto`
- **Verificar / Reparar:** `--verify` (checagem rápida de cabeçalhos), `--verify-hash` (BLAKE3 completo), `--repair` (remove corrompidos e recompila só faltantes).
- **Opções:** `--batch-size <auto|4096|8192|16384|32768|65536|max>`, `--preview`, `--rebuild`, `--reset-progress`, `--wipe-cache`, `--unseen-only`, `--no-ui`.

### Compatibilidade com LARP Original (`v1.2.4` Stock)
- **`run_v123_compiler.py`, `Larp-Launcher.cmd` e `Manage-Saves.cmd` funcionam 100% no `v1.2.4` oficial** (usam `LARP_PRELOAD=1` + `LARP_PIPELINE_CACHE_DIR` oficiais e leem `bin\launch.ps1` automaticamente).
- No stock `v1.2.4`, defina *Tamanho do Cache de Shader = Ilimitado* manualmente no Painel NVIDIA (o binário oficial não tem `--cache-unlimited`).
- **Nunca misture caches `.blob` do stock `v1.2.4` com a `v1.2.4.2`**: correções de tradução DXIL ([PR #2811](https://github.com/larpcity/larp/pull/2811), [PR #2549](https://github.com/larpcity/larp/pull/2549), [PR #2586](https://github.com/larpcity/larp/pull/2586)) alteram hashes e o Windows separa `%LOCALAPPDATA%\D3DSCache\` por caminho de `.exe`.

</details>

<details>
<summary><strong>3. Benchmarks, Comparativo de Versões & "Ele está CPU-Bound?"</strong></summary>

### Benchmarks Determinísticos (`v1.2.4.2`, Ryzen 7 5700X + RTX 5070 Ti 16 GB, `0` PSOs descartados / `0` erros)
| Teste | Configuração | FPS Base (Exibido) | Med / p95 / p99 / Máx (ms) | `prep` CPU | GPU % | VRAM | Conclusão |
|---|---|---:|---|---:|---:|---:|---|
| `C1` | SX `1440p` `DLSS Quality` `FG Off` (Heap 512 MiB) | **29,47** | `31,8 / 42,3 / 51,8 / 282,1` | 6,28 ms | 66% | 8,3 GB | Baseline |
| `D1` | SX `1440p` `DLSS Quality` `FG Off` (**Heap 2048 MiB**) | **29,47** | **`32,4 / 40,0 / 43,6 / 205,6`** | 6,37 ms | 67% | 8,2 GB | **Heap 2048 MiB cortou p99 em `-15,8%` e pico máx em `-27,1%`** |
| `C3` | SX + `LARP_KEEP_GRAPHICS_PIPELINES=1` | 25,03 | `38,2 / 50,1 / 56,4 / 284,2` | 7,22 ms | 56% | 8,3 GB | **Regressão de `-15%` e boot 2× mais lento em 8C/16T** |
| `C5` | SX + RT Low (`bvh=low`, `rt_*=low/off`) | 27,65 | `34,7 / 44,5 / 48,1 / 202,5` | 6,53 ms | 62% | 8,2 GB | Sem ganho de FPS (gargalo CPU), piora visual |
| `C6` | SX + 4 toggles TLS/cache ligados | 26,70 | `36,1 / 45,9 / 49,6 / 323,0` | 6,53 ms | 61% | 8,3 GB | **Regressão de `-9,4%` em 8C/16T** |
| `C7` | **Series S** `1440p` `DLSS Quality` `FG Off` | 28,37 | `34,1 / 42,6 / 45,3 / 188,5` | 6,10 ms | 60% | 7,5 GB | Limpo, ~840 MB menos VRAM |
| `C8` | SX `1440p` `Ultra Quality` + Preset `K` + `MFG 3x` | 26,83 (~80,5) | `35,9 / 45,6 / 48,5 / 358,9` | 6,48 ms | 67% | 9,0 GB | **NÃO USE: reflexos quadriculados ([Issue #1811](https://github.com/larpcity/larp/issues/1811))** |
| `FINAL` | SX `1440p` `DLSS Quality` `M` + `MFG 3x` + `Reflex Boost` | **25,42 (~76,3)** | `40,2 / 46,6 / 49,0 / 180,7` | 6,77 ms | 68% | 8,8 GB | **Melhor perfil universal SX+SS (100% limpo)** |
| `D3` | SX **4K** `DLSS Performance` `M` + `MFG 3x` + `Reflex Boost` | **26,88 (~80,6)** | `35,9 / 45,9 / 48,3 / 223,6` | 6,87 ms | 76% | 9,6 GB | **Melhor supersampling 4K→1440p em SX (100% limpo)** |

### Evolução das Versões (`17+` Sessões Registradas)
| Versão | Estabilidade | Destaques |
|---|---|---|
| **`v1.1.12` / `v1.2.0`** | `29` / `8` linhas de crash | Catálogos orgânicos iniciais (`19.064` shaders / `88.744` PSOs); espera fria de `1.175 s` sem warm manifest. |
| **`v1.2.3` / `v1.2.3.1`** | `100%` acerto `.blob` (`564/564`), 1 crash em 5h | Primeiro pré-compilador 7 fases (`160.496` `.blob`s); expôs travadas de 1,6–3,3 s do limite 4 GB NVIDIA. |
| **`v1.2.4.1`** | `0` crashes, `0` PSOs descartados | Pré-compilador 10 fases (`231.500+` `.blob`s, `warm-manifest` `94,5k`); `launch.ps1` inicial c/ 10 flags caiu `< 20 FPS` em 8k–13k draws. |
| **`v1.2.4.2`** | `0` crashes, `0` avisos, `0` PSOs descartados | `launch.ps1` limpo (`prep` CPU `10–17%` mais rápido que `1.2.3.1`), revert do [PR #2650](https://github.com/larpcity/larp/pull/2650) (FG limpo), `-1,5 GB` VRAM, fixes PS09/multi-scope/`observed_le`/`blake3`. |
| **`v1.2.4.3` (Atual)** | **`0` crashes, `0` avisos, `0` PSOs descartados** | 8 commits de CPU do upstream (`+11,5%` FPS e `-31,7%` `prep` CPU em cenas pesadas `10k+` draws no SX), suporte a subir `stream_budget` no Series S, Gerenciador Gráfico de Saves, controles DualSense, Prioridade Alta e telemetria NVML. |

### FAQ: "Ele está CPU-Bound?" (Por que CPU % e GPU % ficam abaixo de 100%?)
**Sim — gargalo de CPU no *caminho crítico* (2 a 4 threads principais), não em todos os 16 threads.**
- Em um CPU 8C/16T, 2–4 threads em 100% (loop do jogo + gravação D3D12/`ExecuteCommandLists`) mostram apenas ~25–45% no Gerenciador de Tarefas enquanto a RTX 5070 Ti fica esperando em ~60–68%.
- Prova: baixar RT (`C5`) não subiu FPS; saturar SMT (`C3`/`C6`) derrubou imediatamente o uso da GPU e o FPS.

</details>

<details>
<summary><strong>4. Créditos, Contribuidores Indiretos & PRs / Issues de Referência</strong></summary>

Esta edição pessoal se apoia diretamente nos mantenedores e colaboradores do repositório oficial **[`larpcity/larp`](https://github.com/larpcity/larp)**:

- **Issues:** [larpcity/larp#433](https://github.com/larpcity/larp/issues/433) (user-data obsoleto NVIDIA), [larpcity/larp#1811](https://github.com/larpcity/larp/issues/1811) (artefatos de reflexo >2/3 de escala), [larpcity/larp#2512](https://github.com/larpcity/larp/issues/2512) (limite global de 4 GB do cache NVIDIA).
- **Pull Requests:** [larpcity/larp#709](https://github.com/larpcity/larp/pull/709), [larpcity/larp#1230](https://github.com/larpcity/larp/pull/1230), [larpcity/larp#1416](https://github.com/larpcity/larp/pull/1416), [larpcity/larp#1448](https://github.com/larpcity/larp/pull/1448), [larpcity/larp#1557](https://github.com/larpcity/larp/pull/1557), [larpcity/larp#1558](https://github.com/larpcity/larp/pull/1558), [larpcity/larp#1716](https://github.com/larpcity/larp/pull/1716), [larpcity/larp#1717](https://github.com/larpcity/larp/pull/1717), [larpcity/larp#1760](https://github.com/larpcity/larp/pull/1760), [larpcity/larp#1937](https://github.com/larpcity/larp/pull/1937), [larpcity/larp#2007](https://github.com/larpcity/larp/pull/2007), [larpcity/larp#2014](https://github.com/larpcity/larp/pull/2014), [larpcity/larp#2023](https://github.com/larpcity/larp/pull/2023), [larpcity/larp#2111](https://github.com/larpcity/larp/pull/2111), [larpcity/larp#2226](https://github.com/larpcity/larp/pull/2226), [larpcity/larp#2233](https://github.com/larpcity/larp/pull/2233), [larpcity/larp#2288](https://github.com/larpcity/larp/pull/2288), [larpcity/larp#2338](https://github.com/larpcity/larp/pull/2338), [larpcity/larp#2514](https://github.com/larpcity/larp/pull/2514), [larpcity/larp#2537](https://github.com/larpcity/larp/pull/2537), [larpcity/larp#2549](https://github.com/larpcity/larp/pull/2549), [larpcity/larp#2586](https://github.com/larpcity/larp/pull/2586), [larpcity/larp#2650](https://github.com/larpcity/larp/pull/2650) *(testado e revertido)*, [larpcity/larp#2673](https://github.com/larpcity/larp/pull/2673), [larpcity/larp#2785](https://github.com/larpcity/larp/pull/2785), [larpcity/larp#2811](https://github.com/larpcity/larp/pull/2811), [larpcity/larp#2813](https://github.com/larpcity/larp/pull/2813).

</details>
