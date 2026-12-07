<#
.SYNOPSIS
    Gerenciador completo de Saves, Slots e Configuracoes do LARP / GTA VI.
    Suporta menu interativo ou subcomandos via CLI.
#>
param(
    [Parameter(Position = 0)]
    [ValidateSet('menu', 'status', 'backup', 'restore', 'slot-list', 'slot-save', 'slot-load', 'slot-new', 'export-portable', 'import-portable', 'reset-config', 'reset-save', 'reset-all')]
    [string]$Action = 'menu',

    [string]$LarpRoot = '',
    [string]$Label = '',
    [string]$Slot = '',
    [string]$Backup = '',
    [ValidateSet('all', 'saves', 'configs')]
    [string]$Mode = 'all',
    [string]$OutZip = '',
    [string]$Zip = '',
    [switch]$Force
)

$ErrorActionPreference = 'Stop'
$TITLE_ID = '7952987A'

function Resolve-LarpRoot {
    param([string]$Candidate)
    if ($Candidate -and (Test-Path -LiteralPath $Candidate)) {
        return (Resolve-Path -LiteralPath $Candidate).Path
    }
    $scriptDir = $PSScriptRoot
    # Se estiver em <LarpRoot>\tools\save-manager\, subir 2 niveis
    $p2 = Split-Path -Parent (Split-Path -Parent $scriptDir)
    if ((Test-Path (Join-Path $p2 'bin\larp.exe')) -or (Test-Path (Join-Path $p2 'options.ini'))) {
        return $p2
    }
    $cwd = (Get-Location).Path
    if ((Test-Path (Join-Path $cwd 'bin\larp.exe')) -or (Test-Path (Join-Path $cwd 'options.ini'))) {
        return $cwd
    }
    throw "Nao foi possivel localizar a pasta raiz do LARP. Informe -LarpRoot <pasta>."
}

$Root = Resolve-LarpRoot -Candidate $LarpRoot
$DataTitleDir = Join-Path $Root "data\$TITLE_ID"
$SavesDir = Join-Path $DataTitleDir 'saves'
$StorageSettingsDir = Join-Path $DataTitleDir 'storage\settings'
$BackupsDir = Join-Path $Root 'backups'
$SlotsDir = Join-Path $Root 'save-slots'

function Test-LarpRunning {
    return $null -ne (Get-Process -Name 'larp' -ErrorAction SilentlyContinue)
}

function Assert-GameStopped {
    if (Test-LarpRunning) {
        throw "larp.exe esta em execucao no momento! Feche o jogo antes de alterar saves ou configuracoes."
    }
}

function Copy-ItemSafe {
    param([string]$Src, [string]$Dst)
    if (Test-Path -LiteralPath $Src) {
        if (Test-Path -LiteralPath $Src -PathType Container) {
            [void][System.IO.Directory]::CreateDirectory($Dst)
            foreach ($dir in Get-ChildItem -LiteralPath $Src -Directory -Recurse -Force) {
                $rel = $dir.FullName.Substring($Src.Length).TrimStart('\', '/')
                [void][System.IO.Directory]::CreateDirectory((Join-Path $Dst $rel))
            }
            foreach ($file in Get-ChildItem -LiteralPath $Src -File -Recurse -Force) {
                $rel = $file.FullName.Substring($Src.Length).TrimStart('\', '/')
                $targetFile = Join-Path $Dst $rel
                [void][System.IO.Directory]::CreateDirectory((Split-Path -Parent $targetFile))
                [System.IO.File]::Copy($file.FullName, $targetFile, $true)
            }
        } else {
            [void][System.IO.Directory]::CreateDirectory((Split-Path -Parent $Dst))
            [System.IO.File]::Copy($Src, $Dst, $true)
        }
        return $true
    }
    return $false
}

function Export-BundleToDir {
    param([string]$TargetDir, [ValidateSet('all', 'saves', 'configs')][string]$Scope = 'all')
    New-Item -ItemType Directory -Force -Path $TargetDir | Out-Null
    $copied = @()

    if ($Scope -in 'all', 'saves') {
        if (Copy-ItemSafe $SavesDir (Join-Path $TargetDir "data\$TITLE_ID\saves")) {
            $copied += "data\$TITLE_ID\saves"
        }
    }
    if ($Scope -in 'all', 'configs') {
        foreach ($rel in @(
            "data\$TITLE_ID\settings.ini",
            "data\$TITLE_ID\menu_style.ini",
            "data\$TITLE_ID\storage\settings",
            "options.ini",
            "controls.ini",
            "game-dir.txt"
        )) {
            if (Copy-ItemSafe (Join-Path $Root $rel) (Join-Path $TargetDir $rel)) {
                $copied += $rel
            }
        }
    }
    $meta = [ordered]@{
        format = 'larp-save-bundle-v1'
        title_id = $TITLE_ID
        created_at = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
        source_root = $Root
        scope = $Scope
        items = $copied
    }
    $meta | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $TargetDir 'bundle-manifest.json') -Encoding UTF8
    return $copied
}

function New-ZipFromDir {
    param([string]$SourceDir, [string]$ZipPath)
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    if (Test-Path -LiteralPath $ZipPath) { Remove-Item -LiteralPath $ZipPath -Force }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ZipPath) | Out-Null
    [System.IO.Compression.ZipFile]::CreateFromDirectory($SourceDir, $ZipPath, [System.IO.Compression.CompressionLevel]::Optimal, $false)
}

function Invoke-Backup {
    param([string]$Tag = '', [ValidateSet('all', 'saves', 'configs')][string]$Scope = 'all')
    New-Item -ItemType Directory -Force -Path $BackupsDir | Out-Null
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    $safeTag = if ($Tag) { ($Tag -replace '[^a-zA-Z0-9._-]', '_') + '-' } else { '' }
    $zipName = "${safeTag}${stamp}.zip"
    $zipPath = Join-Path $BackupsDir $zipName
    $tmp = Join-Path $BackupsDir "_staging_${stamp}_$PID"
    try {
        $copied = Export-BundleToDir -TargetDir $tmp -Scope $Scope
        New-ZipFromDir -SourceDir $tmp -ZipPath $zipPath
        Write-Host "[OK] Backup criado: $zipPath ($([math]::Round((Get-Item -LiteralPath $zipPath).Length / 1KB, 1)) KB, $($copied.Count) grupos)"
        return $zipPath
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    }
}

function Invoke-Restore {
    param([string]$ZipOrIndex, [ValidateSet('all', 'saves', 'configs')][string]$Scope = 'all')
    Assert-GameStopped
    $targetZip = $null
    if (Test-Path -LiteralPath $ZipOrIndex -PathType Leaf) {
        $targetZip = (Resolve-Path -LiteralPath $ZipOrIndex).Path
    } elseif ($ZipOrIndex -match '^\d+$') {
        $list = @(Get-ChildItem -LiteralPath $BackupsDir -Filter '*.zip' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
        $idx = [int]$ZipOrIndex - 1
        if ($idx -lt 0 -or $idx -ge $list.Count) { throw "Indice de backup invalido: $ZipOrIndex" }
        $targetZip = $list[$idx].FullName
    } else {
        $cand = Join-Path $BackupsDir $ZipOrIndex
        if (Test-Path -LiteralPath $cand -PathType Leaf) { $targetZip = $cand }
    }
    if (-not $targetZip) { throw "Backup nao encontrado: $ZipOrIndex" }

    $safety = Invoke-Backup -Tag 'auto-safety-before-restore' -Scope 'all'
    Write-Host "[INFO] Backup de seguranca automatico salvo em: $safety"

    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $tmp = Join-Path $BackupsDir "_restore_$(Get-Date -Format 'yyyyMMdd-HHmmss')_$PID"
    try {
        [System.IO.Compression.ZipFile]::ExtractToDirectory($targetZip, $tmp)
        $restored = 0
        if ($Scope -in 'all', 'saves') {
            $bakSaves = Join-Path $tmp "data\$TITLE_ID\saves"
            if (Test-Path -LiteralPath $bakSaves) {
                if (Test-Path -LiteralPath $SavesDir) { Remove-Item -LiteralPath $SavesDir -Recurse -Force }
                Copy-ItemSafe $bakSaves $SavesDir | Out-Null
                $restored++
            }
        }
        if ($Scope -in 'all', 'configs') {
            foreach ($rel in @(
                "data\$TITLE_ID\settings.ini",
                "data\$TITLE_ID\menu_style.ini",
                "data\$TITLE_ID\storage\settings",
                "options.ini",
                "controls.ini"
            )) {
                $src = Join-Path $tmp $rel
                if (Test-Path -LiteralPath $src) {
                    $dst = Join-Path $Root $rel
                    if ((Test-Path -LiteralPath $dst -PathType Container)) { Remove-Item -LiteralPath $dst -Recurse -Force }
                    Copy-ItemSafe $src $dst | Out-Null
                    $restored++
                }
            }
        }
        Write-Host "[OK] Restaurado de $targetZip ($restored itens aplicados, escopo=$Scope)."
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    }
}

function Show-Status {
    Write-Host "================================================================="
    Write-Host " LARP Save & Config Manager | Pasta ativa: $Root"
    Write-Host "================================================================="
    $running = Test-LarpRunning
    Write-Host "Status do jogo: $(if ($running) { 'EM EXECUCAO (feche antes de alterar)' } else { 'Parado' })"

    Write-Host "`n--- Saves Ativos ($SavesDir) ---"
    if (Test-Path -LiteralPath $SavesDir) {
        $containers = Get-ChildItem -LiteralPath $SavesDir -Recurse -Directory -ErrorAction SilentlyContinue |
            Where-Object { $_.Name -match '~' } |
            Sort-Object LastWriteTime -Descending
        if ($containers.Count -eq 0) { Write-Host "  (nenhum container de save encontrado)" }
        foreach ($c in $containers) {
            $files = @(Get-ChildItem -LiteralPath $c.FullName -Recurse -File -ErrorAction SilentlyContinue)
            $bytes = ($files | Measure-Object -Property Length -Sum).Sum
            $latest = ($files | Sort-Object LastWriteTime -Descending | Select-Object -First 1).LastWriteTime
            Write-Host ("  {0,-42} | {1,8:N1} KB | {2}" -f $c.Name, ($bytes / 1KB), $latest)
        }
    } else {
        Write-Host "  (pasta saves ainda nao existe)"
    }

    Write-Host "`n--- Configuracoes Ativas ---"
    foreach ($f in @(
        (Join-Path $Root 'options.ini'),
        (Join-Path $Root 'controls.ini'),
        (Join-Path $DataTitleDir 'settings.ini'),
        (Join-Path $DataTitleDir 'menu_style.ini'),
        (Join-Path $StorageSettingsDir 'settings.xml')
    )) {
        if (Test-Path -LiteralPath $f) {
            $it = Get-Item -LiteralPath $f
            Write-Host ("  [OK] {0} ({1:N0} B, {2})" -f $f.Substring($Root.Length + 1), $it.Length, $it.LastWriteTime)
        } else {
            Write-Host ("  [--] {0} (ausente / padrao)" -f $f.Substring($Root.Length + 1))
        }
    }

    $iniPath = Join-Path $DataTitleDir 'settings.ini'
    if (Test-Path -LiteralPath $iniPath) {
        Write-Host "`n--- Opcoes F10 nao-padrao em settings.ini ---"
        foreach ($line in Get-Content -LiteralPath $iniPath) {
            $t = $line.Trim()
            if ($t -and -not $t.StartsWith(';') -and -not $t.StartsWith('[') -and -not $t.EndsWith('= default')) {
                Write-Host "  $t"
            }
        }
    }

    Write-Host "`n--- Save Slots ($SlotsDir) ---"
    $slots = @(Get-ChildItem -LiteralPath $SlotsDir -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
    if ($slots.Count -eq 0) { Write-Host "  (nenhum slot criado ainda)" }
    for ($i = 0; $i -lt $slots.Count; $i++) {
        Write-Host ("  [{0}] {1} (atualizado: {2})" -f ($i + 1), $slots[$i].Name, $slots[$i].LastWriteTime)
    }

    Write-Host "`n--- Backups em $BackupsDir (ultimos 10) ---"
    $baks = @(Get-ChildItem -LiteralPath $BackupsDir -Filter '*.zip' -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 10)
    if ($baks.Count -eq 0) { Write-Host "  (nenhum backup .zip ainda)" }
    for ($i = 0; $i -lt $baks.Count; $i++) {
        Write-Host ("  [{0}] {1} ({2:N1} KB, {3})" -f ($i + 1), $baks[$i].Name, ($baks[$i].Length / 1KB), $baks[$i].LastWriteTime)
    }
}

function Invoke-SlotSave {
    param([string]$SlotName)
    if (-not $SlotName -or $SlotName -notmatch '^[a-zA-Z0-9._-]+$') {
        throw "Nome de slot invalido (use letras, numeros, _, -, .): '$SlotName'"
    }
    Assert-GameStopped
    $dst = Join-Path $SlotsDir $SlotName
    if (Test-Path -LiteralPath $dst) {
        $safety = Invoke-Backup -Tag "auto-safety-overwrite-slot-$SlotName" -Scope 'saves'
        Write-Host "[INFO] Safety backup antes de sobrescrever slot: $safety"
        Remove-Item -LiteralPath $dst -Recurse -Force
    }
    $copied = Export-BundleToDir -TargetDir $dst -Scope 'all'
    Write-Host "[OK] Save e configs salvos no slot '$SlotName' ($($copied.Count) grupos)."
}

function Invoke-SlotLoad {
    param([string]$SlotName)
    if (-not $SlotName) { throw "Informe o nome do slot com -Slot" }
    Assert-GameStopped
    $src = Join-Path $SlotsDir $SlotName
    if (-not (Test-Path -LiteralPath $src -PathType Container)) {
        throw "Slot '$SlotName' nao encontrado em $SlotsDir"
    }
    $safety = Invoke-Backup -Tag "auto-safety-before-load-slot-$SlotName" -Scope 'all'
    Write-Host "[INFO] Backup de seguranca automatico salvo em: $safety"

    if (Test-Path -LiteralPath $SavesDir) { Remove-Item -LiteralPath $SavesDir -Recurse -Force }
    $slotSaves = Join-Path $src "data\$TITLE_ID\saves"
    if (Test-Path -LiteralPath $slotSaves) {
        Copy-ItemSafe $slotSaves $SavesDir | Out-Null
    } else {
        New-Item -ItemType Directory -Force -Path $SavesDir | Out-Null
    }
    foreach ($rel in @("data\$TITLE_ID\settings.ini", "data\$TITLE_ID\menu_style.ini", "data\$TITLE_ID\storage\settings", "options.ini", "controls.ini")) {
        $s = Join-Path $src $rel
        if (Test-Path -LiteralPath $s) {
            $d = Join-Path $Root $rel
            if (Test-Path -LiteralPath $d -PathType Container) { Remove-Item -LiteralPath $d -Recurse -Force }
            Copy-ItemSafe $s $d | Out-Null
        }
    }
    Write-Host "[OK] Slot '$SlotName' carregado como save ativo!"
}

function Invoke-SlotNew {
    param([string]$SlotName)
    if (-not $SlotName -or $SlotName -notmatch '^[a-zA-Z0-9._-]+$') {
        throw "Nome de slot invalido: '$SlotName'"
    }
    Assert-GameStopped
    $safety = Invoke-Backup -Tag "auto-safety-before-new-slot-$SlotName" -Scope 'saves'
    Write-Host "[INFO] Backup do progresso anterior: $safety"
    if (Test-Path -LiteralPath $SavesDir) { Remove-Item -LiteralPath $SavesDir -Recurse -Force }
    New-Item -ItemType Directory -Force -Path $SavesDir | Out-Null
    $dst = Join-Path $SlotsDir $SlotName
    New-Item -ItemType Directory -Force -Path $dst | Out-Null
    Export-BundleToDir -TargetDir $dst -Scope 'all' | Out-Null
    Write-Host "[OK] Novo slot limpo '$SlotName' iniciado e ativado! (Save anterior preservado em backup.)"
}

function Invoke-ExportPortable {
    param([string]$TargetZip)
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    if (-not $TargetZip) {
        New-Item -ItemType Directory -Force -Path $BackupsDir | Out-Null
        $TargetZip = Join-Path $BackupsDir "portable-gtavi-save-config-${stamp}.zip"
    }
    $tmp = Join-Path $env:TEMP "larp-portable-${stamp}_$PID"
    try {
        $copied = Export-BundleToDir -TargetDir $tmp -Scope 'all'
        @"
====================================================================
 Pacote Portatil de Save + Configuracoes - LARP / GTA VI
 Criado em: $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
====================================================================

COMO LEVAR PARA OUTRO PC:
1. Copie este arquivo .zip para a pasta raiz do LARP no outro PC (ex: ...\1.2.4.1\).
2. Feche o jogo (larp.exe nao pode estar aberto).
3. Rode Manage-Saves.cmd -> escolha "Importar pacote portatil (.zip)"
   OU via terminal:
   Manage-Saves.cmd import-portable -Zip ".\portable-gtavi-save-config-${stamp}.zip"
4. Caso a pasta do jogo no outro PC seja em outro disco/caminho, ajuste game-dir.txt
   ou rode configure.cmd na nova maquina (nao copie game-dir.txt se o caminho mudou!).

Conteudo incluido: $($copied -join ', ')
"@ | Set-Content -LiteralPath (Join-Path $tmp 'LEIA-ME-PORTATIL.txt') -Encoding UTF8
        New-ZipFromDir -SourceDir $tmp -ZipPath $TargetZip
        Write-Host "[OK] Pacote portatil criado em: $TargetZip ($([math]::Round((Get-Item -LiteralPath $TargetZip).Length / 1KB, 1)) KB)"
    } finally {
        if (Test-Path -LiteralPath $tmp) { Remove-Item -LiteralPath $tmp -Recurse -Force }
    }
}

function Invoke-Reset {
    param([ValidateSet('configs', 'saves', 'all')][string]$What)
    Assert-GameStopped
    $safety = Invoke-Backup -Tag "auto-safety-before-reset-$What" -Scope 'all'
    Write-Host "[INFO] Backup automatico criado antes de redefinir: $safety"
    if ($What -in 'saves', 'all') {
        if (Test-Path -LiteralPath $SavesDir) {
            Remove-Item -LiteralPath $SavesDir -Recurse -Force
        }
        New-Item -ItemType Directory -Force -Path $SavesDir | Out-Null
        Write-Host "[OK] Pasta de saves limpa ($SavesDir)."
    }
    if ($What -in 'configs', 'all') {
        foreach ($rel in @("data\$TITLE_ID\settings.ini", "data\$TITLE_ID\menu_style.ini", "data\$TITLE_ID\storage\settings", "controls.ini")) {
            $p = Join-Path $Root $rel
            if (Test-Path -LiteralPath $p) {
                Remove-Item -LiteralPath $p -Recurse -Force
            }
        }
        $optIni = Join-Path $Root 'options.ini'
        @"
; What series-x.cmd and series-s.cmd start the game with: read at each launch.
frame_rate = 60
stream_budget = default
"@ | Set-Content -LiteralPath $optIni -Encoding UTF8
        Write-Host "[OK] Configuracoes F10, controles e XML redefinidas para o padrao (options.ini: frame_rate=60)."
    }
}

switch ($Action) {
    'status' { Show-Status }
    'backup' { $null = Invoke-Backup -Tag $Label -Scope $Mode }
    'restore' {
        if (-not $Backup) { throw "Informe -Backup <caminho_ou_indice>" }
        Invoke-Restore -ZipOrIndex $Backup -Scope $Mode
    }
    'slot-list' {
        $slots = @(Get-ChildItem -LiteralPath $SlotsDir -Directory -ErrorAction SilentlyContinue | Sort-Object Name)
        if ($slots.Count -eq 0) { Write-Host "Nenhum slot em $SlotsDir" }
        else { $slots | ForEach-Object { Write-Host "  $($_.Name) ($($_.LastWriteTime))" } }
    }
    'slot-save' { Invoke-SlotSave -SlotName $Slot }
    'slot-load' { Invoke-SlotLoad -SlotName $Slot }
    'slot-new' { Invoke-SlotNew -SlotName $Slot }
    'export-portable' { Invoke-ExportPortable -TargetZip $OutZip }
    'import-portable' {
        if (-not $Zip) { throw "Informe -Zip <caminho>" }
        Invoke-Restore -ZipOrIndex $Zip -Scope $Mode
    }
    'reset-config' { Invoke-Reset -What 'configs' }
    'reset-save' { Invoke-Reset -What 'saves' }
    'reset-all' { Invoke-Reset -What 'all' }
    'menu' {
        while ($true) {
            Write-Host ""
            Show-Status
            Write-Host "`n================ MENU SAVE & CONFIG MANAGER ================"
            Write-Host "  1) Criar Backup completo agora (saves + configs)"
            Write-Host "  2) Exportar Pacote Portatil (.zip pronto p/ outro PC)"
            Write-Host "  3) Restaurar de um Backup existente (por numero ou caminho)"
            Write-Host "  4) Importar Pacote Portatil (.zip de outro PC)"
            Write-Host "  5) Salvar progresso atual em um Slot nomeado"
            Write-Host "  6) Trocar para outro Slot salvo"
            Write-Host "  7) Iniciar um Slot NOVO zerado (salva backup antes)"
            Write-Host "  8) Redefinir apenas Configuracoes (F10 + controls.ini + XML)"
            Write-Host "  9) Redefinir apenas Save atual (zera saves/ com backup)"
            Write-Host "  0) Sair"
            $choice = Read-Host "`nEscolha uma opcao"
            try {
                switch ($choice.Trim()) {
                    '1' {
                        $tag = Read-Host "Etiqueta opcional (Enter = sem etiqueta)"
                        $null = Invoke-Backup -Tag $tag -Scope 'all'
                    }
                    '2' { $null = Invoke-ExportPortable -TargetZip '' }
                    '3' {
                        $idx = Read-Host "Numero do backup na lista acima (ou caminho completo .zip)"
                        $sc = Read-Host "Escopo [all / saves / configs] (Enter = all)"
                        if (-not $sc) { $sc = 'all' }
                        Invoke-Restore -ZipOrIndex $idx -Scope $sc
                    }
                    '4' {
                        $zp = Read-Host "Caminho do arquivo .zip portatil"
                        Invoke-Restore -ZipOrIndex $zp.Trim('"') -Scope 'all'
                    }
                    '5' {
                        $sn = Read-Host "Nome do slot para salvar (ex: campanha-principal)"
                        Invoke-SlotSave -SlotName $sn
                    }
                    '6' {
                        $sn = Read-Host "Nome do slot para carregar"
                        Invoke-SlotLoad -SlotName $sn
                    }
                    '7' {
                        $sn = Read-Host "Nome do novo slot zerado (ex: novo-teste)"
                        Invoke-SlotNew -SlotName $sn
                    }
                    '8' {
                        $cf = Read-Host "Confirma redefinir configuracoes? (digite SIM)"
                        if ($cf -eq 'SIM') { Invoke-Reset -What 'configs' }
                    }
                    '9' {
                        $cf = Read-Host "Confirma zerar a pasta saves/? (digite SIM)"
                        if ($cf -eq 'SIM') { Invoke-Reset -What 'saves' }
                    }
                    '0' { return }
                    default { Write-Host "[AVISO] Opcao invalida." }
                }
            } catch {
                Write-Host "[ERRO] $($_.Exception.Message)" -ForegroundColor Red
            }
        }
    }
}
