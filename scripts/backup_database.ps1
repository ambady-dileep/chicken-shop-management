<#
Back up the shop database to a file, keeping the newest 30 backups.

Run by hand:
  powershell -NoProfile -ExecutionPolicy Bypass -File scripts\backup_database.ps1

Settings come from .env (DB_NAME, DB_USER, DB_PASSWORD, DB_HOST, DB_PORT).
Backups go to the "backups" folder, or to BACKUP_DIR in .env if it is set.
Point BACKUP_DIR at a Google Drive or OneDrive folder to keep a copy off this PC.
#>
param(
    [string]$BackupDir,
    [int]$Keep = 30
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

# Read KEY=VALUE lines from .env, removing surrounding quotes.
$config = @{}
Get-Content (Join-Path $root ".env") | ForEach-Object {
    if ($_ -match '^\s*([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*?)\s*$') {
        $value = $Matches[2]
        if ($value.Length -ge 2 -and $value[0] -eq $value[-1] -and "'`"".Contains($value[0])) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        $config[$Matches[1]] = $value
    }
}
foreach ($name in "DB_NAME", "DB_USER", "DB_PASSWORD") {
    if (-not $config[$name]) { throw "$name is missing from .env" }
}
$dbHost = if ($config["DB_HOST"]) { $config["DB_HOST"] } else { "localhost" }
$dbPort = if ($config["DB_PORT"]) { $config["DB_PORT"] } else { "5432" }

if (-not $BackupDir) {
    $BackupDir = if ($config["BACKUP_DIR"]) { $config["BACKUP_DIR"] } else { Join-Path $root "backups" }
}
New-Item -ItemType Directory -Force -Path $BackupDir | Out-Null
$log = Join-Path $BackupDir "backup.log"

# Use pg_dump from PATH, or else from the newest PostgreSQL install.
$pgDump = (Get-Command pg_dump.exe -ErrorAction SilentlyContinue).Source
if (-not $pgDump) {
    $pgDump = Get-ChildItem "C:\Program Files\PostgreSQL\*\bin\pg_dump.exe" -ErrorAction SilentlyContinue |
        Sort-Object { $_.Directory.Parent.Name -as [double] } -Descending |
        Select-Object -First 1 -ExpandProperty FullName
}
if (-not $pgDump) { throw "pg_dump.exe not found. Is PostgreSQL installed?" }

$stamp = Get-Date -Format "yyyy-MM-dd_HHmmss"
$file = Join-Path $BackupDir "$($config["DB_NAME"])_$stamp.dump"

$env:PGPASSWORD = $config["DB_PASSWORD"]
try {
    & $pgDump --format=custom --no-owner --host $dbHost --port $dbPort `
        --username $config["DB_USER"] --file $file $config["DB_NAME"]
    if ($LASTEXITCODE -ne 0) { throw "pg_dump failed with exit code $LASTEXITCODE" }
}
catch {
    Remove-Item $file -ErrorAction SilentlyContinue
    Add-Content $log "$(Get-Date -Format s) FAILED $($_.Exception.Message)"
    throw
}
finally {
    Remove-Item Env:PGPASSWORD -ErrorAction SilentlyContinue
}

# Delete old backups beyond the newest $Keep.
Get-ChildItem $BackupDir -Filter "$($config["DB_NAME"])_*.dump" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -Skip $Keep |
    Remove-Item

$sizeKb = [math]::Ceiling((Get-Item $file).Length / 1KB)
Add-Content $log "$(Get-Date -Format s) OK $file ($sizeKb KB)"
Write-Host "Backup saved: $file ($sizeKb KB)"
