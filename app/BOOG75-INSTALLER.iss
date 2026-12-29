; Separate per-user installer for the BOOG75 adaptation. Inno Setup 6 or 7.
#define AppName "Aether HE BOOG75 R140-Experimental"
#define AppVersion "2.19.0-r140.1"
#define ExeName "AetherHE-BOOG75.exe"
[Setup]
AppId={{198F6D55-F067-4F7D-9DAB-76FE8D0CF672}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Aether HE BOOG75 community adaptation
DefaultDirName={localappdata}\Programs\AetherHE-BOOG75
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
ShowLanguageDialog=yes
UsePreviousLanguage=no
DisableDirPage=no
UsePreviousAppDir=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\release
OutputBaseFilename=AetherHE-BOOG75-2.19.0-R140-Experimental-Setup-RU-EN
SetupIconFile=ui\assets\logo.ico
UninstallDisplayIcon={app}\AetherHE-BOOG75.ico
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
RestartApplications=no
LicenseFile=LICENSE
VersionInfoVersion=2.19.0.1

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"; InfoBeforeFile: "R140-en.txt"
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"; InfoBeforeFile: "R140-ru.txt"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "ui\assets\logo.ico"; DestDir: "{app}"; DestName: "AetherHE-BOOG75.ico"; Flags: ignoreversion
Source: "..\release\AetherHE-BOOG75\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "LICENSE"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "NOTICE.md"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "THIRD_PARTY_NOTICES.md"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "AI_DISCLOSURE.md"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "PRIVACY.md"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "BOOG75-MIT-LICENSE.txt"; DestDir: "{app}\legal"; Flags: ignoreversion
Source: "BOOG75-RELEASE-2.19.0-r140.1.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "BOOG75-CHANGELOG.md"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#ExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\AetherHE-BOOG75.ico"; IconIndex: 0; AppUserModelID: "AetherHE.BOOG75"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{userdesktop}\{#AppName}"; Filename: "{app}\{#ExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\AetherHE-BOOG75.ico"; IconIndex: 0; AppUserModelID: "AetherHE.BOOG75"; Tasks: desktopicon

[Registry]
; Written by the app only when "Start with Windows" is on. Removed on uninstall.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "AetherHE-BOOG75"; Flags: uninsdeletevalue dontcreatekey

[Run]
Filename: "{app}\{#ExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent unchecked

; Do not delete profile/backups or WebView preferences on uninstall.
; No firmware writes, driver installs  or elevated actions.
