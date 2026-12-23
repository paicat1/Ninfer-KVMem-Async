# engine_ctl.ps1 -- start/stop/status/waitready for engine experiments (long-run harness).

# ASCII-only. v2 (2026-10-12): learned the hard way that a port LISTEN can belong to the OLD

# instance and that a start can fail on VRAM while the old one has not released memory.

#   * stop     : kill engine + tee, then WAIT until the process is gone and VRAM is back

#   * start    : refuse to start unless VRAM free looks sufficient; log goes logs\test_<tag>.log

#   * waitready: poll the LOG for "listening on" (success) or "FATAL"/"serve_tee end" (failure)

# Usage:

#   powershell -File tools\engine_ctl.ps1 -Action stop

#   powershell -File tools\engine_ctl.ps1 -Action start -Exe <exe> -Tag <tag> -Depth 2

#   powershell -File tools\engine_ctl.ps1 -Action waitready -Tag <tag> [-WaitSec 240]

#   powershell -File tools\engine_ctl.ps1 -Action status

#   powershell -File tools\engine_ctl.ps1 -Action start -Exe <exe> -Tag <tag> -StepProfile 1   # I3b step profile (default 0=off; window=64)

param(

    [Parameter(Mandatory=$true)][ValidateSet('start','stop','status','waitready')][string]$Action,

    [string]$Exe = '',

    [string]$Tag = 'adhoc',

    [int]$Depth = 2,

    [int]$Port = 8094,

    [int]$WaitSec = 240,

    [int]$WsGB = 32,

    [string[]]$Env = @(),
    [string]$Trace = '',          # nsys 可执行路径（2026-10-17 加：把起服包进 nsys profile，抓 CUDA 级 trace）
    [string]$TraceOut = '',      # trace 输出前缀
    [int]$TraceSec = 330,        # trace 时长（覆盖 预热+基线+谷+释放）
    [string]$Ncu = '',            # ncu.exe 路径（2026-11-20 加：内核级 metrics 归因通道）
    [string[]]$NcuMetrics = @(),  # 逐项 metric 名（禁止字符串拆分）
    [string]$NcuOut = '',
    [int]$NcuSkip = 0,
    [int]$NcuCount = 1,


    [int]$Score = -1,

    [int]$StepProfile = 0,

    [int]$Pool = 115200,

    [int]$Graph = 64,

    [switch]$NoGraph,            # 2026-10-18 加：真关图臂（--no-cuda-graph；allowance=0 只是"引擎自算预算"图照开，两者互斥拒启——源码 serve_options.cpp L1166）

    [switch]$NoInstall,          # 2026-11-22: 验证格专用——直接从 -Exe 起服，不覆盖在役位、不产生 bak
    [switch]$Experimental,       # 2026-10-20: T#0059 guard -- allow -Exe outside runExe to overwrite the live engine (explicit opt-in; auto-backup before overwrite)

    [string]$Spec = 'mtp',

    [string]$KvDtype = 'rk8v4',

    # 窗口纪律：-WindowStyle 只允许可见窗口（起窗必可见）；

    # 传 Hidden/Minimized/Maximized 一律在参数绑定阶段报错。

    [ValidateSet('Normal')][string]$WindowStyle = 'Normal',

    [int]$Draft = 3,

    [int]$PrefillChunk = 512,   # 2026-12-24 B5 A/B: prefill chunk override (default 512; positive multiple of 128)

    [ValidateSet('cpu','resident','overlay','off')][string]$Vision = 'overlay',

    [string]$Extra = '',
    [switch]$ReqLog,             # 2026-12-10: Stage 0 request log, file name carries a timestamp
                                 #   (reqlog_serve_<port>_<yyyymmdd_HHmmss>.jsonl) so a restart never
                                 #   appends into the previous instance's file
[int]$SharedPrefixes = 1,   # 2026-12-11 契约对齐：默认 1；始终在 argv 末尾追加一次（不再有硬编码副本）
[int]$PrivateContinuations = 1,  # 2026-12-11 契约对齐：私有续接目录只留 1 条

    # 2026-11-29 用户令：起服门。与契约(evidence\starts\start_contract.json)不同必须写理由，
    #   否则 start_guard 拒绝起服；-GuardOnly 只对照不起服（自检用）。
    [string]$DiffReason = '',
    [switch]$GuardOnly,
    [switch]$Dump,               # 与 -GuardOnly 合用：打印本次完整 env/argv，便于两路一致性对账



    [string]$Model = 'Qwen3.8-27B-Coder390-EfficientThink-Q2LynnStyle-MTP.mtp-iq4nl.vision.ninfer'

)

$ErrorActionPreference = 'Stop'

function Get-Sha256Hex {
    # 2026-10-31: Get-FileHash can be unavailable in a 5.1 host that inherited a pwsh7
    # PSModulePath (Microsoft.PowerShell.Utility resolves to 7.0.0.0 = Core edition, which
    # 5.1 refuses to import). Falling back to .NET keeps the T#0059 hash dedupe working
    # instead of aborting the engine start.
    $p = $args[0]
    try {
        if (Get-Command Get-FileHash -ErrorAction SilentlyContinue) {
            return (Get-FileHash -LiteralPath $p -Algorithm SHA256).Hash
        }
    } catch { }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try {
        $fs = [System.IO.File]::Open($p, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read)
        try { return (([BitConverter]::ToString($sha.ComputeHash($fs))) -replace '-', '') }
        finally { $fs.Dispose() }
    } finally { $sha.Dispose() }
}

$root = 'J:\ninfer-kvmem'

Set-Location $root

$smi = 'J:\Bonsai\landing\cuda-13.3\bin\nvidia-smi.exe'

if (-not (Test-Path $smi)) { $smi = 'nvidia-smi' }



function Get-VramUsedMb {

    try {

        $out = & $smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits 2>$null | Select-Object -First 1

        $parts = $out -split ','

        return @{ used = [int]$parts[0].Trim(); total = [int]$parts[1].Trim() }

    } catch { return $null }

}



if ($Action -eq 'status') {

    $p = Get-Process 'ninfer-serve*' -ErrorAction SilentlyContinue

    if ($p) { foreach ($proc in $p) { Write-Output ('engine pid=' + $proc.Id + ' ws_gb=' + [math]::Round($proc.WorkingSet64/1GB,2)) } }

    else { Write-Output 'engine STOPPED' }

    $vram = Get-VramUsedMb

    if ($vram) { Write-Output ('vram used=' + $vram.used + ' MiB / ' + $vram.total + ' MiB') }

    $listen = @(Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)

    Write-Output ('port ' + $Port + ' listening = ' + $listen.Count)

    exit 0

}



if ($Action -eq 'stop') {

    $p = Get-Process 'ninfer-serve*' -ErrorAction SilentlyContinue

    if ($p) { $p | Stop-Process -Force; Write-Output ('killed engine pid=' + (($p | ForEach-Object { $_.Id }) -join ',')) }

    else { Write-Output 'engine: not running' }

    Get-CimInstance Win32_Process -Filter "Name='python.exe'" -ErrorAction SilentlyContinue |

        Where-Object { $_.CommandLine -like '*serve_tee.py*' } |

        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Output ('killed tee pid=' + $_.ProcessId) }

    Get-CimInstance Win32_Process -Filter "Name='cmd.exe'" -ErrorAction SilentlyContinue |

        Where-Object { $_.CommandLine -like '*serve_tee.py*' } |

        ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue; Write-Output ('killed cmd pid=' + $_.ProcessId) }

    for ($i = 0; $i -lt 20; $i++) {

        Start-Sleep -Seconds 3

        $still = Get-Process 'ninfer-serve*' -ErrorAction SilentlyContinue

        $vram = Get-VramUsedMb

        if (-not $still -and $vram -and $vram.used -lt 1500) { Write-Output ('freed after ~' + (3 * ($i + 1)) + 's; vram used=' + $vram.used + ' MiB'); exit 0 }

        if (-not $still -and -not $vram) { Write-Output 'process gone (no nvidia-smi)'; exit 0 }

    }

    $vram = Get-VramUsedMb

    Write-Output ('WARN: still not free after 60s; vram used=' + ($vram.used) + ' MiB')

    exit 1

}



if ($Action -eq 'waitready') {

    $log = Join-Path $root ('logs\test_' + $Tag + '.log')

    for ($i = 0; $i -lt [int]($WaitSec / 5); $i++) {

        Start-Sleep -Seconds 5

        if (-not (Test-Path $log)) { continue }

        # the tee holds the log open: read a snapshot copy, never the file itself

        # 2026-10-31: .temp is READ-ONLY for this account -> Copy-Item failed and
        # `catch { continue }` made waitready spin to TIMEOUT even with the engine up.
        # Use a writable scratch dir; fall back to the OS temp dir if blocked too.
        $snapDir = Join-Path $root 'work\data'
        if (-not (Test-Path $snapDir)) { $snapDir = $env:TEMP }
        $snap = Join-Path $snapDir 'waitready_snap.txt'

        try { Copy-Item $log $snap -Force -ErrorAction Stop } catch { continue }

        $text = [IO.File]::ReadAllText($snap)

        if ($text -match 'listening on http') {
            if (Get-Process 'ninfer-serve*' -ErrorAction SilentlyContinue) { Write-Output 'READY'; exit 0 }
            Write-Output ('stale-ready ignored (log says listening, no process) ' + (Get-Date -Format 'HH:mm:ss'))
        }

        if ($text -match 'FATAL|serve_tee end') { Write-Output 'FAILED'; exit 2 }

    }

    Write-Output 'TIMEOUT'

    exit 3

}



# ---- start ----

if ([string]::IsNullOrWhiteSpace($Exe)) { throw "engine_ctl: -Exe 必填（引擎件路径）" }
if (-not (Test-Path $Exe)) { throw "exe not found: $Exe" }

# Canonical run path (2026-10-12 lesson): the PROCESS NAME follows the exe file name.

# Running a renamed lineage copy made Get-Process 'ninfer-serve*' blind -- the instance looked

# "dead" while it was alive and holding VRAM, and the tee's log froze when the tee was killed.

# So: always copy the variant to engine\test-run\ninfer-serve.exe and run THAT.

# 2026-10-17 修（DECISIONS #45「守卫碍事 ⇒ 改守卫」）：

#   原实现把 exe 暂存到 engine\test-run\（**空目录、无 DLL**）⇒ 引擎起不来（0xC0000135 DLL 未找到）。

#   引擎的 13 个 DLL 只在 engine\self-built-20261008\ ⇒ **暂存必须落到那里**。

#   engine\test-run\ 仍保留 VARIANT.txt 作记录（不动其用途）。

$runDir = Join-Path $root 'engine\test-run'

New-Item -ItemType Directory -Force -Path $runDir | Out-Null

$dllDir = Join-Path $root 'engine\self-built-20261008'   # 有 13 个 DLL（cudart64_13 / avcodec* / libcurl 等）

if (-not (Test-Path $dllDir)) { throw ('DLL 目录缺失（引擎无法启动）：' + $dllDir) }

$runExe = Join-Path $dllDir 'ninfer-serve.exe'   # ★ 必须是**字面名**（进程名跟着 exe 名 ⇒ 存活检查才看得见）

# 2026-10-18: -Exe 与 runExe 同路径时跳过复制（T#0054 ③"自己复制自己"IOException 原坑修复；
# 现役件本身就住在 self-built-20261008\，起服现役配置必须允许同路径）
# 2026-10-20 T#0054: -Exe may be absolute; Join-Path would produce a malformed root\J:\... path.
if ([System.IO.Path]::IsPathRooted($Exe)) { $exeFull = [System.IO.Path]::GetFullPath($Exe) }
else { $exeFull = [System.IO.Path]::GetFullPath((Join-Path $root $Exe)) }
if ($exeFull -ne $runExe) {
    # 2026-10-20 T#0059 guard: a non-runExe path used to overwrite the live engine silently
    # (2026-10-18: sym3 overwrote the production exe for ~30 min). Always back up the live exe
    # before overwriting; -Experimental only acknowledges the overwrite (no hard block, because
    # 20+ legacy experiment scripts call -Exe with lineage/variants paths).
    if ((Test-Path $runExe) -and (-not $NoInstall)) {
        # 2026-10-27: hash dedupe. The old code archived a 1.27 GB copy on EVERY start even when
        # an identical binary was already archived -- 14 copies of the same S13 accumulated (32 GB).
        $liveHash = Get-Sha256Hex $runExe
        # 2026-11-05: dedupe against the lineage MANIFEST sha index, not physical .bak copies.
        # Old scan kept 1.27 GB copies in test-run alive purely as a dedupe pool.
        # Only trust sha rows whose exe still exists in engine\lineage (ledger + artifact).
        # Fallback: unreadable/empty ledger => conservative backup, never silently skip.
        $manifest = Join-Path $root 'engine\lineage\MANIFEST.md'
        $lineageDir = Split-Path -Parent $manifest
        $archivedHashes = @()
        if (Test-Path $manifest) {
            foreach ($row in Get-Content -LiteralPath $manifest -Encoding UTF8) {
                $mSha = [regex]::Match($row, '[0-9A-Fa-f]{64}')
                $mExe = [regex]::Match($row, '([A-Za-z0-9_.-]+\.exe)')
                if ($mSha.Success -and $mExe.Success -and (Test-Path (Join-Path $lineageDir $mExe.Groups[1].Value))) {
                    $archivedHashes += $mSha.Value.ToUpperInvariant()
                }
            }
        }
        if ($archivedHashes.Count -eq 0) {
            Write-Output ('WARN T#0059: lineage MANIFEST sha index empty; conservative backup')
        }
        # 2026-11-22 堵漏：物理 .bak 同 sha 也去重（非 lineage 件此前每起服必新存 1.27GB）
        $bakSame = @()
        foreach ($b in @(Get-ChildItem -LiteralPath $runDir -Filter 'ninfer-serve.exe.bak_*' -File -ErrorAction SilentlyContinue)) {
            if ((Get-Sha256Hex $b.FullName) -eq $liveHash) { $bakSame += $b.FullName }
        }
        $skipBackup = ((($archivedHashes.Count -gt 0) -and ($archivedHashes -contains $liveHash.ToUpperInvariant())) -or ($bakSame.Count -gt 0))
        if ($bakSame.Count -gt 0) { Write-Output ('T#0059: backup skipped (identical .bak already in test-run: ' + (Split-Path -Leaf $bakSame[0]) + ')') }
        if ($skipBackup) {
            Write-Output ('T#0059: backup skipped (identical hash in lineage MANIFEST)')
        }
        else {
            $bak = Join-Path $runDir ('ninfer-serve.exe.bak_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
            Copy-Item $runExe $bak -Force
            Write-Output ('T#0059: backup live exe -> ' + $bak)
            # 2026-11-22 堵漏：保留期——只留最近 2 个 bak，其余删除
            # 2026-11-22: 回滚锚保护——sha==F184F1E0 的 bak 永不自动删
            $anchorSha = 'F184F1E0D78ADB79'
            $allBak = @(Get-ChildItem -LiteralPath $runDir -Filter 'ninfer-serve.exe.bak_*' -File -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending)
            $prunable = @($allBak | Select-Object -Skip 2 | Where-Object { (Get-Sha256Hex $_.FullName) -ne $anchorSha })
            foreach ($pb in $prunable) { Remove-Item $pb.FullName -Force; Write-Output ('T#0059: pruned ' + $pb.Name) }
        }
    }
    if ((-not $Experimental) -and (-not $NoInstall)) {
        Write-Host ('[GATE T#0059] refuse to overwrite live engine with ' + $exeFull + ' (pass -Experimental to acknowledge; backup kept)')
        exit 1
    }
    if (-not $NoInstall) { Copy-Item $Exe $runExe -Force }
    else { Write-Output ('T#0059: -NoInstall -> run from ' + $exeFull + ' (live untouched)') }
}

Set-Content -Path (Join-Path $runDir 'VARIANT.txt') -Encoding ascii -Value ((Get-Date -Format 'yyyy-MM-dd HH:mm') + '  from=' + $Exe + '  tag=' + $Tag + '  depth=' + [string]$Depth)   # 记录仍留 test-run

if (-not $NoInstall) { $Exe = $runExe }

$modelPath = Join-Path (Join-Path $root 'models') $Model

if (-not (Test-Path $modelPath)) { throw ('model file not found: ' + $modelPath) }

$vram = Get-VramUsedMb

if ($vram) {

    Write-Output ('vram before start: used=' + $vram.used + ' MiB / ' + $vram.total + ' MiB')

    if ($vram.used -gt 2500) { throw ('refusing to start: vram used ' + $vram.used + ' MiB (old instance not released?)') }

}

$log = Join-Path $root ('logs\test_' + $Tag + '.log')

if (Test-Path $log) {  # 2026-10-14: 归档（不删）；**必须容错**——旧日志被上一进程占用时

    # Move-Item 会抛异常并中止整个 start（守望者 20:47 的 engine start FAILED 根因）

    try { Move-Item $log ($log + '.' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.old') -Force }

    catch {
        # 2026-10-18 改（用户令：项目未结项前 logs 一个都严禁删除）：
        #   原实现在归档失败（日志被上一进程占用）时 Remove-Item 直接删日志 ⇒ 违反铁律。
        #   改为：**不删**，保留原文件并醒目告警（引擎仍会正常起，新日志追加到同名文件）。
        Write-Output ('WARN: log archive skipped (locked) -- 按铁律**不删除**日志: ' + $log)
        Write-Output ('      ' + $_.Exception.Message)
    }
}



$env:NINFER_KV_WINDOW = '122880'

$env:NINFER_KV_SINK = '5120'

$env:NINFER_KV_RETRIEVE = '34560'

$env:NINFER_KV_RETRIEVE_SHARE = '60'

$env:NINFER_KV_RING = '1'

$env:NINFER_HOST_PAGEABLE = '1'

$env:NINFER_KV_REUSE_HOSTBACKED = '1'

# 2026-12-11 契约对齐（用户批）：以下两项与 start_contract.json 逐字一致。
#   TEE=slim 是默认分级采样（硬规则 §11）；full 仍可用 -Env SERVE_TEE_LOG_MODE=full
#   或 --log-level debug 显式开启。
#   注：CONSUME_OFF / SKIP_SYNC 契约里**没有**这两个键；引擎把"空串"与"未设"当同一状态
#   （kvmem_score.h:289/293 只认首字符 '1'），因此这里不设才是零差异；置 '' 反而制造
#   "<未定义> vs \"\"" 的假差异。
$env:NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS = '230400'
$env:SERVE_TEE_LOG_MODE = 'slim'

# 2026-11-29 补（与启动器 KV_ENV 对齐）：懒打分三件套，缺一即退回旧版慢路径。
#   启动器 KV_ENV 有 NINFER_TERNARY_KVMEM_SCORE_BUDGET / NINFER_C7_LAZY_SCORE，
#   并按池动态下发 NINFER_C7_LAZY_POOL_BLOCKS（ninfer_launcher.py:1689 env_for_launch）；本脚本此前一个都没设，
#   实测后果：122,880 池、151K 上下文时预填只有 76-154 tok/s（引擎对缺配 fail-closed，
#   kvmem_score.h:231），而启动器起服的同参数能到 1.5K-2.3K tok/s。
$env:NINFER_TERNARY_KVMEM_SCORE_BUDGET = '131072'
$env:NINFER_C7_LAZY_SCORE = '1'
$env:NINFER_C7_LAZY_POOL_BLOCKS = [string]([math]::Floor($Pool / 64))

$env:NINFER_ASYNC_DEMOTE_DEPTH = [string]$Depth

# 2026-11-29（与契约/启动器对齐）：这三项此前 engine_ctl 完全没设，靠引擎默认值，
#   结果起服环境的"实际值"要看引擎源码才知道，无法逐项对照。显式写死，改就看得见。
$env:NINFER_ASYNC_DEMOTE = '1'
$env:NINFER_TERNARY_KVMEM_SCORE = '1'
$env:NINFER_DEMOTE_PROFILE = ''

if ($StepProfile -ge 1) { $env:NINFER_STEP_PROFILE = [string]$StepProfile; $env:NINFER_STEP_PROFILE_WINDOW = '64'; Write-Output 'knob: step profile ON (NINFER_STEP_PROFILE=1, window 64)' }

if ($Score -eq 0) { $env:NINFER_TERNARY_KVMEM_SCORE = '0'; Write-Output 'knob: content scoring OFF (NINFER_TERNARY_KVMEM_SCORE=0)' }

$env:PATH = (Join-Path $root 'engine') + ';' + (Join-Path $root 'engine\self-built-20261008') + ';' + $env:PATH
foreach ($kv in $Env) { if ($kv -match '^([^=]+)=(.*)$') { Set-Item -Path ('Env:' + $matches[1]) -Value $matches[2] } }
# 2026-11-14：打印实际生效的 KV 窗口。此前 -Env 覆盖未生效却无任何输出，只能靠日志里的 budget_blocks 反推。
Write-Output ("env check: NINFER_KV_WINDOW=" + $env:NINFER_KV_WINDOW + "  C7_LAZY=" + $env:NINFER_C7_LAZY_SCORE + "  C7_BLOCKS=" + $env:NINFER_C7_LAZY_POOL_BLOCKS + "  (from -Env: " + $Env.Count + " pair(s))")
# 应用 -Env（2026-10-17：trace 开关等；单变量纪律用）



$visionArgs = switch ($Vision) {

    'off'      { @() }

    'resident' { @('--vision') }

    'overlay'  { @('--vision', '--vision-residency', 'overlay') }

    default    { @('--vision-cpu') }

}

$extraList = @()

if ($Extra -and $Extra.Trim() -ne '') {

    $extraList = @($Extra.Split(',') | Where-Object { $_.Trim() -ne '' } | ForEach-Object { $_.Trim() })

}

if ($ReqLog) {

    $reqlogName = 'reqlog_serve_' + $Port + '_' + (Get-Date -Format 'yyyyMMdd_HHmmss') + '.jsonl'

    $reqlogPath = Join-Path $root ('work\data\' + $reqlogName)

    $extraList += @('--request-log-jsonl', $reqlogPath, '--request-log-max-mib', '256', '--request-log-keep', '2')

    Write-Output ('reqlog: ' + $reqlogPath)

}

# 招牌名（API model 字段）随权重件自动切换（2026-10-14 用户令：招牌名不得与真身打架）

# model-id 单一真源：model_ids.json（2026-11-14 统一）
#   此前本脚本与启动器各写一份，同一模型两个 id，客户端按另一边起的名字请求就 404。
#   另修既有 bug：原 switch 无 gsq 分支，gsq_iq3s_dual.ninfer 会落 default 被判成 coder390 的 id。
$idsFile = Join-Path (Split-Path $PSScriptRoot -Parent) 'model_ids.json'
if (-not (Test-Path -LiteralPath $idsFile)) {
    Write-Output ('FAILED: model_ids.json 缺失 -> ' + $idsFile)
    exit 1
}
$ids = Get-Content -LiteralPath $idsFile -Raw -Encoding UTF8 | ConvertFrom-Json
$modelId = switch -Wildcard ($Model) {
    '*swift*'  { $ids.swift }
    '*gsq*'    { $ids.gsq }
    '*Bonsai*' { $ids.ternary }
    default    { $ids.q2lynn }
}
if (-not $modelId) { Write-Output ('FAILED: model_ids.json 无匹配 id, Model=' + $Model); exit 1 }

$cliArgs = @(

    'serve_tee.py', $log, $Exe, $modelPath,

    '--host', '127.0.0.1', '--port', [string]$Port,

    '--model-id', $modelId,

    '--max-context', '262144', '--kv-capacity', [string]$Pool,

    '--cuda-graph-allowance-mib', [string]$Graph, '--kv-dtype', $KvDtype,

    '--host-kv-mib', '16384', '--prefill-chunk', [string]$PrefillChunk,

    '--spec', $Spec, '--draft-tokens', [string]$Draft

) + $visionArgs + $extraList + @(

    '--default-max-tokens', '32768', '--default-reasoning-effort', 'high', '--default-thinking-budget', '16000',

    '--max-concurrency', '1',

    '--presence-penalty', '0', '--temperature', '0.7', '--top-p', '0.9', '--top-k', '20',

    # 2026-12-11 用户裁决：默认关锚（与全部验证口径一致）；需要时用 -Extra 显式传
    #   --auto-long-anchors --long-anchor-spacing N --max-long-anchors-per-continuation 4。
    '--recover-invariant-failures', '--wddm-budget-arithmetic-only',
    '--max-private-continuations', [string]$PrivateContinuations

)

if ($NoGraph) {
    # 2026-10-18: 真关图臂——去掉 allowance 旗（与 --no-cuda-graph 互斥拒启，serve_options.cpp L1166）并追加关图旗
    $kept = @()
    for ($i = 0; $i -lt $cliArgs.Count; ++$i) {
        if ($cliArgs[$i] -eq '--cuda-graph-allowance-mib') { ++$i; continue }
        $kept += $cliArgs[$i]
    }
    $cliArgs = @($kept) + @('--no-cuda-graph')
    Write-Output 'knob: graph OFF (--no-cuda-graph; allowance flag removed)'
}

# 2026-12-11 契约对齐：只在末尾追加一次（上面硬编码的副本已删）。默认 1 与契约一致。
$cliArgs += @('--max-shared-prefixes', [string]$SharedPrefixes)
Write-Output ('knob: shared prefixes = ' + $SharedPrefixes + ' (single occurrence, appended last)')

if ($Spec -eq 'none') {

    $filtered = @()

    for ($i = 0; $i -lt $cliArgs.Count; ++$i) {

        if ($cliArgs[$i] -eq '--spec' -or $cliArgs[$i] -eq '--draft-tokens') { ++$i; continue }

        $filtered += $cliArgs[$i]

    }

    $cliArgs = $filtered

    Write-Output 'knob: spec OFF (no --spec flag passed; MTP off by default)'

}

# 2026-12-11：argv 重复旗标自检（fail-closed）。历史上有"硬编码 + 覆盖"两处拼接的隐患，
#   重复参数靠"后者生效"碰巧正确；这里直接拒启并打印重复项，由调用方去掉。
$flagSeen = @{}
foreach ($a in $cliArgs) {
    if ($a -is [string] -and $a.StartsWith('--')) {
        $flagSeen[$a] = 1 + [int]($flagSeen[$a])
    }
}
$dupFlags = @($flagSeen.Keys | Where-Object { $flagSeen[$_] -gt 1 } | Sort-Object)
if ($dupFlags.Count -gt 0) {
    throw ('engine_ctl: duplicate flags in argv -> ' + ($dupFlags -join ', '))
}

# ===== 起服门（2026-11-29 用户令）：任何起服必须与契约逐项对照，差异必须有理由 =====
$envSnapshot = @{
    'NINFER_KV_WINDOW'                 = [string]$env:NINFER_KV_WINDOW
    'NINFER_KV_SINK'                   = [string]$env:NINFER_KV_SINK
    'NINFER_KV_RETRIEVE'               = [string]$env:NINFER_KV_RETRIEVE
    'NINFER_KV_RETRIEVE_SHARE'         = [string]$env:NINFER_KV_RETRIEVE_SHARE
    'NINFER_TERNARY_KVMEM_SCORE_BUDGET' = [string]$env:NINFER_TERNARY_KVMEM_SCORE_BUDGET
    'NINFER_TERNARY_KVMEM_SCORE'       = [string]$env:NINFER_TERNARY_KVMEM_SCORE
    'NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS' = [string]$env:NINFER_TERNARY_KVMEM_OVERPOOL_TOKENS
    'NINFER_KV_RING'                   = [string]$env:NINFER_KV_RING
    'NINFER_HOST_PAGEABLE'             = [string]$env:NINFER_HOST_PAGEABLE
    'NINFER_KV_REUSE_HOSTBACKED'       = [string]$env:NINFER_KV_REUSE_HOSTBACKED
    'NINFER_C7_LAZY_SCORE'             = [string]$env:NINFER_C7_LAZY_SCORE
    'NINFER_C7_LAZY_POOL_BLOCKS'       = [string]$env:NINFER_C7_LAZY_POOL_BLOCKS
    'NINFER_ASYNC_DEMOTE'              = [string]$env:NINFER_ASYNC_DEMOTE
    'NINFER_ASYNC_DEMOTE_DEPTH'        = [string]$env:NINFER_ASYNC_DEMOTE_DEPTH
    'NINFER_DEMOTE_PROFILE'            = [string]$env:NINFER_DEMOTE_PROFILE
    'SERVE_TEE_LOG_MODE'               = [string]$env:SERVE_TEE_LOG_MODE
}
$envJson = ($envSnapshot | ConvertTo-Json -Compress)
& (Join-Path $PSScriptRoot 'start_guard.ps1') -Tag $Tag -Exe $Exe -CliArgs $cliArgs -EnvJson $envJson -DiffReason $DiffReason -NoLedger:($GuardOnly.IsPresent) -Dump:($Dump.IsPresent) | Write-Output
$guardExit = $LASTEXITCODE
if ($guardExit -ne 0) {
    Write-Output ('START-BLOCKED: start_guard exit=' + $guardExit + ' -- 未起服。与契约不同必须给 -DiffReason。')
    exit $guardExit
}
if ($GuardOnly) { Write-Output 'GUARD-ONLY: 对照通过，未起服。'; exit 0 }

Write-Output ('start: exe=' + $Exe)
Write-Output ('start: depth=' + $Depth + ' port=' + $Port + ' log=' + $log)

# 2026-10-17 修（同"裸 python"病，猎人也犯过）：本机 PATH 无 python ⇒ 自解析解释器
$PyExe = $null
foreach ($c in @('python', 'py')) { if (Get-Command $c -ErrorAction SilentlyContinue) { $PyExe = $c; break } }
if (-not $PyExe) {
    $f = @(Get-ChildItem -Path "$env:LOCALAPPDATA\Programs\Python\*\python.exe" -ErrorAction SilentlyContinue | Select-Object -ExpandProperty FullName)
    if ($f.Count -gt 0) { $PyExe = $f[0] }
}
if (-not $PyExe) { throw 'engine_ctl: no python interpreter found (PATH/常见路径都没有)' }
$spawner = if ($Trace) {
        Write-Output ('trace: nsys profile -o ' + $TraceOut + ' -t cuda,nvtx -d ' + $TraceSec)
        & $Trace profile --output=$TraceOut -t cuda,nvtx --duration=$TraceSec --force-overwrite=true -- $PyExe @cliArgs
    } elseif ($Ncu) {
    $ncuArgsList = @('--target-processes','all','--kernel-name-base','demangled',
                     '--kernel-name','regex:kvmem_retrieve_scores_kernel',
                     '--launch-skip',"$NcuSkip",'--launch-count',"$NcuCount",
                     '--force-overwrite','-o',$NcuOut)
    if ($NcuMetrics.Count -gt 0) { $ncuArgsList += @('--metrics', ($NcuMetrics -join ',')) }
    $ncuArgsList += @('--', $PyExe) + $cliArgs
    Write-Output ('trace: ncu ' + ($ncuArgsList -join ' '))
    & $Ncu @ncuArgsList *>&1 | Tee-Object -FilePath (Join-Path $root 'work\data\ncu_channel.log') -Append
} else {
        Start-Process -FilePath 'cmd.exe' -ArgumentList (@('/k', $PyExe) + $cliArgs) -WorkingDirectory $root -WindowStyle $WindowStyle -PassThru
    }
# 2026-10-17：**sanctioned spawner 必须留 spawn 记录**（否则它起的进程树被判"无记录"）
try {
    $spawnDir = Join-Path $root 'evidence\spawns'
    New-Item -ItemType Directory -Force -Path $spawnDir | Out-Null
    $exeSha = if (Test-Path -LiteralPath $Exe -PathType Leaf) { (Get-Sha256Hex $Exe) } else { $null }
    $rec = [ordered]@{ ts = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'); purpose = 'engine-start'; exe = $Exe
                       exe_sha = $exeSha
                       pid = $spawner.Id; has_window = $true; is_minimized = $false; is_visible = $true
                       title = 'engine (engine_ctl)'; verdict = 'OK'; enforced_by = 'scripts\engine_ctl.ps1 (T-WINDOW)' }
    $jp = Join-Path $spawnDir ((Get-Date -Format 'yyyyMMdd_HHmmss') + '_engine-start.json')
    [System.IO.File]::WriteAllText($jp, ($rec | ConvertTo-Json -Depth 4), (New-Object System.Text.UTF8Encoding($false)))
} catch { Write-Output ('WARN: spawn record failed: ' + $_.Exception.Message) }  # 窗口纪律：起窗必可见——禁 Hidden/Minimized/Maximized（参数已锁）



# 2026-11-17: working-set floor (fix candidate 3 = SetProcessWorkingSetSize, audit report 2.4 / build-history 236).

# Root cause chain: idle OS trim pushed pageable host-KV pages to the pagefile (J:) ->

# fault-back at ~38 MB/s during the next request (silent windows). Flooring the engine

# working set removes the trimmer permission on those pages. User approved generous

# headroom (128 GB RAM): default 32 GiB min, +16 GiB max headroom; -WsGB 0 disables.

# Best-effort by design: any failure prints WARN and the engine continues unlocked.

if ($WsGB -gt 0) {

    $floorBytes = [int64]$WsGB * 1GB

    $maxBytes = $floorBytes + ([int64]16 * 1GB)

    $target = $null

    for ($i = 0; $i -lt 15; $i++) {

        Start-Sleep -Seconds 2

        $target = Get-Process 'ninfer-serve*' -ErrorAction SilentlyContinue | Select-Object -First 1

        if ($target) { break }

    }

    if ($target) {

        try {

            if (-not ([System.Management.Automation.PSTypeName]"Native.Ws").Type) {

                Add-Type -Namespace Native -Name Ws -MemberDefinition '

[DllImport("kernel32.dll", SetLastError=true)]

public static extern IntPtr OpenProcess(uint access, bool inherit, int pid);

[DllImport("kernel32.dll", SetLastError=true)]

public static extern bool SetProcessWorkingSetSize(IntPtr h, IntPtr min, IntPtr max);

[DllImport("kernel32.dll", SetLastError=true)]

public static extern bool CloseHandle(IntPtr h);'

            }

            $h = [Native.Ws]::OpenProcess(0x0500, $false, $target.Id)  # QUERY_INFORMATION(0x400)|SET_QUOTA(0x100)

            if ($h -ne [IntPtr]::Zero) {

                $ok = [Native.Ws]::SetProcessWorkingSetSize($h, [IntPtr]$floorBytes, [IntPtr]$maxBytes)

                $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()

                [void][Native.Ws]::CloseHandle($h)

                if ($ok) { Write-Output ('ws-lock: min=' + $WsGB + ' GiB max=' + [int]($maxBytes/1GB) + ' GiB applied pid=' + $target.Id) }

                else { Write-Output ('WARN: ws-lock SetProcessWorkingSetSize failed pid=' + $target.Id + ' err=' + $err + ' (engine continues unlocked)') }

            } else {

                $err = [Runtime.InteropServices.Marshal]::GetLastWin32Error()

                Write-Output ('WARN: ws-lock OpenProcess failed pid=' + $target.Id + ' err=' + $err + ' (engine continues unlocked)')

            }

        } catch {

            Write-Output ('WARN: ws-lock exception: ' + $_.Exception.Message + ' (engine continues unlocked)')

        }

    } else {

        Write-Output 'WARN: ws-lock skipped (engine process not seen within 30s)'

    }

}

