# SPDX-License-Identifier: MIT
# Start llama-server for the 6 GB recipe, using the profile written by setup.ps1.
#   .\start-server.ps1 [-Dir D:\llm] [-NCpuMoe 32] [-Threads 6] [-Port 8080] [-NoMtp]
# Runs ..\nestjs-8gb\start-server.ps1 (same flags) with this profile's model, --n-cpu-moe and thread count.
# Tuning --n-cpu-moe: watch nvidia-smi during a long answer. If GPU memory is within ~0.3 GB of the card's size, or
# generation suddenly drops far below ~35 tok/s, raise it by 1 (each step moves ~0.23 GB of experts to RAM). If there
# is more than ~0.6 GB left, you may lower it by 1 for a little more speed. Without MTP (-NoMtp) use 2 less.
param(
    [string]$Dir = (Join-Path $env:USERPROFILE "contextstack-6gb"),
    [int]$NCpuMoe = 0,
    [int]$Threads = 0,
    [int]$Port = 8080,
    [switch]$NoMtp
)
$ErrorActionPreference = "Stop"
$pf = Join-Path $Dir "profile.json"
if (-not (Test-Path $pf)) { throw "$pf not found: run setup.ps1 first" }
$p = Get-Content $pf -Raw | ConvertFrom-Json
if ($NCpuMoe -le 0) { $NCpuMoe = if ($NoMtp) { $p.n_cpu_moe - 2 } else { $p.n_cpu_moe } }
if ($Threads -le 0) { $Threads = $p.threads }
$ErrorActionPreference = "Continue"  # llama-server logs to stderr; "Stop" would end it in PowerShell 5.1 when output is redirected
& (Join-Path $PSScriptRoot "..\nestjs-8gb\start-server.ps1") -Model $p.model -Server $p.server -NCpuMoe $NCpuMoe -Threads $Threads -Port $Port -NoMtp:$NoMtp
