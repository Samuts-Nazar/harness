; Inno Setup: iscc /DAppVersion=0.1.0 packaging\installer.iss (after PyInstaller) makes dist\Harness-Setup.exe
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
[Setup]
AppId={{5E7B7F0B-2C0E-4E0C-9C6E-2B8F6B1D7A41}
AppName=Harness
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\Harness
DisableProgramGroupPage=yes
DisableDirPage=yes
; for this user only: no administrator rights
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\dist
OutputBaseFilename=Harness-Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\Harness.exe
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "uk"; MessagesFile: "compiler:Languages\Ukrainian.isl"

[InstallDelete]
; an update leaves no old files; saved games are in %LOCALAPPDATA%\Harness and stay
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\Harness\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Harness"; Filename: "{app}\Harness.exe"
Name: "{autodesktop}\Harness"; Filename: "{app}\Harness.exe"

[Run]
Filename: "{app}\Harness.exe"; Description: "{cm:LaunchProgram,Harness}"; Flags: nowait postinstall skipifsilent
