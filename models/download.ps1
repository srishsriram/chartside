# Fetch the GGUF for one profile, or for all of them, into MODELS_DIR.
#
#   .\models\download.ps1                  # all profiles
#   .\models\download.ps1 -Profile quality # just the 26B-A4B
#
# Needs the Hugging Face CLI (`hf`). Partial downloads resume; finished files are skipped.

[CmdletBinding()]
param(
    [ValidateSet('quality', 'e4b-q4', 'e4b-q6', 'e4b-q8')]
    [string]$Profile
)

$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\profiles.ps1"

if (-not (Get-Command hf -ErrorAction SilentlyContinue)) {
    throw 'The Hugging Face CLI (hf) is not on PATH. Install it, e.g. `uv tool install huggingface_hub`.'
}

$names = if ($Profile) { @($Profile) } else { @($ModelProfiles.Keys) }

foreach ($name in $names) {
    $p = $ModelProfiles[$name]
    $path = Get-ModelPath $name
    $dest = Split-Path -Parent $path
    New-Item -ItemType Directory -Force -Path $dest | Out-Null

    Write-Host "[$name] $($p.Repo) -> $path"
    # hf writes progress to stderr; under 'Stop', PowerShell 5.1 would treat that as fatal when redirected.
    $ErrorActionPreference = 'Continue'
    & hf download $p.Repo $p.File --local-dir $dest
    $ErrorActionPreference = 'Stop'
    if ($LASTEXITCODE -ne 0) { throw "hf download failed for '$name' (exit code $LASTEXITCODE)." }

    $file = Get-Item $path
    Write-Host ('[{0}] done: {1:N2} GB' -f $name, ($file.Length / 1GB))
}
