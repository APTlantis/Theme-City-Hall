$ErrorActionPreference = 'Stop'
$source = 'D:\THEME-DESIGNER\THEME-WORKBOOK'
$destination = 'E:\EVALUATIONS\THEME-WORKBOOK'
if (Test-Path -LiteralPath $destination) {
    throw 'Workbook destination already exists. Inspect its receipt before retrying.'
}
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -match '^siyuan.*\.exe$' -and $_.CommandLine -like "*$source*"
} | ForEach-Object { throw "The source workbook is open in process $($_.ProcessId)." }

$lock = Join-Path $source '.lock'
$guard = if (Test-Path -LiteralPath $lock) {
    [IO.File]::Open($lock, [IO.FileMode]::Open, [IO.FileAccess]::Read, [IO.FileShare]::None)
}
try {
    New-Item -ItemType Directory -Path $destination | Out-Null
    $owner = '*' + [Security.Principal.WindowsIdentity]::GetCurrent().User.Value
    $acl = @($destination, '/inheritance:r', '/grant:r',
        ($owner + ':(OI)(CI)F'), '*S-1-5-32-544:(OI)(CI)F', '*S-1-5-18:(OI)(CI)F')
    & icacls.exe @acl | Out-Null
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not protect the target workspace and its private configuration.'
    }
    $log = Join-Path $PSScriptRoot 'siyuan-copy.log'
    & robocopy.exe $source $destination /E /COPY:DAT /DCOPY:DAT /XJ /R:1 /W:1 /NP /NFL /NDL /XF .lock /XD (Join-Path $source 'temp') "/LOG:$log"
    if ($LASTEXITCODE -ge 8) {
        throw "Workbook copy reported exit code $LASTEXITCODE."
    }
    & python.exe -B (Join-Path $PSScriptRoot 'verify-siyuan-copy.py') $source $destination
    if ($LASTEXITCODE -ne 0) {
        throw 'Workbook file verification failed.'
    }
} finally {
    if ($guard) {
        $guard.Dispose()
    }
}
