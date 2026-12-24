; Windows installer for LocalSort (Inno Setup 6).
; Built by GitHub Actions after PyInstaller has made dist\LocalSort:
;   iscc /DAppVersion=0.13.0 packaging\windows\LocalSort.iss
; Installs for the current user only (no administrator rights needed), with
; Start menu and Desktop shortcuts and a normal uninstaller. Uninstalling
; never touches your photos or your sorted library.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{AECD1D35-F367-4C5C-96B0-40BC0969BAEC}
AppName=LocalSort
AppVersion={#AppVersion}
AppVerName=LocalSort {#AppVersion}
AppPublisher=LocalSort
DefaultDirName={localappdata}\Programs\LocalSort
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=LocalSort-Setup-{#AppVersion}
SetupIconFile=..\build\localsort.ico
UninstallDisplayIcon={app}\LocalSort.exe
UninstallDisplayName=LocalSort
Compression=lzma2/max
SolidCompression=yes
LZMANumBlockThreads=4
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Put a LocalSort shortcut on the Desktop"; GroupDescription: "Shortcuts:"

[Files]
Source: "..\..\dist\LocalSort\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\LocalSort"; Filename: "{app}\LocalSort.exe"; Comment: "Private, offline photo sorter"
Name: "{autodesktop}\LocalSort"; Filename: "{app}\LocalSort.exe"; Comment: "Private, offline photo sorter"; Tasks: desktopicon

[Run]
Filename: "{app}\LocalSort.exe"; Description: "Open LocalSort now"; Flags: nowait postinstall skipifsilent

[Messages]
WelcomeLabel2=This installs LocalSort, which sorts your photos into folders using AI that runs only on this computer.%n%nNothing is uploaded, and LocalSort never connects to the internet: the AI model is included.
