[Setup]
AppName=SamadYar
AppVersion=1.1.0
AppPublisher=Abolfazl Arzandi
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={autopf}\SamadYar
DefaultGroupName=SamadYar
OutputDir=dist_installer
OutputBaseFilename=SamadYar-Setup-v1.1.0
SetupIconFile=app_icon.ico
UninstallDisplayIcon={app}\SamadYar.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
DisableDirPage=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\SamadYar\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\SamadYar"; Filename: "{app}\SamadYar.exe"
Name: "{group}\Uninstall SamadYar"; Filename: "{uninstallexe}"
Name: "{commondesktop}\SamadYar"; Filename: "{app}\SamadYar.exe"

[Run]
Filename: "{app}\SamadYar.exe"; Description: "{cm:LaunchProgram,SamadYar}"; Flags: nowait postinstall skipifsilent