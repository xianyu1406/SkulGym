param(
 [string]$Python="",
 [string[]]$Batch=@("all"),
 [ValidateSet("all","policy","history","receipts","tests","viewers")][string]$Section="all",
 [ValidateRange(1,6)][int]$Workers=3
)
$ErrorActionPreference='Stop'
Push-Location -LiteralPath $PSScriptRoot
$names=@('TEMP','TMP','TMPDIR','PYTHONPATH','PYTHONDONTWRITEBYTECODE','PYTHONUTF8','OPENBLAS_NUM_THREADS','OMP_NUM_THREADS','PYTHONNOUSERSITE')
$old=@{}
foreach($k in $names){$old[$k]=[Environment]::GetEnvironmentVariable($k,'Process')}
try {
 $root=(Resolve-Path '.').Path
 $env:PYTHONPATH=(Resolve-Path src).Path
 $env:PYTHONDONTWRITEBYTECODE='1'
 $env:PYTHONNOUSERSITE='1'
 $env:PYTHONUTF8='1'
 $env:OPENBLAS_NUM_THREADS='1'
 $env:OMP_NUM_THREADS='1'
 $tmp=(New-Item -Path '.local-ch1/tmp' -ItemType Directory -Force).FullName
 $env:TEMP=$tmp
 $env:TMP=$tmp
 $env:TMPDIR=$tmp
 if(-not $Python){
   if(-not (Test-Path -LiteralPath '.venv/Scripts/python.exe')){
     uv sync --frozen
     if($LASTEXITCODE){throw "dependency preparation failed"}
   }
   $Python=(Resolve-Path -LiteralPath '.venv/Scripts/python.exe').Path
 }
 if($Batch.Count -eq 1 -and $Batch[0] -eq 'all'){
   $Batch=@(Get-ChildItem reports-ch1/registration -File -Filter '*.json'| Sort-Object Name|ForEach-Object {$_.BaseName})
 }
 $rooms=@()
 $chapters=@()
 foreach($n in $Batch){
   if($n -notmatch '^[a-zA-Z0-9_-]{1,55}$'){throw "invalid name"}
   $entry=Get-Content -LiteralPath "reports-ch1/registration/$n.json" -Raw -Encoding utf8|ConvertFrom-Json
   if($entry.kind -in @('chapter-dev','chapter-eval','boss-dev')){$chapters+=$n}
   elseif($entry.kind -ne 'survey'){$rooms+=$n}
 }
 if($Section -in @('all','history')){
   & $Python -B -u calibration/ch1/recheck.py --history
   if($LASTEXITCODE){throw 'historical evidence'}
 }
 if($Section -in @('all','receipts') -and $rooms.Count){
   & $Python -ISB -u calibration/ch1/independent.py --root $root --runs @rooms
   if($LASTEXITCODE){throw 'independent chamber verification'}
 }
 if($Section -in @('all','receipts') -and $chapters.Count){
   & $Python -ISB -u calibration/ch1/independent_chapter.py --root $root --runs @chapters
   if($LASTEXITCODE){throw 'independent chapter verification'}
   $net=@($chapters|Where-Object {Test-Path -LiteralPath "reports-ch1/outgoing/$_/corrections.json"})
   if($net.Count){
     & $Python -ISB -u calibration/ch1/outledger.py --root $root --runs @net
     if($LASTEXITCODE){throw 'nested events'}
   }
 }
 if($Section -in @('all','policy')){
   & $Python -B -u calibration/ch1/recheck.py --workers $Workers --panels @Batch
   if($LASTEXITCODE){throw 'policy reproduction'}
 }
 if($Section -in @('all','tests')){
   $tests=@(Get-ChildItem -Path tests/test_ch1*.py -File|ForEach-Object {$_.FullName})
   & $Python -B -m pytest --noconftest -q --tb=short @tests
   if($LASTEXITCODE){throw 'unit tests'}
 }
 if($Section -in @('all','viewers')){
   foreach($v in Get-ChildItem -Path reports-ch1/replay -File -Filter '*.html'){
     $meta=Get-Content -LiteralPath ([IO.Path]::ChangeExtension($v.FullName,'json')) -Raw -Encoding utf8|ConvertFrom-Json
     if((Get-FileHash -LiteralPath $v.FullName).Hash -ne $meta.sha){throw 'viewer digest'}
     node calibration/ch1/check-monitor.cjs $v.FullName $meta.runs.Count
     if($LASTEXITCODE){throw 'telemetry viewer'}
   }
 }
 Write-Output "SkulGym chapter offline verification passed. $Section"
}finally{
 foreach($k in $names){[Environment]::SetEnvironmentVariable($k,$old[$k],'Process')}
 Pop-Location
}
