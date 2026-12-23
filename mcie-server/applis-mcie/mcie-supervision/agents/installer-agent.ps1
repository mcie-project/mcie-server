# Installe l'agent MCIE Supervision sur Windows. PowerShell en administrateur :
#   powershell -ExecutionPolicy Bypass -File installer-agent.ps1 -Serveur https://IP:10970 -Jeton JETON -Empreinte EMPREINTE
param([Parameter(Mandatory)][string]$Serveur, [Parameter(Mandatory)][string]$Jeton, [string]$Empreinte = '')
$ErrorActionPreference = 'Stop'
if (-not ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) { throw 'Lancez PowerShell en administrateur.' }
$d = "$env:ProgramData\MCIE-Agent"
New-Item -ItemType Directory -Force $d | Out-Null
# seuls le systeme et les administrateurs lisent le jeton et peuvent modifier le script
icacls $d /inheritance:r /grant '*S-1-5-18:(OI)(CI)F' '*S-1-5-32-544:(OI)(CI)F' | Out-Null
Copy-Item (Join-Path $PSScriptRoot 'mcie-agent.ps1') "$d\mcie-agent.ps1" -Force
[IO.File]::WriteAllText("$d\agent.json", (@{ serveur = $Serveur.TrimEnd('/'); jeton = $Jeton; empreinte = $Empreinte } | ConvertTo-Json))
'Premier envoi :'
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "$d\mcie-agent.ps1"
$a = New-ScheduledTaskAction -Execute 'powershell.exe' -Argument "-NoProfile -NonInteractive -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$d\mcie-agent.ps1`""
$t = New-ScheduledTaskTrigger -Once -At (Get-Date) -RepetitionInterval (New-TimeSpan -Minutes 1)
$p = New-ScheduledTaskPrincipal -UserId 'S-1-5-18' -LogonType ServiceAccount
$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit (New-TimeSpan -Minutes 2)
Register-ScheduledTask -TaskName 'MCIE Agent' -Action $a -Trigger $t -Principal $p -Settings $s -Force | Out-Null
'Agent installe (tache planifiee "MCIE Agent").'
