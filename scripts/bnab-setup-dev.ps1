#Requires -Version 5.1
<#
.SYNOPSIS
  Prepare a Windows workstation to build and run Budgero/BNAB locally (no Bash).
#>
[CmdletBinding()]
param(
  [switch]$SkipInstall
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Test-Command($Name) {
  return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Get-NodeMajor {
  $v = (node -v) -replace '^v', ''
  return [int]($v.Split('.')[0])
}

Write-Host "==> Checking prerequisites"

if (-not (Test-Command node)) {
  throw "Node.js not found. Install Node 22+ from https://nodejs.org"
}
$nodeMajor = Get-NodeMajor
if ($nodeMajor -lt 22) {
  throw "Node $nodeMajor detected; need Node 22+"
}
Write-Host "  node $(node -v)"

if (-not (Test-Command pnpm)) {
  Write-Host "  installing pnpm@11.1.2 via corepack..."
  corepack enable
  corepack prepare pnpm@11.1.2 --activate
}
Write-Host "  pnpm $(pnpm -v)"

$userGoBin = Join-Path $env:LOCALAPPDATA 'go\bin'
if (-not (Test-Command go) -and (Test-Path (Join-Path $userGoBin 'go.exe'))) {
  $env:PATH = "$userGoBin;$env:PATH"
  Write-Host "  prepended $userGoBin to PATH for this session"
}
if (-not (Test-Command go)) {
  throw "Go not found. Install Go 1.26+ from https://go.dev/dl/ (or extract to %LOCALAPPDATA%\go)"
}
Write-Host "  go $(go version)"

$gopathBin = Join-Path (go env GOPATH) 'bin'
if ($env:PATH -notlike "*$gopathBin*") {
  $env:PATH = "$gopathBin;$env:PATH"
  Write-Host "  prepended GOPATH\bin to PATH for this session"
}

if (-not (Test-Command air)) {
  Write-Host "  installing air..."
  go install github.com/air-verse/air@latest
}
Write-Host "  air ok"

if (-not $SkipInstall) {
  Write-Host "==> pnpm install"
  pnpm install
}

Write-Host "==> Building @budgero/core and @budgero/runtime"
pnpm --filter @budgero/runtime run build
pnpm --filter @budgero/core run build

Write-Host "==> go mod download (packages/server)"
Push-Location (Join-Path $Root 'packages\server')
try {
  go mod download
}
finally {
  Pop-Location
}

Write-Host ""
Write-Host "Setup complete."
Write-Host "  Dev:   pnpm run dev:selfhost   (http://localhost:5173 · API :3001)"
Write-Host "  Test:  pwsh scripts\bnab-test.ps1"
Write-Host "  Sync:  pwsh scripts\bnab-sync-upstream.ps1"
Write-Host "  Docs:  docs\BNAB-DEV.md"
