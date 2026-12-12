#Requires -RunAsAdministrator
<#
.SYNOPSIS
    Configures Windows Defender Firewall to allow Android devices and secondary Windows PCs
    on the same Private Local Wi-Fi / Ethernet LAN to connect to SMART GESTION offline.
#>

Write-Host "Configuring Windows Firewall for SMART GESTION (Private LAN Only)..." -ForegroundColor Cyan

New-NetFirewallRule -DisplayName "SMART GESTION - Local API & HTTPS Gateway" `
    -Direction Inbound `
    -Profile Private `
    -Protocol TCP `
    -LocalPort 8000, 8443, 5173 `
    -Action Allow `
    -Description "Allows LAN workstations and Android PWA tablets on Private Wi-Fi to reach SMART GESTION without internet."

Write-Host "Firewall rule applied for Private network profile (TCP 8000, 8443, 5173)." -ForegroundColor Green
ipconfig | Select-String "IPv4"
