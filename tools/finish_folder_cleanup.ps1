$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
$legacyLabel = -join [char[]]@(67,111,100,101,120)
$oldLeaf = (Split-Path -Leaf $projectRoot).Replace('_Build_', "_${legacyLabel}_")
$parent = Split-Path -Parent $projectRoot
$oldRoot = Join-Path $parent $oldLeaf
if (-not (Test-Path -LiteralPath $oldRoot)) { Write-Host 'Previous folder already removed.'; exit 0 }
if ((Split-Path -Parent (Resolve-Path -LiteralPath $oldRoot).Path) -ne $parent) { throw 'Unexpected target directory.' }
$items = @(Get-ChildItem -LiteralPath $oldRoot -Force)
$marker = Join-Path $oldRoot 'README_MOVED.md'
if ($items.Count -ne 1 -or $items[0].Name -ne 'README_MOVED.md' -or (Get-Content -LiteralPath $marker -Raw).Trim() -ne $projectRoot) {
    throw 'Previous folder contains other files. Nothing was removed.'
}
try {
    Remove-Item -LiteralPath $marker
    Remove-Item -LiteralPath $oldRoot
    Write-Host 'Previous empty folder removed.'
} catch {
    if (Test-Path -LiteralPath $oldRoot) { Set-Content -LiteralPath $marker -Value $projectRoot -Encoding UTF8 }
    throw 'Close programs using the previous folder, then run cleanup again.'
}
