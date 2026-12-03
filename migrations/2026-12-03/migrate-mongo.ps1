$ErrorActionPreference = 'Stop'
$serviceName = 'AptlantisVisualEngineeringMongoDB'
$source = 'mongodb://127.0.0.1:27017'
$destination = 'mongodb://127.0.0.1:27018'
$mongoRoot = 'E:\CHROMATIC-ATLAS\mongo'
$backupRoot = 'E:\ARCHIVE\service-backups\mongo-2026-12-03'
$mongoServer = 'C:\Program Files\MongoDB\Server\9.0\bin\mongod.exe'
$databases = @('chromatic_atlas', 'Theme-Accessibility-Gen1', 'Theme-Accessibility-Gen2')

function Invoke-Checked {
    param([string]$Program, [string[]]$Arguments)
    & $Program @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$Program failed with exit code $LASTEXITCODE"
    }
}

function Write-Inventory {
    param([string]$Uri, [string]$DestinationPath)
    $inventory = Invoke-Checked 'mongosh.exe' @(
        '--norc', '--quiet', $Uri, '--file', (Join-Path $PSScriptRoot 'mongo-inventory.js')
    )
    if (@($inventory).Count -ne 1) {
        throw 'Expected a single JSON inventory'
    }
    $inventory | Set-Content -LiteralPath $DestinationPath -Encoding utf8
    $inventory
}

if ((Get-Service -Name $serviceName -ErrorAction SilentlyContinue) -or
    (Get-NetTCPConnection -LocalPort 27018 -State Listen -ErrorAction SilentlyContinue) -or
    (Test-Path -LiteralPath $backupRoot) -or (Test-Path -LiteralPath $mongoRoot)) {
    throw 'The destination is already in use. Inspect its service, data and backups before resuming.'
}
if (-not (Test-Path -LiteralPath $mongoServer -PathType Leaf)) {
    throw 'MongoDB 9.0 server executable is missing.'
}

$sourceVersion = Invoke-Checked 'mongosh.exe' @('--norc', '--quiet', $source, '--eval', 'print(db.version())')
if ($sourceVersion -notlike '9.0.*') {
    throw "Expected the installed 9.0 release line, observed $sourceVersion."
}
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -in 'mongoimport.exe', 'mongorestore.exe', 'apt-token-utilization.exe' -or
    ($_.Name -match '^python' -and $_.CommandLine -match 'run_audits\.py|compare_siyuan_utilization\.py')
} | ForEach-Object { throw "An expected writer or importer is running: $($_.Name) ($($_.ProcessId))" }

New-Item -ItemType Directory -Path $backupRoot | Out-Null
$owner = '*' + [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
Invoke-Checked 'icacls.exe' @($backupRoot, '/inheritance:r', '/grant:r',
    ($owner + ':(OI)(CI)F'), '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F') | Out-Null

$initial = Write-Inventory $source (Join-Path $backupRoot 'source-before.json')
foreach ($database in $databases) {
    $archive = Join-Path $backupRoot "$database.archive.gz"
    Invoke-Checked 'mongodump.exe' @('--uri', $source, '--db', $database, "--archive=$archive", '--gzip')
}
$afterDump = Write-Inventory $source (Join-Path $backupRoot 'source-after-dump.json')
if ($initial -cne $afterDump) {
    throw 'Source collections changed during snapshot. The backups were retained for diagnosis.'
}

New-Item -ItemType Directory -Path (Join-Path $mongoRoot 'data'), (Join-Path $mongoRoot 'log') | Out-Null
Invoke-Checked 'icacls.exe' @($mongoRoot, '/inheritance:r', '/grant:r',
    ($owner + ':(OI)(CI)F'), '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F', '*S-1-5-19:(OI)(CI)M') | Out-Null
$config = Join-Path $mongoRoot 'mongod.cfg'
@'
storage:
  dbPath: E:/CHROMATIC-ATLAS/mongo/data
systemLog:
  destination: file
  path: E:/CHROMATIC-ATLAS/mongo/log/mongod.log
  logAppend: true
net:
  bindIp: 127.0.0.1
  port: 27018
'@ | Set-Content -LiteralPath $config -Encoding utf8

$binary = '"{0}" --config "{1}" --service --serviceName {2}' -f $mongoServer, $config, $serviceName
Invoke-Checked 'sc.exe' @('create', $serviceName, 'binPath=', $binary, 'obj=', 'NT AUTHORITY\LocalService',
    'start=', 'demand', 'DisplayName=', 'Aptlantis Visual Engineering MongoDB')
Start-Service -Name $serviceName

foreach ($database in $databases) {
    $archive = Join-Path $backupRoot "$database.archive.gz"
    Invoke-Checked 'mongorestore.exe' @('--uri', $destination, "--archive=$archive", '--gzip',
        "--nsInclude=$database.*", '--stopOnError', '--maintainInsertionOrder')
}
$target = Write-Inventory $destination (Join-Path $backupRoot 'destination.json')
$current = Write-Inventory $source (Join-Path $backupRoot 'source-after-restore.json')
if ($initial -cne $current -or $initial -cne $target) {
    throw 'The before, after and restored inventories differ. The service was not activated for normal use.'
}

Set-Service -Name $serviceName -StartupType Automatic
$catalog = $current | ConvertFrom-Json -AsHashtable
$summary = [ordered]@{
    source = $source
    destination = $destination
    server_version = $sourceVersion
    service = $serviceName
    status = 'verified'
    comparison = 'Initial source, post-dump source, post-restore source and destination inventories match'
    databases = [ordered]@{}
}
foreach ($database in $databases) {
    $collections = @($catalog[$database])
    $summary.databases[$database] = [ordered]@{
        collections = $collections.Count
        documents = ($collections | ForEach-Object { [long]$_.count } | Measure-Object -Sum).Sum
        archive_sha256 = (Get-FileHash -LiteralPath (Join-Path $backupRoot "$database.archive.gz")).Hash.ToLowerInvariant()
    }
}
$summary | ConvertTo-Json -Depth 8 | Set-Content -LiteralPath (Join-Path $PSScriptRoot 'mongodb.json') -Encoding utf8
$summary | ConvertTo-Json -Depth 8
