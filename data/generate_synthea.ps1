# Generate 100 synthetic patients with Synthea into data/raw/fhir/ (US Core on).
#
#   .\data\generate_synthea.ps1
#
# Seeds are fixed, so the same jar produces the same patients, and the eval
# answer keys built from them stay valid. data/raw/ is gitignored.

[CmdletBinding()]
param(
    [int]$Population = 100,
    [long]$Seed = 20261213
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $PSScriptRoot
. (Join-Path $RepoRoot 'scripts\dotenv.ps1')

$SyntheaVersion = 'v4.0.0'
$jar = $env:SYNTHEA_JAR
if (-not $jar) { $jar = Read-DotEnvValue 'SYNTHEA_JAR' }
if (-not $jar) { throw 'SYNTHEA_JAR is not set. Set it in .env (see .env.example).' }

if (-not (Test-Path $jar)) {
    New-Item -ItemType Directory -Force -Path (Split-Path -Parent $jar) | Out-Null
    $url = "https://github.com/synthetichealth/synthea/releases/download/$SyntheaVersion/synthea-with-dependencies.jar"
    Write-Host "Downloading Synthea $SyntheaVersion -> $jar"
    Invoke-WebRequest $url -OutFile $jar -UseBasicParsing
}

$java = if ($env:JAVA_HOME) { Join-Path $env:JAVA_HOME 'bin\java.exe' } else { 'java' }
if (-not (Get-Command $java -ErrorAction SilentlyContinue)) {
    throw 'Java not found. Install JDK 17+ (winget install EclipseAdoptium.Temurin.17.JDK).'
}

$out = Join-Path $RepoRoot 'data\raw'
$fhirDir = Join-Path $out 'fhir'
if (Test-Path $fhirDir) {
    Write-Host "Removing previous output in $fhirDir"
    Remove-Item -Recurse -Force $fhirDir
}

$synthArgs = @(
    '-jar', $jar,
    '-p', "$Population",
    '-s', "$Seed",
    '-cs', "$Seed",
    '-a', '30-90',
    '--generate.only_alive_patients', 'true',
    '--exporter.fhir.export', 'true',
    '--exporter.fhir.use_us_core_ig', 'true',
    '--exporter.hospital.fhir.export', 'false',
    '--exporter.practitioner.fhir.export', 'false',
    '--exporter.csv.export', 'false',
    '--exporter.baseDirectory', $out
)

# Synthea logs to stderr; don't let PowerShell 5.1 treat that as fatal.
$ErrorActionPreference = 'Continue'
& $java @synthArgs
$code = $LASTEXITCODE
$ErrorActionPreference = 'Stop'
if ($code -ne 0) { throw "Synthea failed (exit code $code)." }

$bundles = @(Get-ChildItem $fhirDir -Filter *.json)
Write-Host ("{0} patient bundles in {1}" -f $bundles.Count, $fhirDir)
