; Installateur Windows de Rubaro (Inno Setup 6), repris de Foulée.
;
; Construit par packaging\build.ps1 (sur GitHub Actions, workflow « Windows ») :
;   iscc /DAppVersion=0.2.0b1 /DNumericVersion=0.2.0.1 /DStageDir=...\build\stage /DOutputDir=...\build\out pecule.iss
;
; - installation pour l'utilisateur seul, sans droits d'administrateur :
;   %LOCALAPPDATA%\Programs\Pecule (programme) ; les données vont dans %LOCALAPPDATA%\Pecule ;
; - une mise à jour se fait par-dessus : Rubaro se ferme, le programme est remplacé, Rubaro se relance ;
; - la désinstallation garde toujours les données (base, sauvegardes, copie du classeur) : on les retrouve en
;   réinstallant Rubaro, et on les efface soi-même si on le veut vraiment.

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef NumericVersion
  #define NumericVersion "0.0.0.0"
#endif
#ifndef StageDir
  #define StageDir "..\build\stage"
#endif
#ifndef OutputDir
  #define OutputDir "..\build\out"
#endif
#define AppGuid "{7EECBD26-469B-439B-96EC-266FF685A910}"
#define RunKey "Software\Microsoft\Windows\CurrentVersion\Run"

[Setup]
AppId={#StringChange(AppGuid, "{", "{{")}
AppName=Rubaro
AppVersion={#AppVersion}
AppVerName=Rubaro {#AppVersion}
AppPublisher=Rubaro
AppPublisherURL=https://github.com/willyl02/pecule
AppSupportURL=https://github.com/willyl02/pecule
AppUpdatesURL=https://github.com/willyl02/pecule/releases
VersionInfoVersion={#NumericVersion}
VersionInfoProductName=Rubaro
VersionInfoProductTextVersion={#AppVersion}
VersionInfoDescription=Installation de Rubaro
DefaultDirName={localappdata}\Programs\Pecule
DefaultGroupName=Rubaro
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
PrivilegesRequired=lowest
OutputDir={#OutputDir}
OutputBaseFilename=Pecule-Setup-{#AppVersion}
SetupIconFile={#StageDir}\Pecule.ico
UninstallDisplayIcon={app}\Pecule.ico
UninstallDisplayName=Rubaro
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
CloseApplications=yes
RestartApplications=no
ShowLanguageDialog=no
LanguageDetectionMethod=none
UsePreviousTasks=yes
SetupLogging=yes

[Languages]
Name: "fr"; MessagesFile: "compiler:Languages\French.isl"

[CustomMessages]
fr.TaskDesktop=Créer une icône sur le Bureau
fr.TaskStartup=Lancer Rubaro à l'ouverture de session (pour l'avoir sur vos téléphones)
fr.RunNow=Ouvrir Rubaro maintenant
fr.KeptData=Rubaro est désinstallé. Tes données sont conservées dans %1 : tu les retrouveras en réinstallant Rubaro.

[Tasks]
Name: "bureau"; Description: "{cm:TaskDesktop}"
Name: "demarrage"; Description: "{cm:TaskStartup}"

[InstallDelete]
; L'ancien Python et ses bibliothèques partent avant la copie du nouveau : rien ne traîne d'une version à l'autre
Type: filesandordirs; Name: "{app}\python"
; L'application s'appelait Pécule jusqu'à la 0.43 : ses anciens raccourcis laissent la place à ceux de Rubaro
Type: files; Name: "{autoprograms}\Pécule.lnk"
Type: files; Name: "{autodesktop}\Pécule.lnk"

[Files]
Source: "{#StageDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Rubaro"; Filename: "{app}\python\Pecule.exe"; Parameters: "-m pecule"; WorkingDir: "{app}"; IconFilename: "{app}\Pecule.ico"; Comment: "Les finances du foyer, sur ton PC"
Name: "{autodesktop}\Rubaro"; Filename: "{app}\python\Pecule.exe"; Parameters: "-m pecule"; WorkingDir: "{app}"; IconFilename: "{app}\Pecule.ico"; Comment: "Les finances du foyer, sur ton PC"; Tasks: bureau

[Registry]
; Seulement à la première installation : ensuite, c'est le menu de l'icône (près de l'horloge) qui décide
Root: HKCU; Subkey: "{#RunKey}"; ValueType: string; ValueName: "Pecule"; ValueData: """{app}\python\Pecule.exe"" -m pecule --at-login"; Tasks: demarrage; Check: not WasInstalled

[Run]
Filename: "{app}\python\Pecule.exe"; Parameters: "-m pecule"; WorkingDir: "{app}"; Description: "{cm:RunNow}"; Flags: postinstall nowait skipifsilent
; Mise à jour silencieuse lancée depuis Rubaro : il se relance tout seul
Filename: "{app}\python\Pecule.exe"; Parameters: "-m pecule --after-update"; WorkingDir: "{app}"; Flags: nowait; Check: WizardSilent

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[Code]
var
  WasInstalledFlag: Boolean;

function WasInstalled: Boolean;
begin
  Result := WasInstalledFlag;
end;

function InitializeSetup: Boolean;
begin
  WasInstalledFlag := RegKeyExists(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{#AppGuid}_is1');
  Result := True;
end;

{ Mise à jour : les choix de la première installation restent (icônes, démarrage) }
function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := (PageID = wpSelectTasks) and WasInstalledFlag;
end;

{ Demande à Rubaro de se fermer proprement (il répond à « --quit »), puis arrête ce qui tournerait encore
  depuis le dossier du programme }
procedure CloseApp;
var
  ResultCode: Integer;
  Python, Folder: String;
begin
  Python := ExpandConstant('{app}\python\python.exe');
  if FileExists(Python) then
    Exec(Python, '-m pecule --quit', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  if DirExists(ExpandConstant('{app}')) then
  begin
    Folder := ExpandConstant('{app}');
    StringChangeEx(Folder, '''', '''''', True);
    Exec(ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe'),
      '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "Get-Process | Where-Object { $_.Path -like ''' +
      Folder + '\*'' } | Stop-Process -Force -ErrorAction SilentlyContinue"',
      '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  CloseApp;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usUninstall then
  begin
    CloseApp;
    { Retire Rubaro de Claude Desktop (seulement l'entrée de cette installation), avant que Python soit effacé }
    if FileExists(ExpandConstant('{app}\python\python.exe')) then
      Exec(ExpandConstant('{app}\python\python.exe'), '-m pecule --retirer-claude', '', SW_HIDE,
        ewWaitUntilTerminated, ResultCode);
  end;
  if CurUninstallStep = usPostUninstall then
  begin
    RegDeleteValue(HKCU, '{#RunKey}', 'Pecule');
    if not UninstallSilent then
      MsgBox(FmtMessage(CustomMessage('KeptData'), [ExpandConstant('{localappdata}\Pecule')]), mbInformation, MB_OK);
  end;
end;
