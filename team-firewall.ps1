#Requires -RunAsAdministrator
[CmdletBinding()]
param([ValidateRange(1,65535)][int]$Port=8080)
$ErrorActionPreference='Stop'
$adapter = Get-NetAdapter -Name Tailscale -ErrorAction Stop
$ip = Get-NetIPAddress -InterfaceIndex $adapter.ifIndex -AddressFamily IPv4 |
    Where-Object { $_.IPAddress -match '^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.' } |
    Select-Object -First 1 -ExpandProperty IPAddress
if (!$ip) { throw 'Connect this PC to Tailscale first.' }
if ((Get-NetFirewallProfile -PolicyStore ActiveStore | Where-Object { !$_.Enabled })) {
    Set-NetFirewallProfile -Profile Domain,Private,Public -Enabled True
}
$group = "Recruiting ATS TCP $Port"
# Block other source ranges even if another application has a general allow rule.
$rules = @(
    @{Name="ATS-$Port-BlockNonTail";Action='Block';RemoteAddress=@('0.0.0.0-100.63.255.255','100.128.0.0-255.255.255.255')},
    @{Name="ATS-$Port-AllowTail";Action='Allow';RemoteAddress='100.64.0.0/10';LocalAddress=$ip;InterfaceAlias=$adapter.Name}
)
$otherAdapters = @(Get-NetAdapter | Where-Object { $_.ifIndex -ne $adapter.ifIndex } | Select-Object -ExpandProperty Name)
if ($otherAdapters.Count) {
    $rules += @{Name="ATS-$Port-BlockOtherAdapters";Action='Block';RemoteAddress='Any';InterfaceAlias=$otherAdapters}
}
foreach ($rule in $rules) {
    if (Get-NetFirewallRule -Name $rule.Name -ErrorAction SilentlyContinue) {
        Set-NetFirewallRule @rule -Enabled True -Protocol TCP -Direction Inbound -LocalPort $Port -Profile Any | Out-Null
        continue
    }
    New-NetFirewallRule @rule -DisplayName $rule.Name -Group $group -Protocol TCP -Direction Inbound -LocalPort $Port -Profile Any | Out-Null
}
Write-Host "Configured TCP $Port on the Tailscale adapter."
