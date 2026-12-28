$ErrorActionPreference = 'Stop'

$procName = 'FileX'
$processes = @(Get-Process -Name $procName -ErrorAction SilentlyContinue)
if ($processes.Count -eq 0) {
  Write-Host "$procName is not running; nothing to stop."
  return
}

Write-Host "Stopping $($processes.Count) running '$procName' process(es) before upgrade/uninstall..."
foreach ($process in $processes) {
  $process.CloseMainWindow() | Out-Null
}
Start-Sleep -Seconds 2

$remaining = @(Get-Process -Name $procName -ErrorAction SilentlyContinue)
if ($remaining.Count -gt 0) {
  $remaining | Stop-Process -Force -ErrorAction SilentlyContinue
  Start-Sleep -Seconds 2
}

$remaining = @(Get-Process -Name $procName -ErrorAction SilentlyContinue)
if ($remaining.Count -gt 0) {
  Write-Warning "$procName could not be fully stopped; file locks may remain and the operation could fail."
} else {
  Write-Host "$procName stopped."
}
