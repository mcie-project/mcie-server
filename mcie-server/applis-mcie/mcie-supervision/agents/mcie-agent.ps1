# Agent MCIE Supervision pour Windows (PowerShell 5.1 ou plus recent). Lance chaque minute par le Planificateur de taches.
# Configuration : C:\ProgramData\MCIE-Agent\agent.json  { "serveur": "https://IP:10970", "jeton": "...", "empreinte": "..." }
param([switch]$Voir)
$ErrorActionPreference = 'Stop'
$c = [IO.File]::ReadAllText("$env:ProgramData\MCIE-Agent\agent.json") | ConvertFrom-Json
$os = Get-CimInstance Win32_OperatingSystem
$v = @{}
$cpu = (Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average
$v['cpu.utilise'] = @([double]$cpu, '%', 'Processeur utilisé')
$v['memoire.utilise'] = @([math]::Round(100 * (1 - $os.FreePhysicalMemory / $os.TotalVisibleMemorySize), 1), '%', 'Mémoire utilisée')
$v['memoire.disponible'] = @([double]$os.FreePhysicalMemory * 1024, 'o', 'Mémoire disponible')
$v['systeme.uptime'] = @([math]::Floor(((Get-Date) - $os.LastBootUpTime).TotalSeconds), 's', 'Durée de fonctionnement')
$v['systeme.processus'] = @([double]$os.NumberOfProcesses, '', 'Processus')
foreach ($d in Get-CimInstance Win32_LogicalDisk -Filter 'DriveType=3') {
  if ($d.Size) {
    $v["disque.utilise[$($d.DeviceID)]"] = @([math]::Round(100 * (1 - $d.FreeSpace / $d.Size), 1), '%', "Disque $($d.DeviceID) utilisé")
    $v["disque.libre[$($d.DeviceID)]"] = @([double]$d.FreeSpace, 'o', "Disque $($d.DeviceID) libre")
  }
}
foreach ($n in Get-CimInstance Win32_PerfRawData_Tcpip_NetworkInterface | Where-Object { $_.BytesTotalPersec -gt 0 -and $_.Name -notmatch 'isatap|Teredo|Loopback' }) {
  $v["reseau.recu[$($n.Name)]"] = @([double]$n.BytesReceivedPersec, 'bit/s', "$($n.Name) : débit reçu", 1)
  $v["reseau.envoye[$($n.Name)]"] = @([double]$n.BytesSentPersec, 'bit/s', "$($n.Name) : débit envoyé", 1)
}
$arretes = @(Get-CimInstance Win32_Service -Filter "StartMode='Auto' AND State<>'Running' AND ExitCode<>0").Count
$v['services.arretes'] = @([double]$arretes, '', 'Services automatiques arrêtés en erreur')
if ($Voir) { $v.GetEnumerator() | Sort-Object Name | ForEach-Object { '{0,-40} {1} {2}' -f $_.Name, $_.Value[0], $_.Value[1] }; exit }
$corps = @{ version = '1.0.0'; infos = @{ systeme = $os.Caption; noyau = $os.Version; nom = $env:COMPUTERNAME; coeurs = [Environment]::ProcessorCount }; valeurs = $v } | ConvertTo-Json -Depth 5 -Compress
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
if ($c.empreinte) {
  # certificat cree par le serveur : on verifie son empreinte SHA-256 exacte
  if (-not ('MCIE.Verif' -as [type])) {
    Add-Type @'
using System; using System.Net; using System.Net.Security; using System.Security.Cryptography; using System.Security.Cryptography.X509Certificates;
namespace MCIE { public static class Verif { public static string Attendue;
  public static bool Ok(object s, X509Certificate c, X509Chain h, SslPolicyErrors e) {
    using (var a = SHA256.Create()) { return BitConverter.ToString(a.ComputeHash(c.GetRawCertData())).Replace("-", "").Equals(Attendue, StringComparison.OrdinalIgnoreCase); } }
  public static void Activer() { ServicePointManager.ServerCertificateValidationCallback = Ok; } } }
'@
  }
  [MCIE.Verif]::Attendue = $c.empreinte
  [MCIE.Verif]::Activer()
}
$r = [Net.HttpWebRequest]::Create("$($c.serveur)/agent")
$r.Method = 'POST'; $r.ContentType = 'application/json'; $r.Timeout = 20000
$r.Headers.Add('Authorization', "Bearer $($c.jeton)")
$b = [Text.Encoding]::UTF8.GetBytes($corps)
$f = $r.GetRequestStream(); $f.Write($b, 0, $b.Length); $f.Close()
$p = $r.GetResponse()
(New-Object IO.StreamReader($p.GetResponseStream())).ReadToEnd()
$p.Close()
