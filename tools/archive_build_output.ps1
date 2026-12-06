# auto-archive build output: copy exe + sha256 + append lineage MANIFEST (Never overwrite).
# Called by build\s6_1208a.bat right after BUILD-EXIT is written.
param(
  [Parameter(Mandatory=$true)][string]$Source,
  [string]$Log = ''
)
$ErrorActionPreference = 'Continue'
$root = 'J:\ninfer-kvmem'
$stamp = Get-Date -Format 'yyyyMMdd_HHmmss'
$day   = Get-Date -Format 'yyyyMMdd'
$destDir = Join-Path $root ("_safety_backups\exe_lineage_" + $day)
New-Item -ItemType Directory -Force -Path $destDir | Out-Null
$name = 'ninfer-serve.exe.' + $stamp
$dest = Join-Path $destDir $name
Copy-Item -LiteralPath $Source -Destination $dest -Force
$hash = (Get-FileHash -LiteralPath $dest -Algorithm SHA256).Hash
$size = (Get-Item -LiteralPath $dest).Length
$head = ''
try { $head = (git -C (Join-Path $root 'engine-src') rev-parse --short HEAD) } catch {}
$now = Get-Date -Format 'yyyy-MM-dd HH:mm'
$line = '{0} tag=auto_{1}_{2} sha256={3} size={4} note=auto-archive src={5} log={6}' -f $now, $stamp, $head, $hash, $size, $Source, $Log
Add-Content -LiteralPath (Join-Path $root 'engine\lineage\MANIFEST.txt') -Value $line -Encoding UTF8
Add-Content -LiteralPath (Join-Path $destDir 'MANIFEST.txt') -Value $line -Encoding UTF8
# ---- H-1 (2026-12-05, 用户批 A 路径): 写权威产物台账 docs\01-构建与发布\BUILD_LEDGER.jsonl ----
$ledger = Join-Path $root 'docs\01-构建与发布\BUILD_LEDGER.jsonl'
$buildExit = ''
if ($Log -and (Test-Path -LiteralPath $Log)) {
  $m = Select-String -LiteralPath $Log -Pattern '^BUILD-EXIT=' | Select-Object -Last 1
  if ($m) { $buildExit = $m.Line.Trim() }
}
$srcRoot = Join-Path $root 'engine-src\src-tree\fusion-engine-src'
$snapFiles = @(
  'src\ops\kvmem\kvmem_score.h',
  'src\models\qwen3_5\program\storage\context.cpp',
  'src\models\qwen3_5\execution\text.cpp'
)
$snap = [ordered]@{}
foreach ($rel in $snapFiles) {
  $fp = Join-Path $srcRoot $rel
  if (Test-Path -LiteralPath $fp) {
    $snap[$rel.Replace('\','/')] = (Get-FileHash -LiteralPath $fp -Algorithm SHA256).Hash.Substring(0,16).ToLower()
  } else { $snap[$rel.Replace('\','/')] = 'MISSING' }
}
$rec = [ordered]@{
  ts              = (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')
  artifact_name   = (Split-Path $dest -Leaf)
  artifact_sha256 = $hash.ToLower()
  size            = $size
  mtime           = (Get-Item -LiteralPath $Source).LastWriteTime.ToString('yyyy-MM-dd HH:mm:ss')
  build_exit      = $buildExit
  purpose         = 'auto'
  source_snapshot = [ordered]@{ base_commit = $head; files = $snap }
}
$ledgerDir = Split-Path -Parent $ledger
if (-not (Test-Path $ledgerDir)) { New-Item -ItemType Directory -Force -Path $ledgerDir | Out-Null }
[System.IO.File]::AppendAllText($ledger, ($rec | ConvertTo-Json -Compress -Depth 4) + "`n", (New-Object System.Text.UTF8Encoding($false)))
Write-Host ('LEDGER-APPEND: ' + $ledger)

# ---- H-4 (2026-12-05): 归档件只读 ----
try { (Get-Item -LiteralPath $dest).IsReadOnly = $true; Write-Host 'ARCHIVE-READONLY: true' } catch { Write-Host ('ARCHIVE-READONLY-FAIL: ' + $_.Exception.Message) }
Write-Host ('ARCHIVED: ' + $dest)
Write-Host ('sha256=' + $hash + '  size=' + $size)
exit 0
