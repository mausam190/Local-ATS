param([switch]$ShowLogin, [switch]$Team)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$data = Join-Path $PSScriptRoot 'data\local'
$credentialFile = Join-Path $data 'admin.xml'
$teamConfigured = (Test-Path .env) -and (Select-String -LiteralPath .env -Pattern '^TEAM_MODE=(true|1)\s*$' -Quiet)
if ($teamConfigured -and !$Team) {
    if ($ShowLogin) {throw 'Team mode uses individual logins.'}
    & "$PSScriptRoot\start-team.ps1"
    return
}
$env:TEAM_MODE = if ($Team) {'1'} else {'0'}
if ($ShowLogin) {
    $credential = Import-Clixml -LiteralPath $credentialFile
    Write-Host $credential.UserName $credential.GetNetworkCredential().Password
    return
}
$listener = [Net.NetworkInformation.IPGlobalProperties]::GetIPGlobalProperties().GetActiveTcpListeners() |
    Where-Object { $_.Port -eq 8080 -and $_.Address.ToString() -in @('127.0.0.1','0.0.0.0','::') }
if ($listener) {
    try {
        $api = Invoke-RestMethod 'http://127.0.0.1:8080/openapi.json' -TimeoutSec 3
    } catch { $api = $null }
    if (!$Team -and $api.info.title -eq 'Recruiting ATS' -and (Test-Path $credentialFile)) {
        Write-Host 'Recruiting ATS is already running. Open http://127.0.0.1:8080'
        return
    }
    throw 'Port 8080 is already in use. Close the application using that port and try again.'
}
function CheckExit([string]$step) {
    if ($LASTEXITCODE -ne 0) { throw "$step failed (exit $LASTEXITCODE). See the output above." }
}
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path $python)) {
    if (Get-Command py.exe -ErrorAction SilentlyContinue) { & py.exe -3.13 -m venv .venv }
    elseif (Get-Command python.exe -ErrorAction SilentlyContinue) { & python.exe -m venv .venv }
    else { throw 'Install Python 3.13 x64 with pip and the Python launcher from python.org.' }
    CheckExit 'Creating .venv (install Python 3.13 x64 with pip and the launcher)'
}
& $python -c "import sys; sys.exit(0 if sys.version_info >= (3,11) else 1)"
CheckExit 'Python version check (install Python 3.13 x64)'
if (!(Get-Command node.exe -ErrorAction SilentlyContinue)) {
    $env:Path = "${env:ProgramFiles}\nodejs;$env:Path"
}
if (!(Get-Command npm.cmd -ErrorAction SilentlyContinue)) {
    throw 'Install Node.js 24 LTS x64 with npm from nodejs.org.'
}
& node.exe -e "process.exit(Number(process.versions.node.split('.')[0]) >= 24 ? 0 : 1)"
CheckExit 'Node version check (install Node.js 24 LTS x64 with npm)'
New-Item -ItemType Directory -Force $data | Out-Null
$manifest = (Get-FileHash backend/pyproject.toml).Hash
$stamp = '.venv\ats-manifest.txt'
if (!(Test-Path $stamp) -or (Get-Content $stamp) -ne $manifest) {
    & $python -m pip install -e ./backend
    CheckExit 'Installing Python dependencies'
    Set-Content $stamp $manifest
}
Push-Location frontend
try {
    $manifest = (Get-FileHash package-lock.json).Hash
    $stamp = 'node_modules\.ats-manifest'
    if (!(Test-Path $stamp) -or (Get-Content $stamp) -ne $manifest) {
        & npm.cmd ci --no-audit --no-fund
        CheckExit 'Installing frontend dependencies'
        Set-Content $stamp $manifest
    }
    & npm.cmd run build
    CheckExit 'Building frontend'
} finally { Pop-Location }
if (!$Team -and !(Test-Path $credentialFile)) {
    $random = & $python -c "import secrets;print(secrets.token_urlsafe(24))"
    CheckExit 'Generating admin password'
    $secure = ConvertTo-SecureString $random -AsPlainText -Force
    [pscredential]::new('admin@example.test', $secure) | Export-Clixml $credentialFile
}
$env:DATABASE_URL = 'sqlite:///' + (Join-Path $data 'ats.sqlite3').Replace('\','/')
$env:ATS_ORIGIN = 'http://127.0.0.1:8080'
$env:LLM_PROVIDER = 'disabled'
$env:SESSION_SECRET = & $python -c "import secrets;print(secrets.token_hex(32))"
CheckExit 'Generating session key'
$worker = $null
if (Test-Path .env) {
    foreach ($line in Get-Content .env) {
        if ($line -match '^RESUME_(LOCAL_ROOT|PILOT_FOLDER|SHARED_FOLDER)=(.+)$') {
            [Environment]::SetEnvironmentVariable("RESUME_" + $Matches[1], $Matches[2].Trim(), 'Process')
        }
    }
}
Push-Location backend
try {
    & $python -m alembic upgrade head
    CheckExit 'Database migrations'
    $bindAddress = '127.0.0.1'
    if ($Team) {
        $cli = Join-Path $env:ProgramFiles 'Tailscale\tailscale.exe'
        $status = (& $cli status --json | ConvertFrom-Json)
        if ($status.BackendState -ne 'Running') {throw 'Connect Tailscale on this host first.'}
        $ip = $status.Self.TailscaleIPs | Where-Object {$_ -match '^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.'} | Select-Object -First 1
        if (!$ip) {throw 'Tailscale IPv4 is unavailable.'}
        foreach ($name in @('BlockNonTail','AllowTail')) {
            $rule = Get-NetFirewallRule -PolicyStore ActiveStore -Name "ATS-8080-$name" -ErrorAction Stop
            $ports = $rule | Get-NetFirewallPortFilter
            $addresses = $rule | Get-NetFirewallAddressFilter
            $action = if ($name -eq 'AllowTail') {'Allow'} else {'Block'}
            if ($rule.Enabled -ne 'True' -or $rule.Direction -ne 'Inbound' -or $rule.Action -ne $action -or
                $ports.LocalPort -ne '8080' -or $ports.Protocol -ne 'TCP') {throw 'Run team-firewall.ps1 as administrator.'}
            if ($name -eq 'AllowTail' -and ($addresses.LocalAddress -notcontains $ip -or
                ($addresses.RemoteAddress -notcontains '100.64.0.0/10' -and $addresses.RemoteAddress -notcontains '100.64.0.0/255.192.0.0'))) {throw 'Refresh team-firewall.ps1 for this Tailscale address.'}
        }
        $dns = ([string]$status.Self.DNSName).TrimEnd('.')
        $hosts = @($ip, $env:COMPUTERNAME, '127.0.0.1','localhost')
        if ($dns) {$hosts += @($dns, $dns.Split('.')[0])}
        $env:ATS_TEAM_ORIGINS = (($hosts | ForEach-Object {"http://"+$_.ToLowerInvariant()+":8080"} | Sort-Object -Unique) -join ',')
        $env:ATS_ORIGIN = "http://"+$ip+":8080"
        $env:ATS_ENV = 'team'
        & $python -c "from app.bootstrap_admin import require_team_admin; require_team_admin()"
        CheckExit 'Team admin check'
        $bindAddress = '0.0.0.0'
        Write-Host "Team ATS at $env:ATS_ORIGIN"
    } else {
        $credential = Import-Clixml $credentialFile
        $credential.GetNetworkCredential().Password | & $python -m app.local_demo
        CheckExit 'Preparing demo database'
        Write-Host "Open $env:ATS_ORIGIN . Login: $($credential.UserName)"
        Write-Host 'Show the password in another PowerShell with: powershell -ExecutionPolicy Bypass -File .\run-local.ps1 -ShowLogin'
        Write-Host 'Press Ctrl+C to stop.'
    }
    if ($env:RESUME_LOCAL_ROOT -and $env:RESUME_PILOT_FOLDER) {
        if ($env:RESUME_SHARED_FOLDER) {
            $verified = $false
            foreach ($key in Get-ChildItem 'HKCU:\Software\SyncEngines\Providers\OneDrive' -ErrorAction SilentlyContinue) {
                $mount = Get-ItemProperty -LiteralPath $key.PSPath
                if ($mount.MountPoint -ne $env:RESUME_LOCAL_ROOT -or !$mount.FullRemotePath) { continue }
                $library = [uri]$mount.UrlNamespace
                $remote = [uri]$mount.FullRemotePath
                $libraryPath = [uri]::UnescapeDataString($library.AbsolutePath).TrimEnd('/')
                $path = [uri]::UnescapeDataString($remote.AbsolutePath).TrimEnd('/')
                $verified = $remote.Scheme -eq 'https' -and $library.Authority -eq $remote.Authority -and
                    $path -eq (($libraryPath -replace '/[^/]+$','') + '/' + $env:RESUME_SHARED_FOLDER.Trim('/'))
                if ($verified) { break }
            }
            if (!$verified) {
                throw 'Shared folder mapping unavailable. In OneDrive on the web, open the authorized Database folder and choose Add shortcut to My files. Sign in to the desktop app with the same work account and wait for sync.'
            }
        }
        $env:RESUME_CONNECTOR = 'local'
        $env:RESUME_SYNC_INTERVAL = '60'
        $workerLogs = @{}
        if ($Team) {
            $stem = Join-Path $data ("..\team\worker-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
            $workerLogs = @{RedirectStandardOutput="$stem.log"; RedirectStandardError="$stem.err.log"}
        }
        $worker = Start-Process @workerLogs -FilePath $python -ArgumentList '-m','app.worker','run' -WindowStyle Hidden -PassThru
    }
    & $python -m uvicorn app.local_demo:web --factory --host $bindAddress --port 8080 --no-access-log --no-proxy-headers
    CheckExit 'Local ATS server'
 } finally {
    if ($worker -and !$worker.HasExited) { $worker.Kill() }
    Pop-Location
}
