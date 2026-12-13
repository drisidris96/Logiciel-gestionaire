; SMART GESTION v1.0.0 — Complete All-in-One Windows x64 Installer (Inno Setup 6)
; Bundles: Electron Modern x64 + PyInstaller Backend + Python 3.12 + PostgreSQL 16 + NSSM Service + Docs

#define MyAppName "SMART GESTION"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "SMART GESTION"
#define MyAppExeName "SMART-GESTION-Modern-x64.exe"

[Setup]
AppId={{8F4B2A1E-7C3D-4E9A-B123-9D8E7F6A5B4C}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\SMART GESTION
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\..\..\README.md
OutputDir=..\..\..\release\installers
OutputBaseFilename=SMART-GESTION-Complete-Installer-x64
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
UninstallDisplayIcon={app}\client\{#MyAppExeName}
VersionInfoVersion=1.0.0.0
VersionInfoCompany=SMART GESTION
VersionInfoDescription=SMART GESTION Complete All-in-One Installer (Server + Client + PostgreSQL 16)

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "firewall"; Description: "Configure Windows Firewall (Private LAN Only - Port 8000/8443)"; GroupDescription: "Network & Security:"

[Files]
; 1. Electron Modern x64 Desktop Client
Source: "..\..\..\release\electron\SMART-GESTION-Modern-x64-win32-x64\*"; DestDir: "{app}\client"; Flags: ignoreversion recursesubdirs createallsubdirs
; 2. PyInstaller Central Server (Python 3.12 + FastAPI + Alembic + frontend/dist)
Source: "..\..\..\backend\dist\SmartGestionServer\*"; DestDir: "{app}\server"; Flags: ignoreversion recursesubdirs createallsubdirs
; 3. Bundled PostgreSQL 16 Windows x64 Installer & NSSM Service Manager
Source: "..\..\..\release\deps\postgresql-16-windows-x64.exe"; DestDir: "{tmp}"; Flags: deleteafterinstall
Source: "..\..\..\release\deps\nssm.exe"; DestDir: "{app}\server"; Flags: ignoreversion
; 4. Deployment & Recovery Scripts + Documentation
Source: "..\..\..\deploy\windows\*"; DestDir: "{app}\scripts"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\..\..\docs\INSTALLATION_GUIDE_AR.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\..\docs\NETWORK_CONFIGURATION_GUIDE.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\..\..\docs\BACKUP_AND_RECOVERY_GUIDE.md"; DestDir: "{app}\docs"; Flags: ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\client\{#MyAppExeName}"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\client\{#MyAppExeName}"; Tasks: desktopicon

[Run]
; 1. Pre-upgrade backup if PostgreSQL 16 service is running (abort on failure)
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""if ((Get-Service -Name 'postgresql-x64-16' -ErrorAction SilentlyContinue).Status -eq 'Running') {{ $pg = (Get-ItemProperty 'HKLM:\SOFTWARE\PostgreSQL\Installations\postgresql-x64-16' -ErrorAction SilentlyContinue).'Base Directory'; if (-not $pg) {{ $pg = 'C:\Program Files\PostgreSQL\16' }}; $dump = Join-Path $pg 'bin\pg_dump.exe'; if (Test-Path $dump) {{ New-Item -ItemType Directory -Force -Path '{app}\backups' | Out-Null; & $dump -U smartgestion -d smart_gestion -f '{app}\backups\pre_upgrade.sql'; if ($LASTEXITCODE -ne 0) {{ Write-Error 'Pre-upgrade backup failed; aborting.'; exit 1 }} }} }}"""; Flags: runhidden waituntilterminated; StatusMsg: "Backing up existing database (if present)..."

; 2. Install PostgreSQL 16 silently if not already present (free port 5432 from any stopped PG17 first)
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Stop-Service -Name 'postgresql-x64-17' -Force -ErrorAction SilentlyContinue"""; Check: not Pg16Installed; Flags: runhidden waituntilterminated
Filename: "{tmp}\postgresql-16-windows-x64.exe"; Parameters: "--mode unattended --unattendedmodeui none --superpassword ""SmartGestionPG16!"" --servicename ""postgresql-x64-16"" --servicepassword ""SmartGestionPG16!"" --serverport 5432"; Check: not Pg16Installed; Flags: runhidden waituntilterminated; StatusMsg: "Installing PostgreSQL 16 database engine..."

; 3. Create database & user safely on actual PG16 port and write server .env
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""$port = (Get-ItemProperty 'HKLM:\SOFTWARE\PostgreSQL\Services\postgresql-x64-16' -ErrorAction SilentlyContinue).Port; if (-not $port) {{ $port = 5432 }}; $psql='C:\Program Files\PostgreSQL\16\bin\psql.exe'; $env:PGPASSWORD='SmartGestionPG16!'; $r = & $psql -U postgres -h 127.0.0.1 -p $port -tAc \""SELECT 1 FROM pg_roles WHERE rolname='smartgestion'\""; if ($r -ne '1') {{ & $psql -U postgres -h 127.0.0.1 -p $port -c \""CREATE USER smartgestion WITH PASSWORD 'smartgestion_local_2026';\"" }}; $d = & $psql -U postgres -h 127.0.0.1 -p $port -tAc \""SELECT 1 FROM pg_database WHERE datname='smart_gestion'\""; if ($d -ne '1') {{ & $psql -U postgres -h 127.0.0.1 -p $port -c \""CREATE DATABASE smart_gestion OWNER smartgestion;\"" }}; \""DATABASE_URL=postgresql+psycopg://smartgestion:smartgestion_local_2026@127.0.0.1:$port/smart_gestion`nENVIRONMENT=production\"" | Set-Content -Path '{app}\server\.env' -Encoding utf8"""; Flags: runhidden waituntilterminated; StatusMsg: "Initializing SMART GESTION database..."

; 4. Install & start SMART_GESTION_Server Windows Service via NSSM with auto-recovery
Filename: "{app}\server\nssm.exe"; Parameters: "stop SMART_GESTION_Server"; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "remove SMART_GESTION_Server confirm"; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "install SMART_GESTION_Server ""{app}\server\SmartGestionServer.exe"""; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "set SMART_GESTION_Server AppDirectory ""{app}\server"""; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "set SMART_GESTION_Server Start SERVICE_AUTO_START"; Flags: runhidden waituntilterminated
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""$port = (Get-ItemProperty 'HKLM:\SOFTWARE\PostgreSQL\Services\postgresql-x64-16' -ErrorAction SilentlyContinue).Port; if (-not $port) {{ $port = 5432 }}; & '{app}\server\nssm.exe' set SMART_GESTION_Server AppEnvironmentExtra \""DATABASE_URL=postgresql+psycopg://smartgestion:smartgestion_local_2026@127.0.0.1:$port/smart_gestion\"" \""ENVIRONMENT=production\"""""; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "set SMART_GESTION_Server AppRestartDelay 5000"; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "start SMART_GESTION_Server"; Flags: runhidden waituntilterminated; StatusMsg: "Starting SMART GESTION Central Server service..."

; 5. Configure Private LAN Firewall
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\configure-lan-firewall.ps1"""; Tasks: firewall; Flags: runhidden waituntilterminated; StatusMsg: "Configuring Private LAN Firewall..."

; 6. Launch Electron Desktop Application
Filename: "{app}\client\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\server\nssm.exe"; Parameters: "stop SMART_GESTION_Server"; Flags: runhidden waituntilterminated
Filename: "{app}\server\nssm.exe"; Parameters: "remove SMART_GESTION_Server confirm"; Flags: runhidden waituntilterminated

[Code]
function Pg16Installed: Boolean;
begin
  Result := FileExists('C:\Program Files\PostgreSQL\16\bin\psql.exe') or
            RegKeyExists(HKLM64, 'SOFTWARE\PostgreSQL\Installations\postgresql-x64-16');
end;
