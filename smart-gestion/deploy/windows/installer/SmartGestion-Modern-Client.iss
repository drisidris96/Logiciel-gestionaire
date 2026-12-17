; SMART GESTION v1.0.0 — Modern Client Installer (Windows 10 / 11 x64)

#define PkgDir "SMART-GESTION-Modern-x64-win32-x64"
#define ExeName "SMART-GESTION-Modern-x64.exe"
#define OutName "SMART-GESTION-Modern-Client-Installer-x64"

[Setup]
AppId={{7B2E4C9A-1D3F-4E8B-A612-8C9D0E1F2A3B}
AppName=SMART GESTION Modern Client (x64)
AppVersion=1.0.0
AppPublisher=benmazouza boubaker esseddik (driss)
DefaultDirName={autopf}\SMART GESTION Client
DefaultGroupName=SMART GESTION Client
OutputDir=..\..\..\release\installers
OutputBaseFilename={#OutName}
SetupIconFile=icon.ico
VersionInfoCopyright=benmazouza boubaker esseddik (driss) Tous droits réservés 2027
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
MinVersion=10.0.17763
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Files]
Source: "..\..\..\release\electron\{#PkgDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SMART GESTION Client"; Filename: "{app}\{#ExeName}"
Name: "{autodesktop}\SMART GESTION Client"; Filename: "{app}\{#ExeName}"

[Run]
Filename: "{app}\{#ExeName}"; Description: "Launch SMART GESTION Client"; Flags: nowait postinstall skipifsilent
