#Requires -Version 5.1
<#
.SYNOPSIS
  Run BNAB/Budgero typecheck, lint, and unit tests on Windows.
#>
[CmdletBinding()]
param(
  [switch]$SkipLint,
  [switch]$SkipAppLint
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Invoke-Step([string]$Label, [scriptblock]$Block) {
  Write-Host ""
  Write-Host "==> $Label"
  & $Block
  if ($LASTEXITCODE -ne 0 -and $null -ne $LASTEXITCODE) {
    throw "Step failed: $Label (exit $LASTEXITCODE)"
  }
}

Invoke-Step 'type-check:all' { pnpm run type-check:all }

if (-not $SkipLint) {
  Invoke-Step 'lint:core' { pnpm run lint:core }
  Invoke-Step 'lint:runtime' { pnpm run lint:runtime }
  if (-not $SkipAppLint) {
    $prev = $env:NODE_OPTIONS
    $env:NODE_OPTIONS = '--max-old-space-size=4096'
    try {
      Invoke-Step 'lint:app' { pnpm run lint:app }
    }
    finally {
      $env:NODE_OPTIONS = $prev
    }
  }
}

Invoke-Step 'test:core' { pnpm run test:core }
Invoke-Step 'test:runtime' { pnpm --dir packages/runtime run test }
Invoke-Step 'test:app' { pnpm run test:app }
Invoke-Step 'test:server' { pnpm run test:server }

Write-Host ""
Write-Host "All BNAB test steps passed."
