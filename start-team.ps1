param([switch]$InstallTasks,[switch]$Serve,[switch]$Backup,[switch]$SetupAdmin,[switch]$ResetAdmin,[string]$BackupFolder)
$ErrorActionPreference='Stop'
Set-Location -LiteralPath $PSScriptRoot
$settings=@{}
foreach ($line in Get-Content -LiteralPath .env -ErrorAction SilentlyContinue) {
    if ($line -match '^([A-Z_]+)=(.*)$') { $settings[$Matches[1]]=$Matches[2].Trim() }
}
if ($settings['TEAM_MODE'] -notin @('1','true')) { throw 'Set TEAM_MODE=1 in the project .env before starting team mode.' }
$env:TEAM_MODE='1'
$python=Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
$db=Join-Path $PSScriptRoot 'data\local\ats.sqlite3'
$env:DATABASE_URL='sqlite:///'+$db.Replace('\','/')
$logDir=Join-Path $PSScriptRoot 'data\team'
New-Item -ItemType Directory -Force $logDir | Out-Null
function Check([string]$operation) { if ($LASTEXITCODE -ne 0) {throw "$operation failed with exit code $LASTEXITCODE"} }
if ($ResetAdmin) {
    Push-Location backend
    try {
        & $python -m app.bootstrap_admin --reset
        Check 'Admin reset'
        Write-Host 'Administrator ready. Sign in with your new passphrase.'
    } finally {Pop-Location}
    return
}
if ($SetupAdmin) {
    Push-Location backend
    try {
        & $python -m alembic upgrade head
        Check 'Migration'
        & $python -m app.bootstrap_admin
        Check 'Admin setup'
    } finally {Pop-Location}
    return
}
if ($Backup) {
    if (!$BackupFolder) {$BackupFolder=$settings['TEAM_BACKUP_FOLDER']}
    if (!$BackupFolder -or ![IO.Path]::IsPathRooted($BackupFolder)) {throw 'Choose an absolute local TEAM_BACKUP_FOLDER in .env.'}
    & $python -m app.sqlite_backup --source $db --destination $BackupFolder >> (Join-Path $logDir 'backup.log')
    if ($LASTEXITCODE -ne 0) {
        Add-Content (Join-Path $logDir 'backup.log') ("{0:u} Backup or restore test failed." -f [DateTime]::Now)
        throw 'Backup or restore test failed.'
    }
    return
}
$exe="$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$scriptArgs='-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "' + $PSCommandPath + '"'
if ($InstallTasks) {
    if (!$settings['TEAM_BACKUP_FOLDER']) {throw 'Set TEAM_BACKUP_FOLDER in .env first.'}
    $owner=[Security.Principal.WindowsIdentity]::GetCurrent().Name
    $credential=Get-Credential -UserName $owner -Message 'Account that owns the OneDrive sync. Enter its Windows password for Task Scheduler.'
    if (!$credential -or $credential.UserName -ne $owner) {throw 'Use the signed-in OneDrive owner.'}
    $policy=New-ScheduledTaskSettingsSet -StartWhenAvailable -RestartCount 12 -RestartInterval (New-TimeSpan -Minutes 5) -ExecutionTimeLimit ([TimeSpan]::Zero) -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew
    foreach ($job in @('Serve','Backup')) {
        $trigger = if ($job -eq 'Serve') { New-ScheduledTaskTrigger -AtStartup } else { New-ScheduledTaskTrigger -Daily -At '02:00' }
        $action=New-ScheduledTaskAction -Execute $exe -Argument "$scriptArgs -$job" -WorkingDirectory $PSScriptRoot
        Register-ScheduledTask -TaskName "Recruiting ATS $job" -Action $action -Trigger $trigger -Settings $policy -User $owner -Password $credential.GetNetworkCredential().Password -RunLevel Limited -Force | Out-Null
    }
    return
}
if (!$Serve) {
    $cli = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
    $ip = & $cli ip -4 | Select-Object -First 1
    if (!$ip) {Write-Warning 'No Tailscale IPv4 detected; checking localhost.'; $ip = '127.0.0.1'}
    $url = "http://${ip}:8080"
    function Test-DirectListener {
        $owners = @{}
        foreach ($line in netstat -ano -p TCP) {
            if ($line -match '^\s*TCP\s+(?<address>[0-9.]+):8080\s+\S+\s+LISTENING\s+(?<owner>[0-9]+)') {
                $owners[$Matches.address] = $Matches.owner
            }
        }
        if (!$owners['0.0.0.0'] -and (!$owners[$ip] -or $owners[$ip] -ne $owners['127.0.0.1'])) {return $false}
        try {
            $response = Invoke-WebRequest -UseBasicParsing "$url/api/health" -TimeoutSec 3
            return (($response.Content | ConvertFrom-Json).status -eq 'ok')
        } catch {return $false}
    }
    if (!(Test-DirectListener)) {
        $task=Get-ScheduledTask -TaskName 'Recruiting ATS Serve' -ErrorAction SilentlyContinue
        if ($task) { Start-ScheduledTask -TaskName $task.TaskName }
        else {
            Start-Process -FilePath $exe -ArgumentList "$scriptArgs -Serve" -WorkingDirectory $PSScriptRoot -WindowStyle Hidden
        }
    }
    for ($attempt=0; $attempt -lt 90; $attempt++) {
        if (Test-DirectListener) {break}
        Start-Sleep -Seconds 1
    }
    netstat -ano -p TCP | Select-String '^\s*TCP\s+\S+:8080\s+.*LISTENING' | ForEach-Object {$_.Line}
    if ($attempt -eq 90) {throw 'Team server did not become healthy. See data/team/server*.err.log.'}
    if ($ip -eq '127.0.0.1') {Write-Warning 'Local ATS is ready. Connect Tailscale before sharing a team URL.'; return}
    Write-Host "Kanchan: open $url/ in your browser."
    Write-Host "From Kanchan's PC: Test-NetConnection $ip -Port 8080"
    return
}
# A single supervisor owns one web process and one worker.
$lock=$null
try {
    $lock=[IO.File]::Open((Join-Path $logDir 'server.lock'),'OpenOrCreate','ReadWrite','None')
    $stamp=Get-Date -Format 'yyyyMMdd-HHmmss'
    $launch='-NoProfile -NonInteractive -ExecutionPolicy Bypass -File "'+(Join-Path $PSScriptRoot 'run-local.ps1')+'" -Team'
    $service=Start-Process -FilePath $exe -ArgumentList $launch -WorkingDirectory $PSScriptRoot -WindowStyle Hidden -PassThru -Wait -RedirectStandardOutput (Join-Path $logDir "server-$stamp.log") -RedirectStandardError (Join-Path $logDir "server-$stamp.err.log")
    if ($service.ExitCode -ne 0) {throw "Team service exited with code $($service.ExitCode)"}
} catch {
    Add-Content (Join-Path $logDir 'server.log') ("{0:u} {1}" -f [DateTime]::Now,$_.Exception.Message)
    exit 1
} finally {if ($lock) {$lock.Dispose()}}
