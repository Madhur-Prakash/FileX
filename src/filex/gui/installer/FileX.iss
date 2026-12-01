; FileX installer, for Inno Setup 7.
;
; Open this file in Inno Setup and choose Build > Compile (or run: ISCC FileX.iss).
; Compiling does everything:
;   1. installs FileX's Python requirements and PyInstaller into the Python below,
;   2. downloads the background-removal model once, so Remove BG works offline,
;   3. builds FileX.exe with PyInstaller (FileX.spec) into build\dist\FileX,
;   4. packs it, with ffmpeg (and ffprobe), Tesseract OCR, ImageMagick, Real-ESRGAN and the JPEG XL and
;      jpegtran tools when they are found on this machine, into FileX-Setup-<version>.exe here.
;      pngquant is never bundled: it is GPL. FileX uses it only if the user installs it.
; The first compile takes several minutes. Each step writes its output to a log in
; build\ (pip.log, model.log, pyinstaller.log), named in the error if a step fails.
;
; Options (ISCC /D<name>=<value>, or edit the #define lines below):
;   Python       python.exe to build with              default: newest installed Python 3.11+
;   BuildApp     0 = package the existing build\dist   default: 1
;   FfmpegExe    ffmpeg.exe to bundle ("" = none)      default: found automatically
;   TesseractDir Tesseract-OCR folder to bundle        default: found automatically
;   JxlDir       folder with cjxl.exe and djxl.exe     default: found on PATH (libjxl, BSD)
;   JpegtranExe  jpegtran.exe to bundle                 default: found on PATH (libjpeg-turbo)
;   MagickDir    ImageMagick folder to bundle ("" = none) default: found on PATH
;   RealesrganDir Real-ESRGAN folder to bundle ("" = none) default: C:\Tools\realesrgan, or on PATH

; Python as registered by its installer (PEP 514): never a virtual environment that
; happens to be first on PATH. Per-user installs are checked before all-users ones.
#define PyExe(Key, Minor) ReadReg(Key, "Software\Python\PythonCore\3." + Minor + "\InstallPath", "ExecutablePath", "")
#ifndef Python
  #if PyExe(HKEY_CURRENT_USER, "15") != ""
    #define Python PyExe(HKEY_CURRENT_USER, "15")
  #elif PyExe(HKEY_LOCAL_MACHINE_64, "15") != ""
    #define Python PyExe(HKEY_LOCAL_MACHINE_64, "15")
  #elif PyExe(HKEY_CURRENT_USER, "14") != ""
    #define Python PyExe(HKEY_CURRENT_USER, "14")
  #elif PyExe(HKEY_LOCAL_MACHINE_64, "14") != ""
    #define Python PyExe(HKEY_LOCAL_MACHINE_64, "14")
  #elif PyExe(HKEY_CURRENT_USER, "13") != ""
    #define Python PyExe(HKEY_CURRENT_USER, "13")
  #elif PyExe(HKEY_LOCAL_MACHINE_64, "13") != ""
    #define Python PyExe(HKEY_LOCAL_MACHINE_64, "13")
  #elif PyExe(HKEY_CURRENT_USER, "12") != ""
    #define Python PyExe(HKEY_CURRENT_USER, "12")
  #elif PyExe(HKEY_LOCAL_MACHINE_64, "12") != ""
    #define Python PyExe(HKEY_LOCAL_MACHINE_64, "12")
  #elif PyExe(HKEY_CURRENT_USER, "11") != ""
    #define Python PyExe(HKEY_CURRENT_USER, "11")
  #elif PyExe(HKEY_LOCAL_MACHINE_64, "11") != ""
    #define Python PyExe(HKEY_LOCAL_MACHINE_64, "11")
  #else
    #define Python "python"
  #endif
#endif
#ifndef BuildApp
  #define BuildApp 1
#endif
; ISCC /DBuildApp=0 arrives as the text "0", which #if would take as true.
#define BuildApp Int(BuildApp, 1)

#define AppName "FileX"
#define AppExe "FileX.exe"
#define AppPublisher "Madhur Prakash Mangal"
#define AppUrl "https://github.com/Madhur-Prakash/FileX"
; Held by the running app, so Setup can ask to close it first.
#define AppMutexName "FileXDesktopRunning"

#define Here RemoveBackslashUnlessRoot(SourcePath)
; This file sits in <repository>\src\filex\gui\installer.
#define GuiDir ExtractFileDir(Here)
#define Root ExtractFileDir(ExtractFileDir(ExtractFileDir(GuiDir)))
#define BuildDir Here + "\build"
#define Cmd GetEnv("ComSpec")
#define SW_HIDE 0

; ---- 1-3: build FileX.exe ------------------------------------------------------------

#if BuildApp
  #pragma message "FileX: building with " + Python
  #expr Exec(Cmd, '/S /C "if not exist "' + BuildDir + '" mkdir "' + BuildDir + '""', Here, 1, SW_HIDE)

  #pragma message "FileX: installing Python requirements (log: build\pip.log)..."
  #if Exec(Cmd, '/S /C ""' + Python + '" -m pip install --upgrade "pyinstaller>=6.10" -e "' + Root + '[gui]" > "' + BuildDir + '\pip.log" 2>&1"', Root, 1, SW_HIDE) != 0
    #error Installing FileX's Python requirements failed: see build\pip.log, or set Python to a working python.exe.
  #endif

  ; Quick when rembg already has the model; FileX.spec then bundles it from there.
  #pragma message "FileX: fetching the background-removal model, about 176 MB the first time (log: build\model.log)..."
  #if Exec(Cmd, '/S /C ""' + Python + '" -c "from rembg.sessions.u2net import U2netSession; print(U2netSession.download_models())" > "' + BuildDir + '\model.log" 2>&1"', Root, 1, SW_HIDE) != 0
    #error Could not fetch the background-removal model: see build\model.log (it needs internet the first time).
  #endif

  #pragma message "FileX: building FileX.exe with PyInstaller, a few minutes (log: build\pyinstaller.log)..."
  #if Exec(Cmd, '/S /C ""' + Python + '" -m PyInstaller --noconfirm --clean --distpath "' + BuildDir + '\dist" --workpath "' + BuildDir + '\work" "' + Here + '\FileX.spec" > "' + BuildDir + '\pyinstaller.log" 2>&1"', Here, 1, SW_HIDE) != 0
    #error PyInstaller could not build FileX.exe: see build\pyinstaller.log.
  #endif
#endif

#define AppExePath BuildDir + "\dist\FileX\" + AppExe
#if !FileExists(AppExePath)
  #error build\dist\FileX\FileX.exe is missing. Compile with BuildApp=1 to build it.
#endif
#define AppVersion GetStringFileInfo(AppExePath, "ProductVersion")

; ---- 4: programs to bundle, if this machine has them ---------------------------------

#ifndef FfmpegExe
  #if FileExists("C:\ProgramData\chocolatey\lib\ffmpeg\tools\ffmpeg\bin\ffmpeg.exe")
    #define FfmpegExe "C:\ProgramData\chocolatey\lib\ffmpeg\tools\ffmpeg\bin\ffmpeg.exe"
  #elif FileExists("C:\ProgramData\chocolatey\lib\ffmpeg-full\tools\ffmpeg\bin\ffmpeg.exe")
    #define FfmpegExe "C:\ProgramData\chocolatey\lib\ffmpeg-full\tools\ffmpeg\bin\ffmpeg.exe"
  #elif FileExists("C:\ffmpeg\bin\ffmpeg.exe")
    #define FfmpegExe "C:\ffmpeg\bin\ffmpeg.exe"
  #elif FileExists("C:\Program Files\ffmpeg\bin\ffmpeg.exe")
    #define FfmpegExe "C:\Program Files\ffmpeg\bin\ffmpeg.exe"
  #else
    #define FfmpegExe ""
  #endif
#endif
#ifndef TesseractDir
  #if FileExists("C:\Program Files\Tesseract-OCR\tesseract.exe")
    #define TesseractDir "C:\Program Files\Tesseract-OCR"
  #elif FileExists("C:\Program Files (x86)\Tesseract-OCR\tesseract.exe")
    #define TesseractDir "C:\Program Files (x86)\Tesseract-OCR"
  #else
    #define TesseractDir ""
  #endif
#endif
; The preprocessor can't search PATH (FileSearch exists only in [Code]), so walk it one
; folder at a time: set PathName, then "#for {...} PathStep" leaves the match in PathHit.
#define PathName ""
#define PathRest ""
#define PathDir ""
#define PathHit ""
#sub PathStep
  #expr PathDir = Trim(StringChange(Copy(PathRest, 1, Pos(";", PathRest) - 1), '"', ""))
  #expr PathRest = Copy(PathRest, Pos(";", PathRest) + 1, Len(PathRest))
  #if PathDir != "" && FileExists(AddBackslash(PathDir) + PathName)
    #expr PathHit = AddBackslash(PathDir) + PathName
  #endif
#endsub
#ifndef JxlDir
  #expr PathName = "cjxl.exe", PathRest = GetEnv("PATH") + ";", PathHit = ""
  #for {0; PathHit == "" && Len(PathRest) > 0; 0} PathStep
  #define JxlDir PathHit == "" ? "" : ExtractFileDir(PathHit)
#endif
#ifndef JpegtranExe
  #expr PathName = "jpegtran.exe", PathRest = GetEnv("PATH") + ";", PathHit = ""
  #for {0; PathHit == "" && Len(PathRest) > 0; 0} PathStep
  #define JpegtranExe PathHit
#endif
; ImageMagick (for Magick effects and sheets) is bundled as its whole folder: magick.exe
; needs the DLLs, coder modules and *.xml settings beside it. delegates.xml tells a real
; ImageMagick folder from a launcher that only forwards to one (as Chocolatey's bin has).
#ifndef MagickDir
  #expr PathName = "magick.exe", PathRest = GetEnv("PATH") + ";", PathHit = ""
  #for {0; PathHit == "" && Len(PathRest) > 0; 0} PathStep
  #if PathHit != "" && FileExists(AddBackslash(ExtractFileDir(PathHit)) + "delegates.xml")
    #define MagickDir ExtractFileDir(PathHit)
  #else
    #define MagickDir ""
  #endif
#endif
#if MagickDir != ""
  #pragma message "FileX: bundling ImageMagick from " + MagickDir
#endif
; Real-ESRGAN (for AI upscaling) is bundled with its DLLs and its models folder: from
; C:\Tools\realesrgan, where the docs put it, or wherever it is on PATH. BSD-3 licensed.
#ifndef RealesrganDir
  #if FileExists("C:\Tools\realesrgan\realesrgan-ncnn-vulkan.exe")
    #define RealesrganDir "C:\Tools\realesrgan"
  #else
    #expr PathName = "realesrgan-ncnn-vulkan.exe", PathRest = GetEnv("PATH") + ";", PathHit = ""
    #for {0; PathHit == "" && Len(PathRest) > 0; 0} PathStep
    #define RealesrganDir PathHit == "" ? "" : ExtractFileDir(PathHit)
  #endif
#endif
#if RealesrganDir != ""
  #if !DirExists(AddBackslash(RealesrganDir) + "models")
    #error Real-ESRGAN was found in RealesrganDir, but without its models folder beside it.
  #endif
  #pragma message "FileX: bundling Real-ESRGAN from " + RealesrganDir
#else
  #pragma warning "Real-ESRGAN not found: the installed FileX will offer only Standard upscaling."
#endif
#if JxlDir != ""
  #pragma message "FileX: bundling the JPEG XL tools from " + JxlDir
#endif
#if JpegtranExe != ""
  #pragma message "FileX: bundling " + JpegtranExe
#endif
#if FfmpegExe == ""
  #pragma warning "ffmpeg not found: the installed FileX will need ffmpeg installed separately for video and audio."
#endif
#if TesseractDir == ""
  #pragma warning "Tesseract not found: the installed FileX will need Tesseract installed separately for OCR."
#endif

[Setup]
AppId={{AAC069CC-DF96-4465-B571-DCD7A0AC811C}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppUrl}
AppSupportURL={#AppUrl}
AppMutex={#AppMutexName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
; Installs for the current user without admin rights; the user can choose all users.
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile={#Root}\LICENSE.md
SetupIconFile={#GuiDir}\assets\filex.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
OutputDir={#Here}
OutputBaseFilename=FileX-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
VersionInfoVersion={#AppVersion}
VersionInfoProductName={#AppName}
VersionInfoDescription={#AppName} Setup

[Tasks]
Name: "startup"; Description: "Start FileX when I sign in (it waits in the tray for Ctrl-drags)"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[InstallDelete]
; An upgrade replaces the app rather than copying over it. Files the new build no longer
; has must not linger: an old filex-<version>.dist-info made 2.0 report itself as 1.0.0,
; and a library that was updated or dropped could be loaded instead of the new one.
; Nothing of the user's is lost: settings live in the registry and ~\.filex, and the
; background-removal model under _internal\models comes back with the new files.
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{app}\tools"

[Files]
Source: "{#BuildDir}\dist\FileX\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
#if FfmpegExe != ""
Source: "{#FfmpegExe}"; DestDir: "{app}\tools\ffmpeg"; Flags: ignoreversion
; ffprobe reads a video's codec, size, rotation and HDR before compressing it
Source: "{#ExtractFilePath(FfmpegExe)}ffprobe.exe"; DestDir: "{app}\tools\ffmpeg"; Flags: ignoreversion skipifsourcedoesntexist
#endif
#if JxlDir != ""
Source: "{#JxlDir}\cjxl.exe"; DestDir: "{app}\tools\jxl"; Flags: ignoreversion
Source: "{#JxlDir}\djxl.exe"; DestDir: "{app}\tools\jxl"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#JxlDir}\*.dll"; DestDir: "{app}\tools\jxl"; Flags: ignoreversion skipifsourcedoesntexist
#endif
#if JpegtranExe != ""
Source: "{#JpegtranExe}"; DestDir: "{app}\tools\jpegtran"; Flags: ignoreversion
Source: "{#ExtractFilePath(JpegtranExe)}*.dll"; DestDir: "{app}\tools\jpegtran"; Flags: ignoreversion skipifsourcedoesntexist
#endif
#if MagickDir != ""
; Without its documentation, uninstaller and the ffmpeg.exe some versions carry.
Source: "{#MagickDir}\*"; DestDir: "{app}\tools\imagemagick"; Excludes: "\www\*,\images\*,unins*,*.pdb,ffmpeg.exe"; Flags: ignoreversion recursesubdirs createallsubdirs
#endif
#if RealesrganDir != ""
Source: "{#RealesrganDir}\realesrgan-ncnn-vulkan.exe"; DestDir: "{app}\tools\realesrgan"; Flags: ignoreversion
Source: "{#RealesrganDir}\*.dll"; DestDir: "{app}\tools\realesrgan"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#RealesrganDir}\models\*"; DestDir: "{app}\tools\realesrgan\models"; Flags: ignoreversion
#endif
#if TesseractDir != ""
Source: "{#TesseractDir}\tesseract.exe"; DestDir: "{app}\tools\tesseract"; Flags: ignoreversion
Source: "{#TesseractDir}\*.dll"; DestDir: "{app}\tools\tesseract"; Flags: ignoreversion
Source: "{#TesseractDir}\tessdata\eng.traineddata"; DestDir: "{app}\tools\tesseract\tessdata"; Flags: ignoreversion
Source: "{#TesseractDir}\tessdata\osd.traineddata"; DestDir: "{app}\tools\tesseract\tessdata"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#TesseractDir}\tessdata\configs\*"; DestDir: "{app}\tools\tesseract\tessdata\configs"; Flags: ignoreversion skipifsourcedoesntexist
Source: "{#TesseractDir}\tessdata\tessconfigs\*"; DestDir: "{app}\tools\tesseract\tessdata\tessconfigs"; Flags: ignoreversion skipifsourcedoesntexist
#endif

[Icons]
; The shortcut opens FileX's settings (it starts FileX first if it is not running).
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--settings"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Parameters: "--settings"; Tasks: desktopicon

[Registry]
; The same entry FileX's own "Start FileX with Windows" setting uses.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#AppName}"; ValueData: """{app}\{#AppExe}"""; Flags: uninsdeletevalue; Tasks: startup
; FileX's settings, removed with the app.
Root: HKCU; Subkey: "Software\FileX"; Flags: uninsdeletekey dontcreatekey

[Run]
Filename: "{app}\{#AppExe}"; Description: "Start FileX now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{sys}\taskkill.exe"; Parameters: "/IM {#AppExe} /F"; Flags: runhidden; RunOnceId: "StopFileX"

[Messages]
FinishedLabel=FileX is installed.%n%nIt waits in the tray: hold Ctrl while you drag any file, and a wheel of options opens around it. Drop the file on what you want done.
