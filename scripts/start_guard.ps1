# start_guard.ps1 -- 起服门（2026-11-29 用户令：每次起服必须对照契约并报告差异）
#
# 规矩（用户原话）：
#   - 每次起服挤在一个专门地方（唯一契约表 evidence\starts\start_contract.json + 台账 start_ledger.jsonl）
#   - 每次起服必须看、必须对照
#   - 绝对严禁随意起服造成实验环境错误
#   - 每次起服与上次起服的差异、为什么不同，必须报告
#
# 行为（2026-12-12 用户令修订：两级处置）：
#   1. 与契约逐项比对（env + cli + flags），按两级处置：
#      - 安全关键项（$safetyEnv，源自 2026-11-29 C7_LAZY 静默回退事故）**缺失/未设** -> exit 2 拒绝起服
#        （判据不是"等于契约值"：池联动值如 1800→1920 属正常参数选择，只提醒）
#      - 其余任何差异（参数/硬件/环境）-> 打印提醒 + 台账留痕，不拦截
#        （不同机器硬件配置不同，契约不得锁死参数自由）
#   2. 与上一次起服（台账最后一行）比对，打印差异
#   3. 打印一张对照表（契约 / 上次 / 本次）
#   4. 通过后写台账（append-only）
param(
    [string]$Tag = 'adhoc',
    [string]$Exe = '',
    [string[]]$CliArgs = @(),
    [string]$EnvJson = '',        # {"KEY":"VAL",...} 本次实际生效的 env 快照
    [string]$DiffReason = '',     # 与契约不同时必填：为什么不同
    [switch]$NoLedger,            # 只对照不落台账（自检用）
    [switch]$Dump                 # 额外打印本次完整 env/argv（人工对两路一致性用）
)
# 2026-12-14：钉住模块路径——若父进程是 pwsh7，5.1 子进程会继承其 PSModulePath，
#   导致写台账时 Get-FileHash CommandNotFound -> ErrorActionPreference=Stop 抛错 -> exit 1
#   （用户端表现为"契约门异常(exit=1)"）。必须在脚本最顶、任何 cmdlet 之前执行。
$env:PSModulePath = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\Modules"
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
$contractPath = Join-Path $root 'evidence\starts\start_contract.json'
$ledgerPath = Join-Path $root 'evidence\starts\start_ledger.jsonl'
if (-not (Test-Path -LiteralPath $contractPath)) { Write-Output ('START-GUARD FAILED: 契约表缺失 -> ' + $contractPath); exit 3 }

$contract = Get-Content -LiteralPath $contractPath -Raw -Encoding UTF8 | ConvertFrom-Json
$cEnv = @{}; foreach ($p in $contract.env.PSObject.Properties) { $cEnv[$p.Name] = [string]$p.Value }
$cCli = @{}; foreach ($p in $contract.cli.PSObject.Properties) { $cCli[$p.Name] = [string]$p.Value }
$cFlags = @($contract.flags)

# ---- 本次 env 快照 ----
$eEnv = @{}
if ($EnvJson -and $EnvJson.Trim() -ne '') {
    $obj = $EnvJson | ConvertFrom-Json
    foreach ($p in $obj.PSObject.Properties) { $eEnv[$p.Name] = [string]$p.Value }
}

# ---- 本次 argv 归一化（同名取最后一次，与引擎"后者胜"一致）----
$eCli = @{}; $eFlags = @()
for ($i = 0; $i -lt $CliArgs.Count; ++$i) {
    $a = $CliArgs[$i]
    if ($a -like '--*') {
        if ($i + 1 -lt $CliArgs.Count -and $CliArgs[$i + 1] -notlike '--*') { $eCli[$a] = [string]$CliArgs[$i + 1]; ++$i }
        else { $eFlags += $a }
    }
}

# ---- 与契约比对 ----
$envKeys = @($cEnv.Keys + $eEnv.Keys | Sort-Object -Unique)
$cliKeys = @($cCli.Keys + $eCli.Keys | Sort-Object -Unique)
$flagsAll = @($cFlags + $eFlags | Sort-Object -Unique)
$diffs = @()
foreach ($k in $envKeys) {
    $c = if ($cEnv.ContainsKey($k)) { $cEnv[$k] } else { '<未定义>' }
    $n = if ($eEnv.ContainsKey($k)) { $eEnv[$k] } else { '<未设>' }
    if ($c -ne $n) { $diffs += [pscustomobject]@{ Kind = 'env'; Item = $k; Contract = $c; Now = $n } }
}
foreach ($k in $cliKeys) {
    $c = if ($cCli.ContainsKey($k)) { $cCli[$k] } else { '<未定义>' }
    $n = if ($eCli.ContainsKey($k)) { $eCli[$k] } else { '<未传>' }
    if ($c -ne $n) { $diffs += [pscustomobject]@{ Kind = 'cli'; Item = $k; Contract = $c; Now = $n } }
}
foreach ($f in $flagsAll) {
    $inC = $cFlags -contains $f; $inE = $eFlags -contains $f
    if ($inC -ne $inE) { $diffs += [pscustomobject]@{ Kind = 'flag'; Item = $f; Contract = $(if ($inC) { 'on' } else { 'off' }); Now = $(if ($inE) { 'on' } else { 'off' }) } }
}

# ---- 与上次起服比对 ----
$last = $null
if (Test-Path -LiteralPath $ledgerPath) {
    $lines = @(Get-Content -LiteralPath $ledgerPath -Encoding UTF8 | Where-Object { $_.Trim() -ne '' })
    if ($lines.Count -gt 0) { try { $last = $lines[-1] | ConvertFrom-Json } catch { $last = $null } }
}

Write-Output '================ START-GUARD 对照表 ================'
if ($Dump) {
    Write-Output ('DUMP-ENV: ' + ($eEnv | ConvertTo-Json -Compress -Depth 3))
    Write-Output ('DUMP-CLI: ' + ($eCli | ConvertTo-Json -Compress -Depth 3))
    Write-Output ('DUMP-FLAGS: ' + (($eFlags | Sort-Object) -join ' '))
}
if ($last) {
    Write-Output ('上次起服: ' + $last.ts + '  tag=' + $last.tag + '  exe_sha16=' + $last.exe_sha16)
} else {
    Write-Output '上次起服: (无台账，这是第一台)'
}
$lastRev = @()
if ($last) {
    $lEnv = @{}; foreach ($p in $last.env.PSObject.Properties) { $lEnv[$p.Name] = [string]$p.Value }
    foreach ($k in $envKeys) {
        $lv = if ($lEnv.ContainsKey($k)) { $lEnv[$k] } else { '<未设>' }
        $nv = if ($eEnv.ContainsKey($k)) { $eEnv[$k] } else { '<未设>' }
        if ($lv -ne $nv) { $lastRev += ('env ' + $k + ': ' + $lv + ' -> ' + $nv) }
    }
    $lCli = @{}; foreach ($p in $last.argv.PSObject.Properties) { $lCli[$p.Name] = [string]$p.Value }
    foreach ($k in $cliKeys) {
        $lv = if ($lCli.ContainsKey($k)) { $lCli[$k] } else { '<未传>' }
        $nv = if ($eCli.ContainsKey($k)) { $eCli[$k] } else { '<未传>' }
        if ($lv -ne $nv) { $lastRev += ('cli ' + $k + ': ' + $lv + ' -> ' + $nv) }
    }
}
if (-not $last) {
    Write-Output '与上次起服: (无台账记录)'
} elseif ($lastRev.Count -eq 0) {
    Write-Output '与上次起服: 无差异'
} else {
    foreach ($r in $lastRev) { Write-Output ('与上次起服: ' + $r) }
}

# ---- 两级处置（2026-12-12 用户令；2026-12-14 语义修正）：安全关键项拦截，其余只提醒不拦截 ----
# $safetyEnv = 真正出过事故的参数（2026-11-29 漏配致预填 76-154 tok/s 静默回退）。
# 2026-12-14 修：判据 = 「必须设上」（缺失/空 = 引擎 fail-closed 退慢路径 = 拦）；
#   不是「必须等于契约值」——C7_LAZY_POOL_BLOCKS 由池页数推导（120k=1920、80k=1280），
#   按"等于契约 1800"拦截会把除 115.2k 外的所有档误杀（用户 12-14 实测撞到）。
#   值不同（如 1800→1920）只作提醒走 $softDiffs，绝不拦截。
$safetyEnv = @('NINFER_C7_LAZY_SCORE', 'NINFER_C7_LAZY_POOL_BLOCKS')
$safetyMissing = @($diffs | Where-Object {
        $_.Kind -eq 'env' -and $safetyEnv -contains $_.Item -and
        ([string]::IsNullOrWhiteSpace([string]$_.Now) -or $_.Now -eq '<未设>') })
$softDiffs = @($diffs | Where-Object {
        -not ($_.Kind -eq 'env' -and $safetyEnv -contains $_.Item -and
              ([string]::IsNullOrWhiteSpace([string]$_.Now) -or $_.Now -eq '<未设>')) })

if ($softDiffs.Count -gt 0) {
    Write-Output ('与契约: ' + $softDiffs.Count + ' 处不同（提醒，不拦截）')
    foreach ($d in $softDiffs) { Write-Output ('  [' + $d.Kind + '] ' + $d.Item + '  契约=' + $d.Contract + '  本次=' + $d.Now) }
} elseif ($safetyMissing.Count -eq 0) {
    Write-Output '与契约: 无差异'
}
if (-not [string]::IsNullOrWhiteSpace($DiffReason)) {
    Write-Output ('差异理由(-DiffReason): ' + $DiffReason)
}
if ($safetyMissing.Count -gt 0) {
    Write-Output 'START-GUARD: BLOCKED -- 安全关键项缺失（未设），引擎会 fail-closed 退回旧慢路径，拒绝起服：'
    foreach ($d in $safetyMissing) { Write-Output ('  [' + $d.Kind + '] ' + $d.Item + '  契约=' + $d.Contract + '  本次=' + $d.Now) }
    Write-Output '（安全项=2026-11-29 事故参数，必须设值；池联动值不同只提醒不拦截）'
    Write-Output '================ START-GUARD END (BLOCKED) ================'
    exit 2
}

# ---- 台账 ----
if (-not $NoLedger) {
    $sha = ''
    if ($Exe -and (Test-Path -LiteralPath $Exe)) { $sha = (Get-FileHash -LiteralPath $Exe -Algorithm SHA256).Hash.Substring(0, 16) }
    $entry = [ordered]@{
        ts         = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
        tag        = $Tag
        exe        = $Exe
        exe_sha16  = $sha
        env        = $eEnv
        argv       = $eCli
        flags      = $eFlags
        diffs      = @($diffs)
        diff_reason = $DiffReason
        vs_last    = $lastRev
    }
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $ledgerPath) | Out-Null
    [System.IO.File]::AppendAllText($ledgerPath, (($entry | ConvertTo-Json -Depth 6 -Compress) + "`n"), (New-Object System.Text.UTF8Encoding($false)))
}
Write-Output '================ START-GUARD END (OK) ================'
exit 0
