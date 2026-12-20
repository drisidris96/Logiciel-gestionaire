param(
    [string]$AppDir = "C:\Program Files\SMART GESTION"
)

$ErrorActionPreference = "Continue"

function Get-Pg16BaseDir {
    $reg = Get-ItemProperty -Path "HKLM:\SOFTWARE\PostgreSQL\Installations\postgresql-x64-16" -ErrorAction SilentlyContinue
    if ($reg -and $reg."Base Directory" -and (Test-Path $reg."Base Directory")) {
        return $reg."Base Directory"
    }
    return "C:\Program Files\PostgreSQL\16"
}

function Get-Pg16Port {
    $reg = Get-ItemProperty -Path "HKLM:\SOFTWARE\PostgreSQL\Services\postgresql-x64-16" -ErrorAction SilentlyContinue
    if ($reg -and $reg.Port) {
        return [int]$reg.Port
    }
    return 5432
}

$pgBase = Get-Pg16BaseDir
$port = Get-Pg16Port
$psql = Join-Path $pgBase "bin\psql.exe"
$pgIsReady = Join-Path $pgBase "bin\pg_isready.exe"

# Ensure PostgreSQL 16 service is running
$pgSvc = Get-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
if ($pgSvc -and $pgSvc.Status -ne "Running") {
    Start-Service -Name "postgresql-x64-16" -ErrorAction SilentlyContinue
}

# Wait up to 30 seconds for PostgreSQL 16 to accept connections
$ready = $false
for ($i = 0; $i -lt 30; $i++) {
    if (Test-Path $pgIsReady) {
        & $pgIsReady -h 127.0.0.1 -p $port -U postgres 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
    } elseif (Test-Path $psql) {
        $env:PGPASSWORD = "SmartGestionPG16!"
        & $psql -U postgres -h 127.0.0.1 -p $port -c "SELECT 1;" 2>$null | Out-Null
        if ($LASTEXITCODE -eq 0) {
            $ready = $true
            break
        }
    }
    Start-Sleep -Seconds 1
}

if (-not $ready) {
    Write-Warning "PostgreSQL 16 did not report ready on 127.0.0.1:$port within 30s; attempting initialization anyway."
}

# Initialize smartgestion role and smart_gestion database
if (Test-Path $psql) {
    $env:PGPASSWORD = "SmartGestionPG16!"

    $roleExists = (& $psql -U postgres -h 127.0.0.1 -p $port -tAc "SELECT 1 FROM pg_roles WHERE rolname='smartgestion';" 2>$null)
    if ($roleExists -and $roleExists.Trim() -eq "1") {
        & $psql -U postgres -h 127.0.0.1 -p $port -c "ALTER USER smartgestion WITH PASSWORD 'smartgestion_local_2026';" | Out-Null
    } else {
        & $psql -U postgres -h 127.0.0.1 -p $port -c "CREATE USER smartgestion WITH PASSWORD 'smartgestion_local_2026';" | Out-Null
    }

    $dbExists = (& $psql -U postgres -h 127.0.0.1 -p $port -tAc "SELECT 1 FROM pg_database WHERE datname='smart_gestion';" 2>$null)
    if (-not ($dbExists -and $dbExists.Trim() -eq "1")) {
        & $psql -U postgres -h 127.0.0.1 -p $port -c "CREATE DATABASE smart_gestion OWNER smartgestion;" | Out-Null
    }
} else {
    Write-Error "psql.exe not found at $psql"
    exit 1
}

# Write server .env as UTF-8 without BOM
$serverDir = Join-Path $AppDir "server"
$envFile = Join-Path $serverDir ".env"
$dbUrl = "postgresql+psycopg://smartgestion:smartgestion_local_2026@127.0.0.1:$port/smart_gestion"
$envContent = "DATABASE_URL=$dbUrl`nENVIRONMENT=production`n"
[System.IO.File]::WriteAllText($envFile, $envContent, [System.Text.UTF8Encoding]::new($false))

# Install & start SMART_GESTION_Server Windows Service via NSSM
$nssm = Join-Path $serverDir "nssm.exe"
$serverExe = Join-Path $serverDir "SmartGestionServer.exe"

& $nssm stop SMART_GESTION_Server 2>$null | Out-Null
& $nssm remove SMART_GESTION_Server confirm 2>$null | Out-Null
& $nssm install SMART_GESTION_Server $serverExe | Out-Null
& $nssm set SMART_GESTION_Server AppDirectory $serverDir | Out-Null
& $nssm set SMART_GESTION_Server AppEnvironmentExtra "DATABASE_URL=$dbUrl" "ENVIRONMENT=production" | Out-Null
& $nssm set SMART_GESTION_Server Start SERVICE_AUTO_START | Out-Null
& $nssm set SMART_GESTION_Server AppRestartDelay 5000 | Out-Null
sc.exe config SMART_GESTION_Server depend= postgresql-x64-16 2>$null | Out-Null
& $nssm start SMART_GESTION_Server | Out-Null

# Write client smart-gestion-client.ini (UTF-8 without BOM)
$clientDir = Join-Path $AppDir "client"
if (-not (Test-Path $clientDir)) {
    New-Item -ItemType Directory -Force -Path $clientDir | Out-Null
}
$clientIni = Join-Path $clientDir "smart-gestion-client.ini"
$iniContent = "[client]`nserver_url=http://127.0.0.1:8000`n"
[System.IO.File]::WriteAllText($clientIni, $iniContent, [System.Text.UTF8Encoding]::new($false))

# Clean stale Electron Local Storage folders so app connects immediately & shows First-Run Setup cleanly
$electronUserDataPatterns = @(
    (Join-Path $env:APPDATA "SMART-GESTION*"),
    (Join-Path $env:APPDATA "SMART GESTION*"),
    (Join-Path $env:APPDATA "smart-gestion*"),
    "C:\Users\*\AppData\Roaming\SMART-GESTION*",
    "C:\Users\*\AppData\Roaming\SMART GESTION*",
    "C:\Users\*\AppData\Roaming\smart-gestion*"
)
foreach ($pattern in $electronUserDataPatterns) {
    Get-ChildItem -Path $pattern -Directory -ErrorAction SilentlyContinue | ForEach-Object {
        $lsDir = Join-Path $_.FullName "Local Storage"
        if (Test-Path $lsDir) {
            Remove-Item -Path $lsDir -Recurse -Force -ErrorAction SilentlyContinue
        }
    }
}

exit 0
