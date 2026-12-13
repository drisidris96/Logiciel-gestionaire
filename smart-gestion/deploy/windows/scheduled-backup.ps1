# SMART GESTION - Automated Scheduled Backup & USB Export Script
# Schedule via Windows Task Scheduler (e.g. daily at 22:00).
param(
    [string]$ApiBase = "https://127.0.0.1:8443/api/v1",
    [string]$Username = "admin",
    [string]$Password = $env:SG_BACKUP_PASSWORD,
    [string]$UsbPath = "E:\SMART_GESTION_BACKUPS",
    [int]$RetentionCount = 14
)

if (-not $Password) {
    Write-Error "Set SG_BACKUP_PASSWORD environment variable or pass -Password."
    exit 1
}

$loginBody = @{ username_or_email = $Username; password = $Password } | ConvertTo-Json
$auth = Invoke-RestMethod -Method Post -Uri "$ApiBase/auth/login" -ContentType "application/json" -Body $loginBody
$headers = @{ Authorization = "Bearer $($auth.access_token)" }

$backup = Invoke-RestMethod -Method Post -Uri "$ApiBase/backups/create" -Headers $headers -ContentType "application/json" -Body '{"label":"scheduled"}'
Write-Host "Created backup: $($backup.filename)"

$verify = Invoke-RestMethod -Method Post -Uri "$ApiBase/backups/$($backup.filename)/verify" -Headers $headers
if (-not $verify.verified) {
    Write-Error "Backup verification failed: $($verify.detail)"
    exit 1
}

if (Test-Path $UsbPath) {
    $dest = Join-Path $UsbPath $backup.filename
    Invoke-WebRequest -Uri "$ApiBase/backups/$($backup.filename)/download" -Headers $headers -OutFile $dest
    Write-Host "Exported to USB: $dest"

    Get-ChildItem -Path $UsbPath -Filter "*.sgbak.enc" |
        Sort-Object LastWriteTime -Descending |
        Select-Object -Skip $RetentionCount |
        Remove-Item -Force
}
