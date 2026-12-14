# Model profiles shared by download.ps1 and serve.ps1.
# Dot-source it:  . "$PSScriptRoot\profiles.ps1"
#
# unsloth publishes only its "UD" (Unsloth Dynamic) quants for MedGemma 2,
# so there are no plain Q4_K_M / Q6_K / Q8_0 files to fetch.

$RepoRoot = Split-Path -Parent $PSScriptRoot

$ModelProfiles = [ordered]@{
    'quality' = @{ Repo = 'unsloth/medgemma-2-26B-A4B-it-GGUF'; File = 'medgemma-2-26B-A4B-it-UD-Q4_K_XL.gguf'; Moe = $true }
    'e4b-q4'  = @{ Repo = 'unsloth/medgemma-2-E4B-it-GGUF';     File = 'medgemma-2-E4B-it-UD-Q4_K_XL.gguf';     Moe = $false }
    'e4b-q6'  = @{ Repo = 'unsloth/medgemma-2-E4B-it-GGUF';     File = 'medgemma-2-E4B-it-UD-Q6_K_XL.gguf';     Moe = $false }
    'e4b-q8'  = @{ Repo = 'unsloth/medgemma-2-E4B-it-GGUF';     File = 'medgemma-2-E4B-it-UD-Q8_K_XL.gguf';     Moe = $false }
}

function Read-DotEnvValue([string]$Name) {
    $envFile = Join-Path $RepoRoot '.env'
    if (-not (Test-Path $envFile)) { return $null }
    $line = Get-Content $envFile | Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -First 1
    if (-not $line) { return $null }
    return ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
}

# MODELS_DIR comes from the environment, or from .env. It must be an absolute
# path outside the repo so weights can never be committed.
function Get-ModelsDir {
    $dir = $env:MODELS_DIR
    if (-not $dir) { $dir = Read-DotEnvValue 'MODELS_DIR' }
    if (-not $dir) {
        throw 'MODELS_DIR is not set. Set it in .env or the environment (see .env.example).'
    }
    if (-not [System.IO.Path]::IsPathRooted($dir)) {
        throw "MODELS_DIR must be an absolute path, got '$dir'."
    }
    $full = [System.IO.Path]::GetFullPath($dir).TrimEnd('\') + '\'
    $root = [System.IO.Path]::GetFullPath($RepoRoot).TrimEnd('\') + '\'
    if ($full.StartsWith($root, [System.StringComparison]::OrdinalIgnoreCase)) {
        throw "MODELS_DIR ($full) is inside the repo. Model weights must live outside it."
    }
    return $full.TrimEnd('\')
}

function Get-ModelPath([string]$Name) {
    $p = $ModelProfiles[$Name]
    $repoName = ($p.Repo -split '/')[1]
    return Join-Path (Join-Path (Get-ModelsDir) $repoName) $p.File
}
