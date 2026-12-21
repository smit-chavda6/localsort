# LocalSort installer for Windows.
# Installs into its own folder (%USERPROFILE%\.localsort\app), downloads the AI
# models once, and adds LocalSort shortcuts. Your photos are not touched.
$ErrorActionPreference = "Stop"

function Fail($msg) {
    Write-Host ""
    Write-Host "Problem: $msg" -ForegroundColor Red
    exit 1
}

$Root = Split-Path -Parent $PSScriptRoot
$HomeDir = if ($env:LOCALSORT_HOME) { $env:LOCALSORT_HOME } else { Join-Path $env:USERPROFILE ".localsort" }
$App = Join-Path $HomeDir "app"

Write-Host "Installing LocalSort (private, offline photo sorter)"
Write-Host "This needs the internet once: Python packages and the AI models are downloaded."
Write-Host "Nothing about you or your photos is sent anywhere."
Write-Host ""

if (-not (Test-Path (Join-Path $Root "pyproject.toml"))) {
    Fail "run this from inside the LocalSort folder (install\install.bat)."
}

# 1. Find Python 3.10 or newer. Try the "py" launcher first; plain "python" can
#    be a shortcut to the Microsoft Store that doesn't actually run Python.
$Py = $null
$PyArgs = @()
$candidates = @(
    @("py", "-3.13"), @("py", "-3.12"), @("py", "-3.11"), @("py", "-3.10"), @("py", "-3"),
    @("python", $null), @("python3", $null)
)
foreach ($c in $candidates) {
    $exe = $c[0]
    $extra = @()
    if ($c[1]) { $extra = @($c[1]) }
    if (-not (Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    try {
        & $exe @extra -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" 2>$null
        if ($LASTEXITCODE -eq 0) { $Py = $exe; $PyArgs = $extra; break }
    } catch { }
}
if (-not $Py) {
    Fail ("Python 3.10 or newer is needed. Install it with:  winget install Python.Python.3.12`n" +
          "  or from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this again.")
}
$version = & $Py @PyArgs --version 2>&1
Write-Host "Using $version"

# 2. A private environment, so nothing else on your computer is changed.
$VenvPy = Join-Path $App "Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    New-Item -ItemType Directory -Force -Path $HomeDir | Out-Null
    & $Py @PyArgs -m venv "$App"
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $VenvPy)) { Fail "couldn't create a Python environment." }
}
Write-Host "Installing LocalSort and its parts (this can take a few minutes)..."
& $VenvPy -m pip install --quiet --upgrade pip
if ($LASTEXITCODE -ne 0) { Fail "updating pip failed (see the messages above)." }
& $VenvPy -m pip install --quiet "$Root[heic,desktop]"   # [heic]: iPhone photos; [desktop]: the app window
if ($LASTEXITCODE -ne 0) { Fail "installing the Python packages failed (see the messages above)." }

# 3. The AI models (~200 MB, once).
$LocalSort = Join-Path $App "Scripts\localsort.exe"
$LocalSortApp = Join-Path $App "Scripts\localsort-app.exe"
& $LocalSort setup
if ($LASTEXITCODE -ne 0) { Fail "downloading the AI models failed. Check your internet connection and run this again." }

# 4. Shortcuts on the Desktop and in the Start menu.
$shell = New-Object -ComObject WScript.Shell
$places = @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))
foreach ($dir in $places) {
    if (-not $dir -or -not (Test-Path $dir)) { continue }
    $lnk = $shell.CreateShortcut((Join-Path $dir "LocalSort.lnk"))
    $lnk.TargetPath = $LocalSortApp   # opens the window, no console
    $lnk.WorkingDirectory = $env:USERPROFILE
    $lnk.Description = "Private, offline photo sorter"
    $lnk.Save()
}

Write-Host ""
Write-Host "Done! Double-click 'LocalSort' on your Desktop (or find it in the Start menu)." -ForegroundColor Green
Write-Host "From a terminal you can also run:  `"$LocalSort`" app"
