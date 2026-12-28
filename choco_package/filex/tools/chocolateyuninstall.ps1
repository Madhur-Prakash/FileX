$ErrorActionPreference = 'Stop'

$packageArgs = @{
  packageName    = $env:ChocolateyPackageName
  softwareName   = 'FileX*'
  fileType       = 'exe'
  silentArgs     = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP-'
  validExitCodes = @(0, 3010, 1641)
}

[array]$key = Get-UninstallRegistryKey -SoftwareName $packageArgs['softwareName']

if ($key.Count -eq 1) {
  $key | ForEach-Object {
    $packageArgs['file'] = $_.UninstallString -replace '"', ''
    Uninstall-ChocolateyPackage @packageArgs
  }
} elseif ($key.Count -eq 0) {
  Write-Warning "$($packageArgs['packageName']) is not installed (no matching 'Add/Remove Programs' entry found). Nothing to do."
} else {
  Write-Warning "$($key.Count) entries matching '$($packageArgs['softwareName'])' were found. Nothing was uninstalled, to avoid removing the wrong program."
  $key | ForEach-Object { Write-Warning "- $($_.DisplayName) => $($_.UninstallString)" }
}
