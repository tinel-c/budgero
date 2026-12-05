#Requires -Version 5.1
<#
.SYNOPSIS
  Deploy Budgero to the BNAB VPS (/opt/budgero).
#>
[CmdletBinding()]
param(
  [ValidateSet('Official', 'Custom')]
  [string]$Mode = 'Official',
  [string]$SshHost = 'bnab-vps',
  [string]$RemoteDir = '/opt/budgero',
  [string]$ImageName = 'bnab-budgero:local',
  [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Test-Command([string]$Name) {
  return [bool](Get-Command $Name -ErrorAction SilentlyContinue)
}

function Invoke-Ssh([string]$RemoteCommand) {
  Write-Host "  ssh $SshHost -- $RemoteCommand"
  if ($DryRun) { return }
  ssh $SshHost -- $RemoteCommand
  if ($LASTEXITCODE -ne 0) {
    throw "SSH command failed (exit $LASTEXITCODE): $RemoteCommand"
  }
}

Write-Host "==> Deploy mode: $Mode"

$composeSrc = Join-Path $Root 'deploy\budgero'
if (-not (Test-Path $composeSrc)) {
  throw "Missing $composeSrc"
}

Write-Host "==> Sync deploy/budgero -> ${SshHost}:${RemoteDir}"
if (-not $DryRun) {
  ssh $SshHost -- "mkdir -p $RemoteDir"
  if ($LASTEXITCODE -ne 0) { throw "Failed to ensure remote dir" }
  scp -r "$composeSrc\*" "${SshHost}:${RemoteDir}/"
  if ($LASTEXITCODE -ne 0) { throw "scp failed" }
}
else {
  Write-Host "  [dry-run] scp -r deploy/budgero/* ${SshHost}:${RemoteDir}/"
}

if ($Mode -eq 'Official') {
  # Drop custom image pins so compose uses budgero/budgero:latest. Local-only
  # sidecars (cursor-openai-gateway) are not pulled from a registry.
  Invoke-Ssh @"
cd $RemoteDir && (test -f .env || cp .env.example .env) &&
sed -i '/^BUDGERO_IMAGE=/d' .env &&
sed -i '/^CURSOR_BRIDGE_IMAGE=/d' .env &&
docker compose pull budgero caddy &&
docker compose up -d --remove-orphans
"@
}
else {
  Write-Host "==> Building self-host frontend/binary locally"
  if (-not $DryRun) {
    & (Join-Path $Root 'scripts\bnab-build-selfhost.ps1')
  }
  else {
    Write-Host "  [dry-run] pwsh scripts/bnab-build-selfhost.ps1"
  }

  if (-not (Test-Command docker) -and -not $DryRun) {
    throw "Docker not found locally. Build on a machine with Docker, or use -Mode Official."
  }

  $tarPath = Join-Path $env:TEMP 'bnab-budgero-local.tar'
  Write-Host "==> Docker build selfhost-from-dist ($ImageName)"
  if (-not $DryRun) {
    docker build -f deploy/budgero/selfhost-from-dist.Dockerfile -t $ImageName .
    if ($LASTEXITCODE -ne 0) { throw "docker build failed" }
    docker save $ImageName -o $tarPath
    if ($LASTEXITCODE -ne 0) { throw "docker save failed" }
    scp $tarPath "${SshHost}:/tmp/bnab-budgero-local.tar"
    if ($LASTEXITCODE -ne 0) { throw "scp image tarball failed" }
  }
  else {
    Write-Host "  [dry-run] docker build/save + scp image tarball"
  }

  Invoke-Ssh "docker load -i /tmp/bnab-budgero-local.tar && cd $RemoteDir && (test -f .env || cp .env.example .env) && BUDGERO_IMAGE=$ImageName docker compose up -d"
}

Write-Host "==> Health check"
if ($DryRun) {
  Write-Host "  [dry-run] curl.exe -fsS https://bnab.top/api/v1/health"
}
else {
  curl.exe -fsS https://bnab.top/api/v1/health
  Write-Host ""
}

Write-Host "Deploy finished ($Mode)."
