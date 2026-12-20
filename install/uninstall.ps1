# Removes the LocalSort app and its shortcuts. Never touches your photos or
# your sorted library folders.
$HomeDir = if ($env:LOCALSORT_HOME) { $env:LOCALSORT_HOME } else { Join-Path $env:USERPROFILE ".localsort" }

Write-Host "This removes the LocalSort app and its shortcuts."
Write-Host "Your photos and sorted folders are NOT touched."
$answer = Read-Host "Continue? (y/N)"
if ($answer -notmatch '^(y|yes)$') { Write-Host "Nothing removed."; exit 0 }

Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $HomeDir "app")
foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
    if ($dir) { Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $dir "LocalSort.lnk") }
}
$answer = Read-Host "Also delete the downloaded AI models (~190 MB) and your saved folder choices? (y/N)"
if ($answer -match '^(y|yes)$') {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue (Join-Path $HomeDir "models")
    Remove-Item -Force -ErrorAction SilentlyContinue (Join-Path $HomeDir "config.json")
    Write-Host "Deleted."
}
Write-Host "LocalSort is uninstalled. Your sorted library folders are still where they were;"
Write-Host "each has a .localsort folder with LocalSort's notes about it, which you can delete."
