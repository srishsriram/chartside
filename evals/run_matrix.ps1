# Run the full eval matrix: every model profile, every suite, then the judge.
#
#   .\evals\run_matrix.ps1                     # the overnight run (about 10 hours)
#   .\evals\run_matrix.ps1 -Limit 2 -RunId try # every step on two cases per suite
#
# For each profile it starts llama-server, waits for /health, measures speed and memory,
# starts the API on port 8001 (tracing off) and runs the suites. Then it loads the 26B
# once more to judge every profile's summaries and open answers.
#
# Resumable: run the same command again. Finished steps are skipped (their summary JSON
# exists) and a half-finished suite continues from its JSONL. A step that fails restarts
# the model and the API and is tried again, up to $MaxAttempts; then the matrix moves on
# and lists it at the end. It stops only processes it started.

[CmdletBinding()]
param(
    [string]$RunId = 'm5',
    [int]$Limit = 0,
    [string[]]$Only = @()
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Results = Join-Path $Root 'evals\results'
$Logs = Join-Path $env:TEMP "chartside-matrix-$RunId"
New-Item -ItemType Directory -Force $Logs | Out-Null
$MaxAttempts = 3
$ApiUrl = 'http://127.0.0.1:8001'
$LlmUrl = 'http://127.0.0.1:8080'

$AllSuites = 'qa', 'calc', 'summary', 'open', 'safety'
$Matrix = @(
    @{ Name = 'e4b-q4'; Profile = 'e4b-q4'; NoThinking = $false; Suites = $AllSuites },
    @{ Name = 'e4b-q6'; Profile = 'e4b-q6'; NoThinking = $false; Suites = $AllSuites },
    @{ Name = 'e4b-q8'; Profile = 'e4b-q8'; NoThinking = $false; Suites = $AllSuites },
    @{ Name = 'quality-nothink'; Profile = 'quality'; NoThinking = $true; Suites = @('qa', 'calc') },
    @{ Name = 'quality'; Profile = 'quality'; NoThinking = $false; Suites = $AllSuites }
)
if ($Only) { $Matrix = @($Matrix | Where-Object { $Only -contains $_.Name }) }

$script:Server = $null
$script:Api = $null
$script:Failed = @()

function Write-Log([string]$Text) {
    $line = '{0}  {1}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Text
    Write-Host $line
    Add-Content -Path (Join-Path $Logs 'matrix.log') -Value $line -Encoding utf8
}

function Test-Port([int]$Port) {
    [bool](Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue)
}

function Wait-Healthy([string]$Url, $Process, [int]$Seconds) {
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while ($clock.Elapsed.TotalSeconds -lt $Seconds) {
        if ($Process.HasExited) { throw "process for $Url exited during startup (see $Logs)" }
        try {
            $reply = Invoke-WebRequest -Uri $Url -UseBasicParsing -TimeoutSec 5
            if ($reply.StatusCode -eq 200) { return [int]$clock.Elapsed.TotalSeconds }
        } catch { }
        Start-Sleep -Seconds 2
    }
    throw "$Url was not healthy after $Seconds s"
}

# taskkill /T takes the children too: serve.ps1 -> llama-server, uv -> uvicorn -> mcp_server.
function Stop-Tree($Process) {
    if ($Process -and -not $Process.HasExited) {
        & cmd /c "taskkill /PID $($Process.Id) /T /F >nul 2>&1"
        $Process.WaitForExit(15000) | Out-Null
    }
}

function Stop-All {
    Stop-Tree $script:Api; $script:Api = $null
    Stop-Tree $script:Server; $script:Server = $null
    $clock = [Diagnostics.Stopwatch]::StartNew()
    while (((Test-Port 8080) -or (Test-Port 8001)) -and $clock.Elapsed.TotalSeconds -lt 30) {
        Start-Sleep -Seconds 1
    }
}

function Start-Model($Row) {
    $serve = Join-Path $Root 'models\serve.ps1'
    $arguments = "-NoProfile -ExecutionPolicy Bypass -File `"$serve`" -Profile $($Row.Profile)"
    if ($Row.NoThinking) { $arguments += ' -NoThinking' }
    $script:Server = Start-Process powershell -ArgumentList $arguments -PassThru -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $Logs "$($Row.Name)-server.out.log") `
        -RedirectStandardError (Join-Path $Logs "$($Row.Name)-server.err.log")
    Wait-Healthy "$LlmUrl/health" $script:Server 900
}

function Start-Api($Row) {
    # Set here, so they win over .env: which model this is, where it runs, no tracing.
    $env:LLM_MODEL = $Row.Name
    $env:LLM_BASE_URL = "$LlmUrl/v1"
    $env:OTEL_SDK_DISABLED = 'true'
    $script:Api = Start-Process uv -PassThru -WindowStyle Hidden -WorkingDirectory $Root `
        -ArgumentList 'run --env-file .env uvicorn agent.api:app --host 127.0.0.1 --port 8001' `
        -RedirectStandardOutput (Join-Path $Logs "$($Row.Name)-api.out.log") `
        -RedirectStandardError (Join-Path $Logs "$($Row.Name)-api.err.log")
    Wait-Healthy "$ApiUrl/healthz" $script:Api 180 | Out-Null
}

function Get-VramMib { [int](& nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | Select-Object -First 1) }

function Get-RamPercent {
    $os = Get-CimInstance Win32_OperatingSystem
    [math]::Round(100 * (1 - $os.FreePhysicalMemory / $os.TotalVisibleMemorySize), 1)
}

function Get-Median([double[]]$Values) { ($Values | Sort-Object)[[math]::Floor($Values.Count / 2)] }

function Get-SpeedPath($Row) { Join-Path $Results "${RunId}_$($Row.Name)_speed.json" }

function Save-Peak($Row, [int]$Peak) {
    $path = Get-SpeedPath $Row
    if (-not (Test-Path $path)) { return }
    $speed = Get-Content $path -Raw -Encoding utf8 | ConvertFrom-Json
    if ($Peak -gt $speed.vram_peak_mib) { $speed.vram_peak_mib = $Peak; Save-Json $path $speed }
}

function Save-Speed($Row, [int]$LoadSeconds) {
    $out = Get-SpeedPath $Row
    if (-not $Row.Suites -or (Test-Path $out)) { return }   # the judge has no row of its own
    $measure = Join-Path $Root 'models\measure.ps1'
    & $measure -BaseUrl $LlmUrl -Json | Out-Null   # warm-up
    $runs = 1..3 | ForEach-Object { & $measure -BaseUrl $LlmUrl -Json | ConvertFrom-Json }
    $speed = [ordered]@{
        profile = $Row.Name
        load_seconds = $LoadSeconds
        vram_used_total_mib = Get-VramMib
        vram_peak_mib = 0
        ram_used_pct = Get-RamPercent
        prompt_tok_s = Get-Median @($runs.prompt_tok_s)
        gen_tok_s = Get-Median @($runs.gen_tok_s)
        method = 'models/measure.ps1, median of 3 after a warm-up; memory is the whole machine'
    }
    Save-Json $out $speed
    Write-Log "$($Row.Name): $($speed.prompt_tok_s) prompt tok/s, $($speed.gen_tok_s) gen tok/s, $($speed.vram_used_total_mib) MiB VRAM, $($speed.ram_used_pct)% RAM"
}

# Set-Content -Encoding utf8 adds a BOM in PowerShell 5.1, which Python's json rejects.
function Save-Json([string]$Path, $Value) {
    $text = ($Value | ConvertTo-Json -Depth 6) -replace "`r`n", "`n"
    [IO.File]::WriteAllText($Path, $text + "`n", (New-Object Text.UTF8Encoding $false))
}

# Run one step; returns its exit code. Output goes to a log. Samples VRAM as it runs.
function Invoke-Step($Row, [string]$Name, [string]$Arguments) {
    $process = Start-Process uv -PassThru -WindowStyle Hidden -WorkingDirectory $Root `
        -ArgumentList "run --env-file .env python -m $Arguments" `
        -RedirectStandardOutput (Join-Path $Logs "$Name.out.log") `
        -RedirectStandardError (Join-Path $Logs "$Name.err.log")
    $null = $process.Handle   # without this, ExitCode is empty after the process ends
    $peak = 0
    while (-not $process.HasExited) {
        $peak = [math]::Max($peak, (Get-VramMib))
        Start-Sleep -Seconds 5
    }
    $process.WaitForExit()
    Save-Peak $Row $peak
    Write-Log "${Name}: exit $($process.ExitCode), peak VRAM $peak MiB"
    return $process.ExitCode
}

function Start-Stack($Row) {
    Stop-All
    Write-Log "$($Row.Name): loading"
    $loadSeconds = Start-Model $Row
    Save-Speed $Row $loadSeconds
    Start-Api $Row
}

# Steps: @{ Name; Out; Arguments }. Skips finished ones; a failure restarts the stack.
function Invoke-Steps($Row, $Steps) {
    $todo = @($Steps | Where-Object { -not (Test-Path $_.Out) })
    if (-not $todo) { Write-Log "$($Row.Name): nothing left to do"; return }
    $up = $false
    foreach ($step in $todo) {
        $done = $false
        for ($attempt = 1; $attempt -le $MaxAttempts -and -not $done; $attempt++) {
            try {
                if (-not $up) { Start-Stack $Row; $up = $true }
                # A case can fail every time (a prompt too long for the context, say). The
                # last attempt writes the summary without it, and the summary counts it.
                $arguments = $step.Arguments
                if ($attempt -eq $MaxAttempts -and $arguments -like 'evals.run *') {
                    $arguments += ' --allow-missing'
                }
                $done = (Invoke-Step $Row $step.Name $arguments) -eq 0
            } catch {
                Write-Log "$($step.Name): $($_.Exception.Message)"
            }
            if (-not $done) { $up = $false }
        }
        if (-not $done) { $script:Failed += $step.Name; Write-Log "$($step.Name): giving up" }
    }
}

foreach ($port in 8080, 8001) {
    if (Test-Port $port) { throw "port $port is in use. Stop what is using it, then run this again." }
}

$saved = @{}
foreach ($name in 'LLM_MODEL', 'LLM_BASE_URL', 'OTEL_SDK_DISABLED') {
    $saved[$name] = [Environment]::GetEnvironmentVariable($name)
}
$judged = @()
try {
    Write-Log "matrix $RunId started, logs in $Logs"
    foreach ($row in $Matrix) {
        $run = "$RunId-$($row.Name)"
        $steps = foreach ($suite in $row.Suites) {
            $out = Join-Path $Results "${RunId}_$($row.Name)_$suite.json"
            $arguments = "evals.run --suite $suite --run-id $run --api $ApiUrl --profile $($row.Name) --out `"$out`""
            if ($Limit) { $arguments += " --limit $Limit" }
            @{ Name = "$($row.Name)-$suite"; Out = $out; Arguments = $arguments }
        }
        Invoke-Steps $row $steps
        if ($row.Suites -contains 'summary') { $judged += $run }
    }

    $judge = @{ Name = 'judge'; Profile = 'quality'; NoThinking = $false }
    $steps = @(@{
        Name = 'judge-check'; Out = (Join-Path $Results "${RunId}_judge_check.json")
        Arguments = "evals.faithfulness check --out `"$(Join-Path $Results "${RunId}_judge_check.json")`""
    })
    $steps += foreach ($run in $judged) {
        $out = Join-Path $Results "$($run -replace "^$RunId-", "${RunId}_")_faithfulness.json"
        @{ Name = "judge-$run"; Out = $out; Arguments = "evals.faithfulness judge --run-id $run --out `"$out`"" }
    }
    Invoke-Steps $judge $steps
} finally {
    Stop-All
    foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name]) }
}
if ($script:Failed) {
    Write-Log "finished with failures: $($script:Failed -join ', '). Run the same command to retry them."
    exit 1
}
Write-Log 'finished: every step has a result'
