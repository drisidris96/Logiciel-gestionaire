# Generates a local Root CA and LAN HTTPS (:8443) TLS certificate for SMART GESTION.
# Run as Administrator on the Windows LAN server.
param(
    [string]$LanIp = "192.168.1.100",
    [string]$OutDir = "$PSScriptRoot\certs"
)

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$ca = New-SelfSignedCertificate `
    -Type Custom `
    -Subject "CN=SMART GESTION Local Root CA" `
    -KeyUsage CertSign, CRLSign, DigitalSignature `
    -KeyExportPolicy Exportable `
    -CertStoreLocation "Cert:\LocalMachine\My" `
    -NotAfter (Get-Date).AddYears(5)

Export-Certificate -Cert $ca -FilePath "$OutDir\smart-gestion-root-ca.cer" | Out-Null

$san = "dns=localhost&ip=127.0.0.1&ip=$LanIp"
$srv = New-SelfSignedCertificate `
    -Type Custom `
    -Subject "CN=$LanIp" `
    -TextExtension @("2.5.29.17={text}$san") `
    -Signer $ca `
    -KeyExportPolicy Exportable `
    -CertStoreLocation "Cert:\LocalMachine\My" `
    -NotAfter (Get-Date).AddYears(2)

$pwd = ConvertTo-SecureString -String "SmartGestionLAN" -Force -AsPlainText
Export-PfxCertificate -Cert $srv -FilePath "$OutDir\smart-gestion-lan.pfx" -Password $pwd | Out-Null
Write-Host "Generated Root CA ($OutDir\smart-gestion-root-ca.cer) and LAN PFX ($OutDir\smart-gestion-lan.pfx)."
