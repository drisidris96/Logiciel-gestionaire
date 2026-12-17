; SMART GESTION v1.0.0 — Legacy Client Installer (Windows 7 / 8 / 8.1 x86 & x64)
; Uses Electron 22.3.27 (Chromium 108 EOL) — restricted to Private LAN / Tailscale VPN only.

#ifndef ARCH
  #define ARCH "x86"
#endif

#if ARCH == "x64"
  #define PkgDir "SMART-GESTION-Legacy-x64-win32-x64"
  #define ExeName "SMART-GESTION-Legacy-x64.exe"
  #define OutName "SMART-GESTION-Legacy-Client-Installer-x64"
#else
  #define PkgDir "SMART-GESTION-Legacy-x86-win32-ia32"
  #define ExeName "SMART-GESTION-Legacy-x86.exe"
  #define OutName "SMART-GESTION-Legacy-Client-Installer-x86"
#endif

[Setup]
AppId={{3A9C1D2E-5F4B-4A8C-9E12-1B2C3D4E5F6A}
AppName=SMART GESTION Legacy Client ({#ARCH})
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
MinVersion=6.1sp1
#if ARCH == "x64"
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif

[Files]
Source: "..\..\..\release\electron\{#PkgDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SMART GESTION Client"; Filename: "{app}\{#ExeName}"
Name: "{autodesktop}\SMART GESTION Client"; Filename: "{app}\{#ExeName}"

[Run]
Filename: "{app}\{#ExeName}"; Description: "Launch SMART GESTION Client"; Flags: nowait postinstall skipifsilent
