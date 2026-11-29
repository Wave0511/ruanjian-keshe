$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Runtime = if ($env:PRODUCT_AGENT_RUNTIME) { $env:PRODUCT_AGENT_RUNTIME } else { Join-Path $Root 'runtime' }
$StatePath = Join-Path $Runtime 'processes.json'
if (!(Test-Path -LiteralPath $StatePath)) { Write-Output 'No recorded service.'; exit 0 }
$State = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
$Api = Get-Process -Id $State.pid -ErrorAction SilentlyContinue
if ($Api -and $Api.StartTime.ToUniversalTime().Ticks.ToString() -eq $State.started_ticks) {
    Stop-Process -Id $Api.Id
    Write-Output 'Product agent stopped. Knowledge and history are retained.'
}
Remove-Item -LiteralPath $StatePath
