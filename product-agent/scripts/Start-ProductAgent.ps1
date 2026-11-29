param([int]$Port = 8010, [switch]$Install, [switch]$SkipBuild, [switch]$OpenBrowser)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
Set-Location -LiteralPath $Root
$Python = Join-Path $Root '.venv\Scripts\python.exe'
$Cache = if (Test-Path 'E:\CodexWork') { 'E:\CodexWork\cache' } else { Join-Path $Root '.cache' }
$TaskTemp = Join-Path $Cache 'tmp'
New-Item -ItemType Directory -Force -Path $TaskTemp | Out-Null
$env:PIP_CACHE_DIR = Join-Path $Cache 'pip'
$env:npm_config_cache = Join-Path $Cache 'npm'
$env:TEMP = $TaskTemp
$env:TMP = $TaskTemp
$env:PYTHONUTF8 = '1'
if (!(Test-Path -LiteralPath $Python)) {
    & python -m venv .venv
    if ($LASTEXITCODE -ne 0) { throw 'Could not create the Python environment.' }
    $Install = $true
}
if ($Install) {
    $DependencyFile = if (Test-Path 'requirements-lock.txt') { 'requirements-lock.txt' } else { 'requirements.txt' }
    $TorchRequirement = if ($DependencyFile -eq 'requirements-lock.txt') { Get-Content requirements-lock.txt | Where-Object { $_ -match '^torch==' } | Select-Object -First 1 } else { 'torch' }
    & $Python -m pip install $TorchRequirement --index-url https://download.pytorch.org/whl/cpu
    if ($LASTEXITCODE -ne 0) { throw 'PyTorch installation failed.' }
    & $Python -m pip install -r $DependencyFile
    if ($LASTEXITCODE -ne 0) { throw 'Python dependency installation failed.' }
}
if (!$SkipBuild) {
    Push-Location frontend
    try {
        if (!(Test-Path node_modules)) {
            & npm.cmd ci
            if ($LASTEXITCODE -ne 0) { throw 'Frontend dependency installation failed.' }
        }
        & npm.cmd run build
        if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    } finally { Pop-Location }
}
if (!(Test-Path 'frontend\dist\index.html')) { throw 'Build the frontend first.' }
$Runtime = if ($env:PRODUCT_AGENT_RUNTIME) { $env:PRODUCT_AGENT_RUNTIME } else { Join-Path $Root 'runtime' }
New-Item -ItemType Directory -Force -Path $Runtime | Out-Null
$StatePath = Join-Path $Runtime 'processes.json'
if (Test-Path -LiteralPath $StatePath) {
    $Old = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    $Existing = Get-Process -Id $Old.pid -ErrorAction SilentlyContinue
    if ($Existing -and $Existing.StartTime.ToUniversalTime().Ticks.ToString() -eq $Old.started_ticks) {
        try {
            $Health = Invoke-RestMethod "$($Old.url)/api/health" -TimeoutSec 3
            if ($Health.service -eq 'product-document-agent') {
                Write-Output "Already running: $($Old.url)"
                if ($OpenBrowser) { Start-Process $Old.url }
                exit 0
            }
        } catch {}
    }
}
$Listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $Port)
try { $Listener.Start(); $Listener.Stop() } catch { throw "Port $Port is busy. Choose another -Port." }
$Api = Start-Process -FilePath $Python -ArgumentList "-m uvicorn app.api:app --host 127.0.0.1 --port $Port" -WorkingDirectory $Root -WindowStyle Hidden -PassThru -RedirectStandardOutput (Join-Path $Runtime 'api.stdout.log') -RedirectStandardError (Join-Path $Runtime 'api.stderr.log')
$Url = "http://127.0.0.1:$Port"
@{ pid=$Api.Id; started_ticks=$Api.StartTime.ToUniversalTime().Ticks.ToString(); url=$Url } | ConvertTo-Json | Set-Content -LiteralPath $StatePath -Encoding UTF8
for ($i=0; $i -lt 60; $i++) {
    Start-Sleep -Milliseconds 500
    try {
        $Health = Invoke-RestMethod "$Url/api/health" -TimeoutSec 2
        if ($Health.service -eq 'product-document-agent') {
            Write-Output "Product agent ready: $Url"
            if ($OpenBrowser) { Start-Process $Url }
            exit 0
        }
    } catch {}
    if ($Api.HasExited) { throw "Service exited; check $Runtime\api.stderr.log" }
}
throw "Startup timed out; check $Runtime\api.stderr.log"
