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
    $lock=(Get-Content -LiteralPath "reports-ch1/registration/$Batch.json" -Raw -Encoding UTF8|ConvertFrom-Json)
    if ((Get-FileHash -LiteralPath "Run-Chapter1.ps1").Hash -ne $lock.files."Run-Chapter1.ps1"){throw "The original launcher signature changed"}
    $path="reports-ch1/versions/$Batch/calibration/ch1/livech.py"
    if ((Get-FileHash -LiteralPath $path).Hash -ne $lock.files.$path){throw 'unregistered runner'}
    $runner=(Resolve-Path -LiteralPath $path).Path
    $out=Join-Path $PSScriptRoot "reports-ch1/logs/$Batch-$(Get-Date -Format yyyyMMdd-HHmmss-fff).txt"
    Set-Location -LiteralPath calibration/v4live
    # Older imports prepend the V4 calibration directory, which also contains
    # stride.py. Resolve the declared, frozen module before the legacy imports.
    $motion="reports-ch1/versions/$Batch/calibration/ch1/stride.py"
    if($lock.files.$motion) {
        $registered=Join-Path $PSScriptRoot $motion
        if ((Get-FileHash -LiteralPath $registered).Hash -ne $lock.files.$motion){throw 'unregistered motion module'}
        $bootstrap='import sys,os,runpy; sys.argv=sys.argv[1:]; directory=os.path.dirname(sys.argv[0]); sys.path.insert(0,directory); import basech; sys.path.insert(0,directory); import stride; assert os.path.dirname(stride.__file__)==directory; runpy.run_path(sys.argv[0],run_name="__main__")'
        & .venv/Scripts/python.exe -u -B -c $bootstrap $runner $Batch 2>&1 |Tee-Object -LiteralPath $out
    } else {
        & .venv/Scripts/python.exe -u -B $runner $Batch 2>&1 |Tee-Object -LiteralPath $out
    }
    if($LASTEXITCODE){throw "Batch stopped, preserve $out"}
}finally{
    foreach($k in $names){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}
    Pop-Location
}
