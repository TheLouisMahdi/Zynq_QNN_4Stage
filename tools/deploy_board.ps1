param(
    [switch]$CheckOnly,
    [string]$AdapterName = 'Ethernet',
    [string]$VitisRoot = 'C:\Xilinx\Vitis\2023.2',
    [ValidateRange(0,9)][int]$Camera = 0
)
$ErrorActionPreference = 'Stop'
$projectRoot = Split-Path -Parent $PSScriptRoot
Set-Location -LiteralPath $projectRoot
$transcriptStarted = $false
try {
    $pythonCommand = Get-Command python -ErrorAction Stop
    foreach ($toolName in @('xsct.bat', 'hw_server.bat')) {
        $toolPath = Join-Path $VitisRoot "bin\$toolName"
        if (-not (Test-Path -LiteralPath $toolPath -PathType Leaf)) {
            throw "Missing Xilinx tool: $toolPath. Supply -VitisRoot with the Vitis 2023.2 installation path."
        }
    }
    Write-Host '[1/4] Checking deployment files (no board access)...'
    & $pythonCommand.Source 'code/04_system/final/launch_live.py' --camera $Camera --allow-untrained --preflight
    if ($LASTEXITCODE -ne 0) { throw 'File checks failed. No network settings or board programming were attempted.' }
    if ($CheckOnly) {
        Write-Host 'Offline checks passed. Hardware operation has NOT been verified.'
        exit 0
    }
    $identity = [Security.Principal.WindowsIdentity]::GetCurrent()
    $principal = New-Object Security.Principal.WindowsPrincipal($identity)
    if (-not $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
        throw 'Open PowerShell with Run as administrator, then repeat the command.'
    }
    $adapter = Get-NetAdapter -Name $AdapterName -ErrorAction Stop
    if ($adapter.Status -ne 'Up') {
        throw "Adapter '$AdapterName' is not Up. Connect Ethernet, power on the board, and check the link LEDs. No IP change was made."
    }
    $otherAddress = @(Get-NetIPAddress -AddressFamily IPv4 -ErrorAction SilentlyContinue |
        Where-Object { $_.InterfaceIndex -ne $adapter.ifIndex -and $_.IPAddress -like '192.168.1.*' })
    if ($otherAddress.Count -gt 0) {
        throw 'Another adapter already uses 192.168.1.x. Resolve the competing subnet/route before deployment; no IP change was made.'
    }
    $logDirectory = Join-Path $projectRoot 'artifacts\logs\live_deployment'
    New-Item -ItemType Directory -Path $logDirectory -Force | Out-Null
    $runStamp = Get-Date -Format 'yyyyMMdd_HHmmss'
    $networkSnapshot = [ordered]@{
        adapter = $AdapterName
        ipv4 = @(Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Select-Object IPAddress, PrefixLength, PrefixOrigin)
        interface = @(Get-NetIPInterface -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 |
            Select-Object Dhcp, InterfaceMetric)
        defaultRoutes = @(Get-NetRoute -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 -ErrorAction SilentlyContinue |
            Where-Object DestinationPrefix -eq '0.0.0.0/0' | Select-Object NextHop, RouteMetric)
    }
    $networkSnapshot | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath (Join-Path $logDirectory "network_before_$runStamp.json") -Encoding UTF8
    Start-Transcript -Path (Join-Path $logDirectory "deployment_$runStamp.log") | Out-Null
    $transcriptStarted = $true
    Write-Host '[2/4] Setting board Ethernet adapter to 192.168.1.20/24 (no gateway)...'
    & netsh interface ipv4 set address "name=$AdapterName" source=static address=192.168.1.20 mask=255.255.255.0 gateway=none
    if ($LASTEXITCODE -ne 0) { throw 'Ethernet IP configuration failed. Board programming was not attempted.' }
    Write-Host '[3/4] JTAG: program FPGA, initialize PS/DDR, load and run ARM...'
    Write-Host '[4/4] Wait for board TCP, open webcam/dashboard, configure model and start inference...'
    Write-Host 'The current model is UNTRAINED; output is an engineering demonstration.'
    & $pythonCommand.Source 'code/04_system/final/launch_live.py' --camera $Camera --allow-untrained --vitis $VitisRoot
    if ($LASTEXITCODE -ne 0) {
        throw 'Deployment/GUI returned an error. See jtag.log, hw_server.log, and this deployment log. The Ethernet IP remains 192.168.1.20; no automatic retry is performed.'
    }
    Write-Host 'Launcher/GUI exited normally. This alone does not certify accuracy or physical performance.'
}
catch {
    Write-Host "STOPPED: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host 'Do not advance after an error. Fix the reported cause, then repeat deployment.'
    exit 1
}
finally {
    if ($transcriptStarted) { Stop-Transcript | Out-Null }
}
