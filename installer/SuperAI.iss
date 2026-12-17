; ================================================================
;  SuperAI offline installer  (Inno Setup 6)
;  Everything is inside: the app, its own Python runtime, the AI engine (Ollama)
;  and the AI models. Target PCs need NO internet and NO other software.
;  Built by build_installer.bat - do not compile by hand unless payload\ is ready.
; ================================================================
#define AppName "SuperAI"
#define AppVersion "1.0"
#define Payload "..\build_payload"

[Setup]
AppId={{6B3F0C2E-5A1D-4C8E-9F77-3A1B5C7D9E01}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Rehan Jamal
DefaultDirName={sd}\SuperAI
DefaultGroupName={#AppName}
DisableDirPage=no
AllowNoIcons=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\..\SuperAI_Installer
OutputBaseFilename=SuperAI-Setup
SetupIconFile=..\assets\icon.ico
UninstallDisplayIcon={app}\SuperAI.exe
WizardStyle=modern
; big payload (AI models): split into Setup.exe + 2 GB .bin parts (fits FAT32 USB sticks), like a Windows install disc
DiskSpanning=yes
DiskSliceSize=2100000000
Compression=lzma2/fast
SolidCompression=no
LZMANumBlockThreads=8

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"

[Dirs]
; SuperAI writes its settings, memory and logs next to itself -> make the folder writable for users
Name: "{app}"; Permissions: users-modify
Name: "{app}\data"; Permissions: users-modify
Name: "{app}\logs"; Permissions: users-modify

[Files]
; the app (frozen Python + all libraries)
Source: "{#Payload}\app\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; private AI engine
Source: "{#Payload}\ollama\*"; DestDir: "{app}\ollama"; Flags: ignoreversion recursesubdirs createallsubdirs
; AI models - already compressed, so store them as they are (much faster install)
Source: "{#Payload}\models\*"; DestDir: "{app}\models"; Flags: ignoreversion recursesubdirs createallsubdirs nocompression
; Excel support for the data engine (offline)
Source: "{#Payload}\duckdb_ext\*"; DestDir: "{app}\duckdb_ext"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; Urdu offline voice (eSpeak NG)
Source: "{#Payload}\espeak\*"; DestDir: "{app}\espeak"; Flags: ignoreversion recursesubdirs createallsubdirs skipifsourcedoesntexist
; default settings (no API keys, no personal data)
Source: "{#Payload}\config.json"; DestDir: "{app}"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{group}\SuperAI"; Filename: "{app}\SuperAI.exe"; WorkingDir: "{app}"
Name: "{group}\Uninstall SuperAI"; Filename: "{uninstallexe}"
Name: "{autodesktop}\SuperAI"; Filename: "{app}\SuperAI.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\SuperAI.exe"; Description: "Start SuperAI now"; Flags: nowait postinstall skipifsilent

[UninstallRun]
; stop SuperAI's private AI engine before removing files
Filename: "powershell.exe"; Parameters: "-NoProfile -Command ""Get-Process ollama -ErrorAction SilentlyContinue | Where-Object {{ $_.Path -like '{app}\*' } | Stop-Process -Force"""; Flags: runhidden; RunOnceId: "StopEngine"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\logs"
Type: filesandordirs; Name: "{app}\screenshots"

[Code]
function InitializeSetup(): Boolean;
begin
  Result := True;
  if not IsWin64 then
  begin
    MsgBox('SuperAI needs 64-bit Windows 10 or 11.', mbError, MB_OK);
    Result := False;
  end;
end;

procedure InitializeWizard();
begin
  WizardForm.WelcomeLabel2.Caption :=
    'This installs SuperAI, your local AI assistant, with its own AI engine and models.' + #13#10 + #13#10 +
    'No internet connection and no other software are needed.' + #13#10 +
    'Space needed: about 25 GB. An NVIDIA graphics card makes it much faster (it also runs on CPU).';
end;
