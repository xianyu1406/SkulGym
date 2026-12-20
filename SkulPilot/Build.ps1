param([string]$Game='D:\SteamLibrary\steamapps\common\Skul')
$ErrorActionPreference='Stop'
$managed=Join-Path $Game 'Skul_Data\Managed'
$core=Join-Path $Game 'BepInEx\core'
$unity=Join-Path $Game '2020.3.34'
$out=Join-Path $PSScriptRoot 'bin'
New-Item -ItemType Directory -Path $out -Force | Out-Null
$refs=@('mscorlib','System','System.Core','UnityEngine','UnityEngine.CoreModule','UnityEngine.Physics2DModule','UnityEngine.JSONSerializeModule','UnityEngine.AudioModule','UnityEngine.InputLegacyModule','UnityEngine.AnimationModule','UnityEngine.ParticleSystemModule','UnityEngine.UIModule') | ForEach-Object {
    $file=Join-Path $unity "$_.dll"
    if(!(Test-Path -LiteralPath $file)){$file=Join-Path $managed "$_.dll"}
    "/reference:$file"
}
$refs+=@('Assembly-CSharp','Assembly-CSharp-firstpass','UserInput','InControl','Plugins.Data','Plugins.Common','Plugins.Singletons','Plugins.ObjectPool','Platforms','Platforms.Common','Platforms.Steam','Platforms.Dlc','UnityEngine.UI','Unity.TextMeshPro','Unity.Addressables','Unity.ResourceManager')|ForEach-Object{"/reference:$managed\$_.dll"}
$refs+="/reference:$core\BepInEx.dll","/reference:$core\0Harmony.dll"
$sources=@(Get-ChildItem -LiteralPath "$PSScriptRoot\src" -Filter '*.cs' -File | Sort-Object Name | ForEach-Object FullName)
$compiler="$env:WINDIR\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
& $compiler /nologo /target:library /noconfig /nostdlib+ /codepage:65001 /optimize+ "/out:$out\SkulGym.dll" @refs @sources
if ($LASTEXITCODE) { throw 'Build failed.' }
(Get-FileHash "$out\SkulGym.dll").Hash
