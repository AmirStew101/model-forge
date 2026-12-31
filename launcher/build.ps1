# Builds "Model Forge.exe" in the project folder with the C# compiler that comes with Windows.
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$compiler = Join-Path $env:WINDIR "Microsoft.NET\Framework64\v4.0.30319\csc.exe"
$target = Join-Path $project "Model Forge.exe"

if (-not (Test-Path $compiler)) {
    throw "The C# compiler that comes with Windows is not at $compiler"
}
& $compiler /nologo /target:winexe /optimize+ /warnaserror+ `
    "/out:$target" "/win32icon:$PSScriptRoot\icon.ico" /reference:System.Windows.Forms.dll "$PSScriptRoot\ModelForge.cs"
if ($LASTEXITCODE -ne 0) {
    throw "Model Forge.exe was not built. The lines above say why."
}
Write-Output "Built $target ($((Get-Item $target).Length) bytes)"
