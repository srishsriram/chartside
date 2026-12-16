# Launch llama-server on port 8080 for one model profile.
#
#   .\models\serve.ps1 -Profile quality              # 26B-A4B, experts of the first 18 layers in system RAM
#   .\models\serve.ps1 -Profile quality -CpuMoe 20   # more experts in RAM, less VRAM
#   .\models\serve.ps1 -Profile e4b-q4               # E4B, fully on the GPU
#   .\models\serve.ps1 -Profile quality -NoThinking # reasoning off
#   .\models\serve.ps1 -Profile quality -DryRun      # print the command and exit
#
# Tune -CpuMoe down until VRAM is nearly full (~11 GB on the 3080 Ti).

[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('quality', 'e4b-q4', 'e4b-q6', 'e4b-q8')]
    [string]$Profile,

    [ValidateRange(0, 999)]
    [int]$CpuMoe = 18,   # tuned in M1: ~11 GB VRAM, ~74% RAM (see evals/results/m1_baseline.json)

    [ValidateRange(512, 131072)]
    [int]$Context = 16384,

    # Turn the model's reasoning off (the eval matrix compares both).
    [switch]$NoThinking,

    [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\profiles.ps1"

$model = Get-ModelPath $Profile

$llamaArgs = @(
    '-m', $model,
    '-ngl', '99',
    '-c', "$Context",
    '-fa', 'on',
    '-ctk', 'q8_0', '-ctv', 'q8_0',
    '--jinja',
    '--port', '8080',
    # No mmap: with mmap Windows keeps the whole GGUF resident (15.9 GB for the 26B),
    # including tensors already copied to the GPU, which pushes RAM past 90%.
    '--load-mode', 'none'
)

if ($ModelProfiles[$Profile].Moe) {
    $llamaArgs += @('--n-cpu-moe', "$CpuMoe")
} elseif ($PSBoundParameters.ContainsKey('CpuMoe')) {
    Write-Warning "-CpuMoe only applies to the quality profile; ignoring it for '$Profile'."
}

if ($NoThinking) { $llamaArgs += @('--reasoning', 'off') }

# LLAMA_SERVER (environment or .env) points at a specific build, e.g. the CUDA release.
$server = $env:LLAMA_SERVER
if (-not $server) { $server = Read-DotEnvValue 'LLAMA_SERVER' }
if (-not $server) { $server = 'llama-server' }

$shown = ($llamaArgs | ForEach-Object { if ($_ -match '\s') { "`"$_`"" } else { $_ } }) -join ' '
Write-Host "$server $shown"

$modelExists = Test-Path $model
if ($DryRun) {
    if (-not $modelExists) { Write-Warning "Model file not downloaded yet: $model" }
    return
}

if (-not $modelExists) {
    throw "Model not found: $model. Run .\models\download.ps1 -Profile $Profile"
}
if (-not (Get-Command $server -ErrorAction SilentlyContinue)) {
    throw "llama-server not found at '$server'. Set LLAMA_SERVER in .env to the CUDA build's llama-server.exe."
}

# llama-server logs to stderr. With 'Stop', Windows PowerShell 5.1 turns the first
# redirected stderr line into a terminating error, so relax it for the native call.
$ErrorActionPreference = 'Continue'
& $server @llamaArgs
exit $LASTEXITCODE
