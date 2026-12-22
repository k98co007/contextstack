# SPDX-License-Identifier: MIT
# One-time setup for the 6 GB recipe (Windows, NVIDIA GPU). Checks the PC, downloads a pinned official llama.cpp
# release and Unsloth's UD-IQ2_XXS model files, and verifies every download against the sha256 in models.json.
#   .\setup.ps1 [-Dir D:\llm] [-Force]
# Nothing is installed system-wide; everything goes into -Dir (default: %USERPROFILE%\contextstack-6gb).
# Re-running is safe: complete, verified files are kept and partial downloads are resumed.
param(
    [string]$Dir = (Join-Path $env:USERPROFILE "contextstack-6gb"),
    [switch]$Force           # skip the hardware checks
)
$ErrorActionPreference = "Stop"
$cfg = Get-Content (Join-Path $PSScriptRoot "models.json") -Raw | ConvertFrom-Json
function GB($b) { [math]::Round($b / 1GB, 1) }

# ---------------------------------------------------------------- 1. hardware
$gpu = $null; $gname = "?"; $vram = 0; $driver = "?"
try { $gpu = (& nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader,nounits 2>$null | Select-Object -First 1) } catch {}
if ($gpu) { $p = $gpu.Split(","); $gname = $p[0].Trim(); $vram = [double]$p[1].Trim() / 1024; $driver = $p[2].Trim() }
$ram = (Get-CimInstance Win32_ComputerSystem).TotalPhysicalMemory / 1GB
$cores = (Get-CimInstance Win32_Processor | Measure-Object -Property NumberOfCores -Sum).Sum
Write-Host ("GPU: {0}, {1:N1} GB VRAM, driver {2}   RAM: {3:N1} GB   CPU cores: {4}" -f $gname, $vram, $driver, $ram, $cores)
if (-not $Force) {
    if (-not $gpu) { Write-Warning "nvidia-smi not found: this recipe needs an NVIDIA GPU with a current driver. (-Force to continue anyway)"; exit 1 }
    if ($vram -lt 5.8) { Write-Warning "Less than 6 GB of VRAM: the server will not fit. (-Force to continue anyway)"; exit 1 }
    if ($ram -lt 15) { Write-Warning "Less than 16 GB of RAM: the model will page from disk. (-Force to continue anyway)"; exit 1 }
    if ([int]($driver.Split(".")[0]) -lt 551) { Write-Warning "Driver $driver is older than the CUDA 12.4 minimum (551.61): update the NVIDIA driver first."; exit 1 }
}
if ($vram -ge 7.8 -and $ram -ge 31) {
    Write-Host "Note: with 8 GB+ VRAM and 32 GB+ RAM, the Q4 model of recipes/nestjs-8gb is faster at reading prompts." -ForegroundColor Yellow
}

# ---------------------------------------------------------------- 2. disk
New-Item -ItemType Directory -Force -Path $Dir | Out-Null
$Dir = (Resolve-Path $Dir).Path
$models = Join-Path $Dir "models"; $bin = Join-Path $Dir "llama.cpp"; $dl = Join-Path $Dir "downloads"
New-Item -ItemType Directory -Force -Path $models, $bin, $dl | Out-Null
$items = @()
foreach ($f in $cfg.llama_cpp.windows) { $items += [pscustomobject]@{ url = $f.url; sha256 = $f.sha256; size = [int64]$f.size; out = (Join-Path $dl ([IO.Path]::GetFileName($f.url))) } }
foreach ($f in $cfg.model.files) {
    $items += [pscustomobject]@{ url = "https://huggingface.co/$($cfg.model.repo)/resolve/main/$($f.path)"; sha256 = $f.sha256; size = [int64]$f.size; out = (Join-Path $models ([IO.Path]::GetFileName($f.path))) }
}
$need = [int64]0; foreach ($i in $items) { $have = 0; if (Test-Path $i.out) { $have = (Get-Item $i.out).Length }; $need += [math]::Max([int64]0, $i.size - $have) }
$free = (Get-PSDrive -Name (Split-Path -Qualifier $Dir).TrimEnd(":")).Free
Write-Host ("Download still needed: {0} GB, free on {1}: {2} GB" -f (GB $need), (Split-Path -Qualifier $Dir), (GB $free))
if ($free -lt $need + 2GB) { Write-Warning "Not enough free disk space (need download + 2 GB)."; exit 1 }

# ---------------------------------------------------------------- 3. downloads (resumable) + sha256
function Get-Verified($i) {
    if ((Test-Path $i.out) -and (Get-Item $i.out).Length -eq $i.size) {
        Write-Host "checking $([IO.Path]::GetFileName($i.out)) ..."
        if ((Get-FileHash $i.out -Algorithm SHA256).Hash.ToLower() -eq $i.sha256) { Write-Host "  ok (already downloaded)"; return }
        Remove-Item $i.out
    }
    Write-Host "downloading $($i.url) ($(GB $i.size) GB)"
    # Windows PowerShell 5.1 turns curl's progress output into a terminating error under "Stop" when output is redirected.
    # The size and sha256 checks below still catch a failed download. The setting is local to this function.
    $ErrorActionPreference = "Continue"
    for ($try = 1; $try -le 5 -and -not ((Test-Path $i.out) -and (Get-Item $i.out).Length -eq $i.size); $try++) {
        & curl.exe -L --fail --retry 5 --retry-delay 5 -C - -o $i.out $i.url   # resumes after a dropped connection
    }
    $ErrorActionPreference = "Stop"
    if (-not ((Test-Path $i.out) -and (Get-Item $i.out).Length -eq $i.size)) { throw "download incomplete: $($i.url) (re-run setup.ps1 to resume)" }
    $h = (Get-FileHash $i.out -Algorithm SHA256).Hash.ToLower()
    if ($h -ne $i.sha256) { Remove-Item $i.out; throw "sha256 mismatch for $($i.out): got $h, expected $($i.sha256). The file was deleted; re-run." }
    Write-Host "  ok (sha256 verified)"
}
foreach ($i in $items) { Get-Verified $i }

# ---------------------------------------------------------------- 4. unpack llama.cpp, write the profile
foreach ($i in $items | Where-Object { $_.out -like "*.zip" }) { Expand-Archive -Path $i.out -DestinationPath $bin -Force }
$server = Join-Path $bin "llama-server.exe"
if (-not (Test-Path $server)) { throw "llama-server.exe not found after unpacking" }
[pscustomobject]@{
    model = (Join-Path $models ([IO.Path]::GetFileName($cfg.model.files[0].path))); server = $server
    n_cpu_moe = $cfg.server.n_cpu_moe; threads = [math]::Max(1, [int]$cores); llama_cpp = $cfg.llama_cpp.version
} | ConvertTo-Json | Set-Content -Encoding utf8 (Join-Path $Dir "profile.json")
Write-Host ""
Write-Host "Done. Start the server with:" -ForegroundColor Green
$hint = "  .\start-server.ps1"
if ($Dir -ne (Join-Path $env:USERPROFILE "contextstack-6gb")) { $hint += " -Dir '$Dir'" }
Write-Host $hint
Write-Host "Then point your editor's OpenAI-compatible endpoint at http://127.0.0.1:8080/v1, or run fixloop (see README)."
