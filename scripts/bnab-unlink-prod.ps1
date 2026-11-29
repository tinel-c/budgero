#Requires -Version 5.1
<#
.SYNOPSIS
  Point local Vite back at the local API (:3001). Optionally remove localhost from VPS WS allow-list.
#>
[CmdletBinding()]
param(
  [string]$SshHost = 'bnab-vps',
  [string]$RemoteDir = '/opt/budgero',
  [string]$LocalOrigin = 'http://localhost:5173',
  [switch]$RemoveRemoteAllow
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$appEnv = Join-Path $Root 'packages\app\.env.development.local'

if (Test-Path $appEnv) {
  Remove-Item -Force $appEnv
  Write-Host "Removed $appEnv"
}
else {
  Write-Host "No $appEnv present (already local)."
}

if ($RemoveRemoteAllow) {
  Write-Host "==> Removing $LocalOrigin from VPS WEBSOCKET_ALLOWED_ORIGINS"
  $remote = "cd $RemoteDir && sed -i 's|,$LocalOrigin||g; s|$LocalOrigin,||g; s|$LocalOrigin||g' .env && grep WEBSOCKET_ALLOWED_ORIGINS .env && docker compose up -d"
  ssh $SshHost -- $remote
  if ($LASTEXITCODE -ne 0) { throw "Remote WS allow-list cleanup failed" }
}

Write-Host "Unlinked. Restart pnpm run dev:selfhost to use http://localhost:3001 again."
Write-Host "Local-only login user is admin (password printed once in the Air/server console on first boot)."
