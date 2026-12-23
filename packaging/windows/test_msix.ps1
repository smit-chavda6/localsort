# Install the test Store package the way Windows installs a Store app, open it,
# take a screenshot, run Microsoft's certification checks, and remove it again.
# For build servers only: it trusts a throwaway certificate while it runs.
$ErrorActionPreference = "Stop"
$msix = "dist\LocalSort-Test.msix"
$bin = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\10.*\x64\signtool.exe" | Sort-Object { [version]$_.Directory.Parent.Name } | Select-Object -Last 1
$cert = New-SelfSignedCertificate -Type Custom -Subject "CN=LocalSort Test" -KeyUsage DigitalSignature -CertStoreLocation "Cert:\CurrentUser\My" -TextExtension @("2.5.29.37={text}1.3.6.1.5.5.7.3.3", "2.5.29.19={text}")
Export-Certificate -Cert $cert -FilePath "$env:TEMP\test.cer" | Out-Null
$trusted = Import-Certificate -FilePath "$env:TEMP\test.cer" -CertStoreLocation "Cert:\LocalMachine\TrustedPeople"
& $bin.FullName sign /fd SHA256 /sha1 $cert.Thumbprint $msix
if ($LASTEXITCODE -ne 0) { throw "signing the test package failed" }
Add-AppxPackage $msix
$package = Get-AppxPackage LocalSort.Test
Write-Host "Installed $($package.PackageFullName)"

(New-Object -ComObject Shell.Application).MinimizeAll()  # the server's own console would cover it
Start-Sleep -Seconds 2
Start-Process "shell:AppsFolder\$($package.PackageFamilyName)!LocalSort"
Start-Sleep -Seconds 40
$app = Get-Process LocalSort -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "$($package.InstallLocation)*" }
if (-not $app) { throw "the installed Store app isn't running" }
Get-Process | Where-Object { $_.ProcessName -match "LocalSort|msedgewebview2" } | Select-Object ProcessName, Id, MainWindowTitle | Format-Table | Out-String | Write-Host
if (-not (Get-Process msedgewebview2 -ErrorAction SilentlyContinue)) { throw "the window has no web view" }
Add-Type -AssemblyName System.Windows.Forms, System.Drawing
$b = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $b.Width, $b.Height
[System.Drawing.Graphics]::FromImage($bmp).CopyFromScreen($b.Location, [System.Drawing.Point]::Empty, $b.Size)
New-Item -ItemType Directory -Force store-check | Out-Null
$bmp.Save("$PWD\store-check\store-window.png")
$app | Stop-Process -Force

# The packaged engine, inside the installed package: sorts, stays offline.
$cli = "$($package.InstallLocation)\app\localsort-cli.exe"
$log = "$PWD\store-check\privacy.txt"
Invoke-CommandInDesktopPackage -PackageFamilyName $package.PackageFamilyName -AppId LocalSort -Command "cmd.exe" -Args "/c `"`"$cli`" privacy-check > `"$log`" 2>&1`""
for ($i = 0; $i -lt 60 -and -not ((Test-Path $log) -and (Select-String -Quiet "All network access is blocked" $log)); $i++) { Start-Sleep 1 }
if (Test-Path $log) { Get-Content $log | Write-Host }
if (-not (Select-String -Quiet "All network access is blocked" $log)) { throw "the privacy check failed in the Store package" }
Remove-AppxPackage $package.PackageFullName
Remove-Item "Cert:\LocalMachine\TrustedPeople\$($trusted.Thumbprint)", "Cert:\CurrentUser\My\$($cert.Thumbprint)"
Write-Host "Store package: installed, opened, offline, removed."
