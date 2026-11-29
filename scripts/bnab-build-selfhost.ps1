#Requires -Version 5.1
<#
.SYNOPSIS
  Build the self-host frontend and Go binary (cmd/selfhost) on Windows.
#>
[CmdletBinding()]
param(
  [switch]$SkipFrontend
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$appDist = Join-Path $Root 'packages\app\dist'
$serverDist = Join-Path $Root 'packages\server\dist'
$outExe = Join-Path $Root 'packages\server\budgero.exe'

Write-Host "==> Ensuring core/runtime builds"
pnpm --filter @budgero/runtime run build
pnpm --filter @budgero/core run build

if (-not $SkipFrontend) {
  Write-Host "==> Vite self-host frontend build"
  $env:VITE_SELF_HOSTABLE = 'true'
  pnpm --filter @budgero/app run build
}

if (-not (Test-Path $appDist)) {
  throw "Missing $appDist — frontend build failed"
}

Write-Host "==> Copy packages/app/dist -> packages/server/dist (go:embed)"
if (Test-Path $serverDist) {
  Remove-Item -Recurse -Force $serverDist
}
Copy-Item -Recurse $appDist $serverDist

Write-Host "==> go build ./cmd/selfhost"
Push-Location (Join-Path $Root 'packages\server')
try {
  go build -o budgero.exe .\cmd\selfhost
}
finally {
  Pop-Location
}

if (-not (Test-Path $outExe)) {
  throw "Expected binary not found: $outExe"
}

Write-Host ""
Write-Host "Self-host build OK: $outExe"
Write-Host "  Run:  packages\server\budgero.exe serve"
Write-Host "  Or:   pwsh scripts\bnab-deploy.ps1 -Mode Custom"
