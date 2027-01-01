# Builds "Model Forge.exe" in the project folder with the C# compiler that comes with Windows.
# Its file version is the app's, from the VERSION file.
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$target = Join-Path $project "Model Forge.exe"

if (-not (Test-Path $compiler)) {
    throw "The C# compiler that comes with Windows is not at $compiler"
}
$version = (Get-Content (Join-Path $project "VERSION") -TotalCount 1).Trim()
$versionSource = Join-Path $env:TEMP "ModelForgeVersion.cs"
@(
    "[assembly: System.Reflection.AssemblyVersion(`"$version.0`")]",
    "[assembly: System.Reflection.AssemblyFileVersion(`"$version.0`")]",
    "[assembly: System.Reflection.AssemblyInformationalVersion(`"$version`")]"
) | Set-Content -Path $versionSource -Encoding utf8
& $compiler /nologo /target:winexe /optimize+ /warnaserror+ `
    "/out:$target" "/win32icon:$PSScriptRoot\icon.ico" /reference:System.Windows.Forms.dll "$PSScriptRoot\ModelForge.cs" $versionSource
Remove-Item $versionSource -ErrorAction SilentlyContinue
if ($LASTEXITCODE -ne 0) {
    throw "Model Forge.exe was not built. The lines above say why."
}
Write-Output "Built $target ($((Get-Item $target).Length) bytes)"
