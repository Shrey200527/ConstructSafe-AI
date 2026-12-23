$ErrorActionPreference = 'Stop'

$projectRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$inputDir = Join-Path $projectRoot 'input'
$outputDir = Join-Path $projectRoot 'output'
$config = Join-Path $projectRoot 'ai\configs\model_config.yaml'
$pythonCommand = Get-Command python -ErrorAction SilentlyContinue

if (-not $pythonCommand) {
    throw 'Python was not found on PATH.'
}
if (-not (Test-Path -LiteralPath $config -PathType Leaf)) {
    throw "Model configuration not found: $config"
}

New-Item -ItemType Directory -Path $inputDir,$outputDir -Force | Out-Null
$env:PYTHONPATH = $projectRoot
$videos = @(Get-ChildItem -LiteralPath $inputDir -File | Where-Object {
    $_.Extension.ToLowerInvariant() -in @('.mp4', '.mov', '.avi', '.mkv')
})

if ($videos.Count -eq 0) {
    Write-Output "No supported videos found in $inputDir"
    exit 0
}

$failures = @()
foreach ($video in $videos) {
    $runName = '{0}-{1}' -f $video.BaseName, (Get-Date -Format 'yyyyMMdd-HHmmss')
    $runOutput = Join-Path $outputDir $runName
    Write-Output "Processing $($video.Name)"
    & $pythonCommand.Source (Join-Path $projectRoot 'run_pipeline_entry.py') `
        $video.FullName $runOutput --config $config
    if ($LASTEXITCODE -ne 0) {
        $failures += "$($video.Name) (exit code $LASTEXITCODE)"
    }
}

if ($failures.Count -gt 0) {
    throw "Pipeline failed for: $($failures -join ', ')"
}
