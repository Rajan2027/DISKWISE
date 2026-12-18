; Inno Setup script: wraps packaging\dist\DiskWise into one installer.
; Build:  iscc /DAppVersion=1.0.0 packaging\installer.iss      (output: packaging\Output\DiskWise-Setup-<version>.exe)
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif

[Setup]
AppId={{6E3D7C5A-5B0F-4B7E-9C3B-D15C0A1157AA}
AppName=DiskWise
AppVersion={#AppVersion}
AppPublisher=Rajan
DefaultDirName={autopf}\DiskWise
DefaultGroupName=DiskWise
; Installs for the current user by default, so no administrator password is needed.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=..\desktop\diskwise.ico
UninstallDisplayIcon={app}\DiskWise.exe
LicenseFile=..\LICENSE
OutputDir=Output
OutputBaseFilename=DiskWise-Setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
DiskSpanning=no
ExtraDiskSpaceRequired=1500000000
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Shortcuts:"

[Files]
Source: "dist\DiskWise\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\DiskWise"; Filename: "{app}\DiskWise.exe"
Name: "{group}\Uninstall DiskWise"; Filename: "{uninstallexe}"
Name: "{autodesktop}\DiskWise"; Filename: "{app}\DiskWise.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\DiskWise.exe"; Description: "Start DiskWise now"; Flags: nowait postinstall skipifsilent

; Uninstalling removes the program only. Accounts, datasets and results stay in %APPDATA%\DiskWise.
