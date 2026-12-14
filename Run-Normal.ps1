param([Parameter(Mandatory=$true)][ValidatePattern('^[a-zA-Z0-9_-]{1,55}$')][string]$Batch)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
$names=@('TEMP','TMP','TMPDIR','PYTHONPATH','PYTHONDONTWRITEBYTECODE','PYTHONUTF8','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','PYTHONNOUSERSITE')
$old=@{}
foreach($k in $names){$old[$k]=[Environment]::GetEnvironmentVariable($k,'Process')}
try{
    $env:PYTHONPATH=''
    $env:PYTHONDONTWRITEBYTECODE='1'
    $env:PYTHONUTF8='1'
    $env:PYTHONNOUSERSITE='1'
    $env:OPENBLAS_NUM_THREADS='1'
    $env:OMP_NUM_THREADS='1'
    $work=(New-Item -ItemType Directory -Force -Path '../../work/chapter1/tmp').FullName
    $env:TEMP=$work
    $env:TMP=$work
    $env:TMPDIR=$work
    $lock=(Get-Content -LiteralPath "reports-normal/registration/$Batch.json" -Raw -Encoding UTF8|ConvertFrom-Json)
    $path="reports-normal/versions/$Batch/calibration/normal/livech.py"
    if ((Get-FileHash -LiteralPath $path).Hash -ne $lock.files.$path){throw 'unregistered runner'}
    $runner=(Resolve-Path -LiteralPath $path).Path
    $out=Join-Path $PSScriptRoot "reports-normal/logs/$Batch-$(Get-Date -Format yyyyMMdd-HHmmss-fff).txt"
    Set-Location -LiteralPath calibration/v4live
    & .venv/Scripts/python.exe -u -B $runner $Batch 2>&1 |Tee-Object -LiteralPath $out
    if($LASTEXITCODE){throw "Batch stopped, preserve $out"}
}finally{
    foreach($k in $names){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}
    Pop-Location
}
