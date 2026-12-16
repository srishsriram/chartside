# Send one fixed prompt to llama-server and print prompt and generation speed.
#
#   .\models\measure.ps1
#   .\models\measure.ps1 -BaseUrl http://localhost:8080 -MaxTokens 256
#
# Run it three times and take the median. cache_prompt is off so every run
# processes the full prompt, otherwise runs 2 and 3 would skip prompt processing.

[CmdletBinding()]
param(
    [string]$BaseUrl = 'http://localhost:8080',
    [ValidateRange(1, 8192)]
    [int]$MaxTokens = 256,
    [switch]$Json   # one JSON line instead of text, for evals/run_matrix.ps1
)

$ErrorActionPreference = 'Stop'

# Synthetic note. Invented for benchmarking; no real patient or identifiers.
$note = @'
CLINIC NOTE (SYNTHETIC TEST DATA)
Patient: synthetic test patient, 67-year-old male. Visit type: follow-up, internal medicine.

Chief complaint: Follow-up of type 2 diabetes and hypertension. Reports more fatigue over the past two months and mild ankle swelling in the evenings.

History of present illness: Type 2 diabetes diagnosed about nine years ago, managed with metformin 1000 mg twice daily. Home glucose readings mostly 140 to 190 mg/dL fasting. No hypoglycemic episodes. Hypertension for twelve years, on lisinopril 20 mg daily; home blood pressure readings around 145/88. Denies chest pain, orthopnea or paroxysmal nocturnal dyspnea. Walks about 20 minutes most days but has cut back because of fatigue. Diet includes frequent takeout meals. Former smoker, quit fifteen years ago with a 20 pack-year history. Drinks one or two beers on weekends.

Past medical history: type 2 diabetes mellitus, essential hypertension, hyperlipidemia, osteoarthritis of both knees, paroxysmal atrial fibrillation noted on a monitor three years ago.

Medications: metformin 1000 mg PO twice daily; lisinopril 20 mg PO daily; atorvastatin 40 mg PO nightly; apixaban 5 mg PO twice daily; acetaminophen 500 mg PO as needed for knee pain.

Allergies: sulfa drugs (rash).

Vitals: BP 148/90, HR 78 irregular, RR 16, temperature 36.8 C, SpO2 97% on room air, weight 98 kg, height 175 cm.

Exam: Alert, no distress. Irregularly irregular rhythm, no murmur. Lungs clear. Trace bilateral pitting edema at the ankles. Monofilament sensation reduced at both great toes. Knees with crepitus, no effusion.

Labs (drawn one week ago): HbA1c 8.4% (previous 7.6% six months ago). Creatinine 1.4 mg/dL (previous 1.1). eGFR 52 mL/min/1.73m2. Potassium 4.9 mmol/L. LDL 96 mg/dL. Urine albumin-to-creatinine ratio 85 mg/g.

Assessment: Type 2 diabetes with worsening glycemic control and new moderately increased albuminuria. Chronic kidney disease stage 3a, likely diabetic and hypertensive. Hypertension above goal. Paroxysmal atrial fibrillation on anticoagulation. Peripheral neuropathy. Mild peripheral edema, likely multifactorial.

Plan: Add empagliflozin 10 mg daily for glycemic, renal and cardiac benefit; review metformin dose given eGFR. Increase lisinopril to 40 mg daily and repeat basic metabolic panel in two weeks to check potassium and creatinine. Continue apixaban; confirm dose criteria against age, weight and creatinine. Refer to diabetes education and podiatry. Echocardiogram to evaluate edema. Return in six weeks.
'@

$body = @{
    messages     = @(
        @{ role = 'system'; content = 'You are a clinical documentation assistant. Answer concisely, using only the note provided.' },
        @{ role = 'user'; content = "$note`n`nSummarize this patient's active problems, current medications and plan in five bullet points." }
    )
    max_tokens   = $MaxTokens
    temperature  = 0
    seed         = 42
    stream       = $false
    cache_prompt = $false
} | ConvertTo-Json -Depth 5

$uri = "$($BaseUrl.TrimEnd('/'))/v1/chat/completions"
$sw = [System.Diagnostics.Stopwatch]::StartNew()
$response = Invoke-RestMethod -Uri $uri -Method Post -ContentType 'application/json; charset=utf-8' `
    -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 600
$sw.Stop()

$t = $response.timings
if (-not $t) { throw "No 'timings' in the response from $uri. Is this llama-server?" }

if ($Json) {
    return [ordered]@{
        prompt_tok_s = [math]::Round($t.prompt_per_second, 1)
        gen_tok_s = [math]::Round($t.predicted_per_second, 1)
    } | ConvertTo-Json -Compress
}

Write-Output "model:      $($response.model)"
Write-Output ('prompt:     {0} tokens  {1:N1} tok/s  ({2:N0} ms)' -f $t.prompt_n, $t.prompt_per_second, $t.prompt_ms)
Write-Output ('generation: {0} tokens  {1:N1} tok/s  ({2:N0} ms)' -f $t.predicted_n, $t.predicted_per_second, $t.predicted_ms)
Write-Output ('wall clock: {0:N0} ms' -f $sw.ElapsedMilliseconds)
