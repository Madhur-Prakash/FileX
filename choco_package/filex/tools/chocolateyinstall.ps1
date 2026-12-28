$ErrorActionPreference = 'Stop'

$url64      = 'https://pub-97c1679c1d924780bcd3041a93a3929d.r2.dev/FileX-Setup-2.7.0.exe'
$checksum64 = '7DDE4628C2B9A540AFB00BEEFB13974C84DFF0C042342313046B32BBCCA60C2E'

$packageArgs = @{
  packageName    = $env:ChocolateyPackageName
  fileType       = 'exe'
  url64bit       = $url64
  checksum64     = $checksum64
  checksumType64 = 'sha256'
  silentArgs     = '/VERYSILENT /SUPPRESSMSGBOXES /NORESTART /SP- /MERGETASKS="startup"'
  validExitCodes = @(0, 3010, 1641)
  softwareName   = 'FileX*'
}

Install-ChocolateyPackage @packageArgs
