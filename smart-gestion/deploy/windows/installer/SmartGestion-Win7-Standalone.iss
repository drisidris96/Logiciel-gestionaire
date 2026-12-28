; SMART GESTION v1.0.0 — Windows 7/8/8.1 Standalone All-in-One Installer (SQLite — No PostgreSQL, No Python)
; Bundles: Legacy Electron 22 Client + Embedded Central Server (SQLite smart_gestion.db) + Auto-Launcher

#ifndef ARCH
  #define ARCH "x86"
#endif

#if ARCH == "x64"
  #define PkgDir "SMART-GESTION-Legacy-x64-win32-x64"
  #define ExeName "SMART-GESTION-Legacy-x64.exe"
  #define OutName "SMART-GESTION-Win7-Standalone-Installer-x64"
#else
  #define PkgDir "SMART-GESTION-Legacy-x86-win32-ia32"
  #define ExeName "SMART-GESTION-Legacy-x86.exe"
  #define OutName "SMART-GESTION-Win7-Standalone-Installer-x86"
#endif

[Setup]
AppId={{9C5E1A4B-2D7F-4B9E-8A31-6F0E4D2C1B8A}
AppName=SMART GESTION Win7 Standalone ({#ARCH})
AppVersion=1.0.0
AppPublisher=benmazouza boubaker esseddik (driss)
DefaultDirName={autopf}\SMART GESTION Win7
DefaultGroupName=SMART GESTION
OutputDir=..\..\..\release\installers
OutputBaseFilename={#OutName}
SetupIconFile=icon.ico
UninstallDisplayIcon={app}\client\{#ExeName}
VersionInfoVersion=1.0.0.0
VersionInfoCompany=benmazouza boubaker esseddik (driss)
VersionInfoCopyright=benmazouza boubaker esseddik (driss) Tous droits réservés 2027
VersionInfoDescription=SMART GESTION Standalone All-in-One Installer for Windows 7/8/8.1 (SQLite)
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
MinVersion=6.1sp1
#if ARCH == "x64"
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
#endif

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
; 1. Legacy Electron 22 Desktop Client
Source: "..\..\..\release\electron\{#PkgDir}\*"; DestDir: "{app}\client"; Flags: ignoreversion recursesubdirs createallsubdirs
; 2. Bundled Central Server (Python 3.8 x86 — Win7 SP1 compatible, SQLite-ready)
Source: "..\..\..\backend\dist\SmartGestionServerWin7\*"; DestDir: "{app}\server"; Flags: ignoreversion recursesubdirs createallsubdirs
; 3. Bundled Microsoft Visual C++ 2015-2022 Runtime (x86) for Windows 7 SP1 python38.dll
Source: "..\..\..\release\deps\vc_redist.x86.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
; 4. Auto-Launcher & Documentation
Source: "..\..\..\deploy\windows\start-win7-standalone.bat"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\..\docs\INSTALLATION_GUIDE_AR.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\..\docs\NETWORK_CONFIGURATION_GUIDE.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\..\docs\BACKUP_AND_RECOVERY_GUIDE.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{group}\SMART GESTION"; Filename: "{app}\start-win7-standalone.bat"; IconFilename: "{app}\client\{#ExeName}"
Name: "{group}\{cm:UninstallProgram,SMART GESTION}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SMART GESTION"; Filename: "{app}\start-win7-standalone.bat"; IconFilename: "{app}\client\{#ExeName}"; Tasks: desktopicon

[Run]
Filename: "{tmp}\vc_redist.x86.exe"; Parameters: "/install /quiet /norestart"; Flags: runhidden waituntilterminated; StatusMsg: "Installing Microsoft Visual C++ Runtime (x86)..."
Filename: "{app}\start-win7-standalone.bat"; Description: "Launch SMART GESTION"; Flags: nowait postinstall skipifsilent runhidden

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  EnvFile, IniFile: String;
begin
  if CurStep = ssPostInstall then
  begin
    EnvFile := ExpandConstant('{app}\server\.env');
    if not FileExists(EnvFile) then
      SaveStringToFile(EnvFile, 'DATABASE_URL=sqlite:///smart_gestion.db' + #13#10 + 'ENVIRONMENT=production' + #13#10, False);

    IniFile := ExpandConstant('{app}\client\smart-gestion-client.ini');
    if not FileExists(IniFile) then
      SaveStringToFile(IniFile, '[client]' + #13#10 + 'server_url=http://127.0.0.1:8000' + #13#10, False);
  end;
end;
