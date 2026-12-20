; Peckverter – Offline-Datei-Konverter
; Kompilieren:  ISCC.exe /DStage="<staging-ordner>" /DAssets="<assets-ordner>" /O"<ausgabe>" Peckverter.iss

#define AppName "Peckverter"
#define AppVersion "1.3.0"
#ifndef Stage
  #define Stage "..\build\stage"
#endif
#ifndef Assets
  #define Assets "..\assets"
#endif

[Setup]
AppId={{6B7C2E41-5D0A-4F7B-9C2E-7A1F0B3D9E11}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Peckverter
AppComments=Offline-Datei-Konverter mit Rechtsklick-Menü
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputBaseFilename=Peckverter-Setup-{#AppVersion}
SetupIconFile={#Assets}\peckverter.ico
UninstallDisplayIcon={app}\Peckverter.exe
UninstallDisplayName={#AppName} – Datei-Konverter
WizardStyle=modern
WizardImageFile={#Assets}\wizard.bmp,{#Assets}\wizard@2x.bmp
WizardSmallImageFile={#Assets}\small.bmp,{#Assets}\small@2x.bmp
Compression=lzma2/ultra64
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=6
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
ChangesAssociations=yes
MinVersion=10.0

[Languages]
Name: "de"; MessagesFile: "compiler:Languages\German.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
de.CtxMenu=Rechtsklick-Menü „Convert to“ im Explorer hinzufügen
en.CtxMenu=Add "Convert to" to the Explorer right-click menu
de.Integration=Integration:
en.Integration=Integration:
de.Launch=Peckverter jetzt starten
en.Launch=Launch Peckverter now

[Tasks]
Name: "contextmenu"; Description: "{cm:CtxMenu}"; GroupDescription: "{cm:Integration}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Reste vom früheren Namen „Konverto“ (gleiche AppId -> Update ersetzt die alte Installation)
Type: files; Name: "{app}\Konverto.exe"
Type: files; Name: "{autodesktop}\Konverto.lnk"
Type: filesandordirs; Name: "{autoprograms}\Konverto"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Peckverter.exe"
Name: "{group}\{#AppName} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Peckverter.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Peckverter.exe"; Parameters: "--register"; StatusMsg: "Rechtsklick-Menü wird eingerichtet …"; Flags: runhidden waituntilterminated; Tasks: contextmenu
Filename: "{app}\Peckverter.exe"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent
; Nach einem automatischen Update aus Peckverter heraus (still) das Programm wieder öffnen
Filename: "{app}\Peckverter.exe"; Flags: nowait; Check: IsAutoUpdate

[UninstallRun]
Filename: "{app}\Peckverter.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; RunOnceId: "UnregCtx"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\engines"
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{tmp}\PeckverterLOProfile"

[Code]
function IsAutoUpdate: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:autoupdate|0}') = '1');
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  rc: Integer;
begin
  // Beim Update ohne Kontextmenü-Task alte Einträge entfernen
  if (CurStep = ssPostInstall) and (not WizardIsTaskSelected('contextmenu')) then
    Exec(ExpandConstant('{app}\Peckverter.exe'), '--unregister', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;
