# SPDX-License-Identifier: MIT
# Start llama-server with the recommended settings for an 8 GB GPU + 32 GB RAM (Qwen4-35B-A3B UD-Q4_K_M).
#   .\start-server.ps1 -Model D:\models\Qwen4-35B-A3B-UD-Q4_K_M-00001-of-00002.gguf [-NCpuMoe 35] [-Server .\llama.cpp\llama-server.exe]
# Raise -NCpuMoe by 1 if the GPU is shared with other apps and VRAM use reaches the ceiling (see README).
param(
    [Parameter(Mandatory = $true)][string]$Model,
    [int]$NCpuMoe = 35,
    [int]$Ctx = 32768,
    [int]$Port = 8080,
    [string]$Server = "llama-server",
    [int]$Threads = 0,            # 0 = llama.cpp default; the 6 GB recipe passes the physical core count
    [switch]$NoMtp
)
$argv = @(
    "-m", $Model,
    "-ngl", "99",                 # all layers on the GPU ...
    "--n-cpu-moe", "$NCpuMoe",    # ... except the routed-expert weights of the first N layers, which stay in RAM
    "-c", "$Ctx",                 # 32k: KB (~16k) + notes (<=8k) + job frame
    "-fa", "on",
    "-ctk", "q8_0", "-ctv", "q8_0",   # half-size KV cache, no measurable quality change
    "-np", "1",                   # one slot = one prompt cache; the context stack relies on it
    "--jinja",                    # model's own chat template (thinking on/off switch)
    "--host", "127.0.0.1", "--port", "$Port"
)
if ($Threads -gt 0) { $argv += @("-t", "$Threads") }
if (-not $NoMtp) { $argv += @("--spec-type", "draft-mtp") }   # built-in multi-token-prediction drafter: +40% generation speed
Write-Host "$Server $($argv -join ' ')"
& $Server @argv
