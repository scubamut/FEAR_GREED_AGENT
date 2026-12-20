<#
.SYNOPSIS
Safely configures SMTP email settings in .env (with hidden password entry)
and optionally sends a test email.
#>
param(
    [switch]$SkipTestEmail
)

$ErrorActionPreference = "Stop"

$projectDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$envPath = Join-Path $projectDir ".env"

Write-Host "=== Fear & Greed Agent: Email Setup ===" -ForegroundColor Cyan

$smtpHost = Read-Host "SMTP host [Enter for smtp.gmail.com]"
if ([string]::IsNullOrWhiteSpace($smtpHost)) { $smtpHost = "smtp.gmail.com" }

$smtpPort = Read-Host "SMTP port [Enter for 587]"
if ([string]::IsNullOrWhiteSpace($smtpPort)) { $smtpPort = "587" }

$smtpUser = (Read-Host "Sender email address (e.g. you@gmail.com)").Trim()
if ([string]::IsNullOrWhiteSpace($smtpUser)) {
    throw "Sender email address cannot be empty."
}

$emailTo = (Read-Host "Alert recipient email [Enter to send to $smtpUser]").Trim()
if ([string]::IsNullOrWhiteSpace($emailTo)) { $emailTo = $smtpUser }

$secPwd = Read-Host "SMTP App Password (typing hidden)" -AsSecureString
$plainPwd = ([Net.NetworkCredential]::new("", $secPwd).Password -replace "\s+", "")
Remove-Variable secPwd

if ([string]::IsNullOrWhiteSpace($plainPwd)) {
    throw "SMTP password cannot be empty."
}

$updates = [ordered]@{
    "SMTP_HOST"     = $smtpHost
    "SMTP_PORT"     = $smtpPort
    "SMTP_USER"     = $smtpUser
    "SMTP_PASSWORD" = $plainPwd
    "EMAIL_FROM"    = $smtpUser
    "EMAIL_TO"      = $emailTo
}

$existingLines = @()
if (Test-Path -LiteralPath $envPath) {
    $existingLines = Get-Content -LiteralPath $envPath -Encoding UTF8
}

$filteredLines = foreach ($line in $existingLines) {
    $isManaged = $false
    foreach ($key in $updates.Keys) {
        if ($line -match "^\s*$([regex]::Escape($key))\s*=") {
            $isManaged = $true
            break
        }
    }
    if (-not $isManaged) { $line }
}

$newLines = @($filteredLines)
if ($newLines.Count -gt 0 -and -not [string]::IsNullOrWhiteSpace($newLines[-1])) {
    $newLines += ""
}
foreach ($key in $updates.Keys) {
    $newLines += "$key=$($updates[$key])"
}

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)
[System.IO.File]::WriteAllLines($envPath, [string[]]$newLines, $utf8NoBom)
Remove-Variable plainPwd, updates

Write-Host "`nSaved SMTP settings to .env (existing keys preserved)." -ForegroundColor Green

if (-not $SkipTestEmail) {
    Write-Host "`nSending test alert email now..." -ForegroundColor Cyan
    Push-Location -LiteralPath $projectDir
    try {
        & (Join-Path $projectDir "run_agent.bat") --force-email
    } finally {
        Pop-Location
    }
}
