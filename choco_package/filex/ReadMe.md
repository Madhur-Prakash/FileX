# FileX Chocolatey package

This downloader package fetches the `FileX-Setup` executable listed in [GitHub Releases](https://github.com/Madhur-Prakash/FileX/releases), verifies its SHA256 checksum, and runs it silently. It does not install external tools separately; set up any tools your features need as described in [Dependencies](https://github.com/Madhur-Prakash/FileX/blob/main/docs/DEPENDENCIES.md).

FileX is open source under the MIT License and is maintained by Madhur Prakash Mangal and Nandika Gupta.

Install or upgrade with:

```powershell
choco install filex
choco upgrade filex
```

The package targets Windows x64-compatible systems. The installer is run silently and enables FileX's start-at-sign-in option.

Project: [Madhur-Prakash/FileX](https://github.com/Madhur-Prakash/FileX)  
Desktop app guide: [DESKTOP_APP.md](https://github.com/Madhur-Prakash/FileX/blob/main/docs/DESKTOP_APP.md)
