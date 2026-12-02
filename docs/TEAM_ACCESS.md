# Team access on Windows

The team server serves React and FastAPI on TCP 8080 and uses the existing
`data/local/ats.sqlite3` database. The local launcher stays loopback-only by
default. Keep the machine awake and connected to Tailscale during service hours.

## Owner setup

1. In Tailscale, connect the host and your teammates to the same tailnet. Grant
   only the intended users or devices access to the host on TCP 8080 in your
   tailnet policy. Enable MagicDNS if you want a machine-name URL. On this
   Windows host enable Tailscale **Run unattended** for availability before
   Windows sign-in. OneDrive desktop may still require its owner to sign in
   before it hydrates cloud-only files. Already indexed candidates are in SQLite.
2. Use the Windows account that owns the existing OneDrive shortcut. Open
   PowerShell in the project directory. The existing native installation must
   have its Python environment and Node dependencies available. Close the
   existing local ATS with Ctrl+C at cutover. The next worker resumes its queue;
   an interrupted file becomes eligible again after its lease expires.
3. Edit the ignored project `.env`. Preserve the existing resume settings.
   Add or update the following entries. Substitute an absolute local folder
   that the OneDrive owner can write. Backups contain candidate data and
   password hashes. Choose an access-controlled folder on an encrypted drive,
   outside OneDrive or any other synchronized folder.

   ```dotenv
   TEAM_MODE=1
   TEAM_BACKUP_FOLDER=D:\Private ATS Backups
   ```

4. Open **PowerShell as Administrator**, using that same Windows account.
   These commands use only a process-scoped script execution policy:

   ```powershell
   Set-Location 'C:\Users\KMPL\Videos\ATS AI'
   Set-ExecutionPolicy -Scope Process Bypass -Force
   .\team-firewall.ps1
   .\start-team.ps1 -SetupAdmin
   .\start-team.ps1 -Backup
   .\start-team.ps1 -InstallTasks
   .\start-team.ps1
   ```

   **SetupAdmin** prompts locally for your own email and password. If a real
   active administrator already exists, sign in using that account. Team mode
   excludes the demo admin from login and session validation and skips demo
   seeding. Use a passphrase of at least 15 characters with at least 5 distinct
   characters. **InstallTasks** prompts for the Windows owner's password so
   Task Scheduler can run while signed out. Use the account password rather
   than a Windows Hello PIN. Keep this credential out of chat and the .env file.
   A domain policy denying batch logon must be resolved by the Windows admin.

5. Find the addresses to share:

   ```powershell
   $ts = & "$env:ProgramFiles\Tailscale\tailscale.exe" status --json | ConvertFrom-Json
   'http://' + $ts.Self.DNSName.TrimEnd('.') + ':8080'
   'http://' + ($ts.Self.TailscaleIPs | Where-Object { $_ -like '100.*' } | Select-Object -First 1) + ':8080'
   ```

   Open **one of the Tailscale addresses** before creating invitations so invite
   links point to a host reachable by teammates. Sign in, open **Administration
   → Add a user**, enter the teammate's email, select **Recruiter** or
   **Administrator**, and click **Create invitation**. Share the link privately.
   The recipient sets their own password. Links are single-use and expire in
   24 hours. If a link expires, the administrator can use the existing password
   recovery flow when the organization's SMTP relay is configured.

## Teammates

1. Connect Tailscale using the work account authorized by your tailnet admin.
2. Open the private invitation and set your passphrase. Sign in with the
   invited email. Bookmark the host URL with port 8080.
3. Select **Candidates** or use the top search bar. For example, search for
   `(LPN OR LVN) AND Epic`. Recruiters can upload resumes and add candidates
   to vacancy pipelines. Only administrators can invite other users.
4. If the DNS name fails, try the supplied 100.x IP URL. Switching between
   these names requires a separate login because cookies are host-only.

## Network and sessions

The Windows launcher obtains the current IPv4 and names from Tailscale and
builds an explicit origin allowlist. Web and API requests share a single
origin. Cross-origin writes are rejected. Session cookies are HttpOnly and
SameSite=Strict. Direct HTTP inside Tailscale uses a host-only cookie without
the Secure flag; the tailnet transport encrypts device-to-device traffic.
Do not port-forward 8080 or enable Tailscale Funnel. The server ignores
forwarded headers and rejects peers outside loopback and 100.64.0.0/10.
Login and recovery routes are rate-limited (30 attempts per path and peer IP
per minute per server process). Restarting the host service requires signing
in again.

The firewall script enables Windows Firewall profiles. Its sole
allow rule is scoped to the Tailscale adapter, its current local IPv4 address,
and remote 100.64.0.0/10. It also adds block rules for other remote IPv4
ranges and enumerated non-Tailscale adapters. The team server listens directly on loopback and the IPv4 address from `tailscale ip -4`. Set `TEAM_BIND=0.0.0.0` in the local .env to request all IPv4 interfaces. At startup the launcher removes any node-level Tailscale Serve mapping on port 8080. Other ports are preserved. Use the machine address printed by start-team.ps1.
Re-run the rule script after an adapter or Tailscale IP change.

## Background tasks and logs

- **Recruiting ATS Serve** starts at host boot, runs as the configured owner,
  and retries after failure. **Recruiting ATS Backup** runs daily at 02:00
  Windows local time and can catch up after a missed start.
- `start-team.ps1` starts the registered server task. Before task installation
  it can launch a hidden background supervisor for a manual trial.
- Inspect task status with `Get-ScheduledTask -TaskName 'Recruiting ATS *'`.
  Inspect the most recent run with
  `Get-ScheduledTaskInfo -TaskName 'Recruiting ATS Serve'` or
  `Get-ScheduledTaskInfo -TaskName 'Recruiting ATS Backup'`.
- Logs are in `data/team/`: per-start server and worker output/error logs,
  supervisor startup failures in `server.log`, and completed backup tests in
  `backup.log`. HTTP access logging is disabled. Restrict this directory
  and the project database to the owner and system administrators.
- To stop the scheduled service use
  `Stop-ScheduledTask -TaskName 'Recruiting ATS Serve'`. Before changing
  operating modes check that its web server and worker have exited. To return
  to local mode, disable the Serve task, set TEAM_MODE=0, and run run-local.ps1.

## Backup and recovery

Backups use SQLite's online backup API so committed WAL changes are included.
Each run writes a temporary snapshot, restores it to a separate temporary
database, checks integrity, foreign keys and ATS tables, and only then publishes
the timestamped backup. Keep adequate free space for the snapshot plus its
restore test. Retention is owner-managed; older snapshots are preserved.

To run now or verify a specific existing snapshot:

```powershell
.\start-team.ps1 -Backup
.\.venv\Scripts\python.exe -m app.sqlite_backup --restore-test 'D:\Private ATS Backups\ats-REPLACE-WITH-FILENAME.sqlite3'
```

For actual recovery, stop both web and import processes, disable scheduled
starts, and verify the selected backup first. Move the existing ats.sqlite3
and any accompanying ats.sqlite3-wal and ats.sqlite3-shm together to a
private recovery directory. Copy the verified snapshot into data/local as
ats.sqlite3. Restart and confirm login, candidate counts, and pipeline stages
before resuming imports. The SQLite backup covers the database. Store a
separate protected copy of host configuration and deployment files.

## Host acceptance

From a second authorized device, check both the address and login, candidate
search, and the recruiter's permissions. From a device off Tailscale verify
the Wi-Fi address cannot reach TCP 8080. Reboot the host and confirm service
availability, OneDrive hydration, and a successful daily backup in the chosen
folder. These checks depend on your tailnet policy, Windows logon rights and
backup storage.

## Recover a team administrator

From the project folder on the host, run `powershell.exe -NoProfile -ExecutionPolicy Bypass -File .\start-team.ps1 -ResetAdmin`. Enter your own email and confirm a passphrase of 15 to 256 characters with at least five distinct characters. Recovery activates that account as an administrator, disables the demo account, and revokes sessions and pending reset or invitation links for both accounts. Sign in again. The server can stay running.
