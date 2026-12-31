# Puts a "Model Forge" shortcut on the user's Desktop, or one with another -Name, or removes it with -Remove.
param([switch]$Remove, [string]$Name = "Model Forge")
$ErrorActionPreference = "Stop"
$project = Split-Path -Parent $PSScriptRoot
$program = Join-Path $project "Model Forge.exe"
$path = Join-Path ([Environment]::GetFolderPath("Desktop")) "$Name.lnk"

if ($Remove) {
    if (Test-Path $path) {
        Remove-Item $path
        Write-Output "Removed $path"
    } else {
        Write-Output "There is no shortcut at $path"
    }
    return
}
if (-not (Test-Path $program)) {
    throw "Model Forge.exe is not there yet. Run launcher\build.ps1 first."
}
$shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($path)
if ($shortcut.TargetPath -and $shortcut.TargetPath -ne $program -and (Test-Path $shortcut.TargetPath)) {
    Write-Output "The Desktop already has a shortcut called $Name, to another copy: $($shortcut.TargetPath)."
    exit 1
}
$shortcut.TargetPath = $program
$shortcut.WorkingDirectory = $project
$shortcut.IconLocation = "$program,0"
$shortcut.Description = "Look at, check and edit game models and their animations"
$shortcut.Save()
Write-Output "Made $path"
