param([string]$Game = 'D:\SteamLibrary\steamapps\common\Skul')
$ErrorActionPreference = 'Stop'
$managed = Join-Path $Game 'Skul_Data\Managed'
$core = Join-Path $Game 'BepInEx\core'
$unity = Join-Path $Game '2020.3.34'
$compiler = "$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$out = Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Force -Path $out | Out-Null
$refs = @('mscorlib','System','System.Core','UnityEngine','UnityEngine.CoreModule','UnityEngine.Physics2DModule','UnityEngine.JSONSerializeModule','UnityEngine.AudioModule','UnityEngine.InputLegacyModule','UnityEngine.AnimationModule','UnityEngine.UIModule') | ForEach-Object {
    $lib = Join-Path $unity "$_.dll"
    if (!(Test-Path -LiteralPath $lib)) { $lib = Join-Path $managed "$_.dll" }
    "/reference:$lib"
}
$refs += @('Assembly-CSharp','UserInput','InControl','Plugins.Data','Plugins.Common','Plugins.Singletons','Plugins.ObjectPool','Platforms','Platforms.Common','Platforms.Steam','Platforms.Dlc','UnityEngine.UI','Unity.TextMeshPro','Unity.Addressables','Unity.ResourceManager') | ForEach-Object {
    "/reference:$managed\$_.dll"
}
$refs += "/reference:$core\BepInEx.dll","/reference:$core\0Harmony.dll"
$v4=Join-Path $PSScriptRoot '..\v4live\bridge'
$source=Get-Content -LiteralPath (Join-Path $v4 'Sensors.cs') -Raw -Encoding UTF8
if(-not $source.Contains('s.rays=new float[16];')){throw 'Unrecognised legacy sensor source'}
$source=$source.Replace('public int playerId,moveId;', 'public int playerId,moveId; public float[] localSurface;').Replace('s.rays=new float[16];','s.localSurface=Surface.Scan(p.collider.bounds.center,cc.terrainMask.value,cc.oneWayPlatformMask.value); s.rays=new float[16];')
$gen=Join-Path $out 'LocalReadout.cs'
$source|Set-Content -LiteralPath $gen -Encoding UTF8
$files=@((Get-ChildItem -LiteralPath $v4 -Filter '*.cs' | Where-Object Name -ne 'Sensors.cs').FullName)
$files+=$gen
$files+=(Join-Path $PSScriptRoot 'Surface.cs')
& $compiler /nologo /target:library /noconfig /nostdlib+ /codepage:65001 /optimize+ "/out:$out\SkulGym.dll" @refs @files
if ($LASTEXITCODE -ne 0) { throw 'Bridge compilation failed.' }
Get-FileHash "$out\SkulGym.dll" | Format-List
