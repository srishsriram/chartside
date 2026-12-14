# Read one value from the repo's .env. Dot-source it:  . "$RepoRoot\scripts\dotenv.ps1"
# The process environment wins over .env, so callers check $env:NAME first.

function Read-DotEnvValue([string]$Name) {
    $envFile = Join-Path (Split-Path -Parent $PSScriptRoot) '.env'
    if (-not (Test-Path $envFile)) { return $null }
    $line = Get-Content $envFile | Where-Object { $_ -match "^\s*$Name\s*=" } | Select-Object -First 1
    if (-not $line) { return $null }
    return ($line -split '=', 2)[1].Trim().Trim('"').Trim("'")
}
