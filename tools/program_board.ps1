param(
    [switch]$CheckOnly,
    [switch]$Probe,
    [switch]$FpgaOnly,
    [string]$VitisRoot = 'C:\Xilinx\Vitis\2023.2',
    [ValidateRange(30,600)][int]$TimeoutSeconds = 180
)
$ErrorActionPreference = 'Stop'
try {
    if ($CheckOnly -and $Probe) { throw 'Choose CheckOnly or Probe.' }
    $projectRoot = Split-Path -Parent $PSScriptRoot
    $python = Get-Command python -ErrorAction Stop
    $arguments = @((Join-Path $projectRoot 'code/04_system/final/program_board.py'), '--vitis', $VitisRoot, '--timeout', "$TimeoutSeconds")
    if ($CheckOnly) { $arguments += '--check-only' }
    if ($Probe) { $arguments += '--probe' }
    if ($FpgaOnly) { $arguments += '--fpga-only' }
    & $python.Source @arguments
    exit $LASTEXITCODE
} catch {
    Write-Host "STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    exit 2
}
