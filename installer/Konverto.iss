; Konverto – Offline-Datei-Konverter
; Kompilieren:  ISCC.exe /DStage="<staging-ordner>" /DAssets="<assets-ordner>" /O"<ausgabe>" Konverto.iss

#define AppName "Konverto"
#define AppVersion "1.1.0"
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
AppPublisher=Konverto
AppComments=Offline-Datei-Konverter mit Rechtsklick-Menü
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
OutputBaseFilename=Konverto-Setup-{#AppVersion}
SetupIconFile={#Assets}\konverto.ico
UninstallDisplayIcon={app}\Konverto.exe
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
de.Launch=Konverto jetzt starten
en.Launch=Launch Konverto now

[Tasks]
Name: "contextmenu"; Description: "{cm:CtxMenu}"; GroupDescription: "{cm:Integration}"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "{#Stage}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\Konverto.exe"
Name: "{group}\{#AppName} deinstallieren"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\Konverto.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\Konverto.exe"; Parameters: "--register"; StatusMsg: "Rechtsklick-Menü wird eingerichtet …"; Flags: runhidden waituntilterminated; Tasks: contextmenu
Filename: "{app}\Konverto.exe"; Description: "{cm:Launch}"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "{app}\Konverto.exe"; Parameters: "--unregister"; Flags: runhidden waituntilterminated; RunOnceId: "UnregCtx"

[UninstallDelete]
Type: filesandordirs; Name: "{app}\engines"
Type: filesandordirs; Name: "{app}\_internal"
Type: filesandordirs; Name: "{tmp}\KonvertoLOProfile"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  rc: Integer;
begin
  // Beim Update ohne Kontextmenü-Task alte Einträge entfernen
  if (CurStep = ssPostInstall) and (not WizardIsTaskSelected('contextmenu')) then
    Exec(ExpandConstant('{app}\Konverto.exe'), '--unregister', '', SW_HIDE, ewWaitUntilTerminated, rc);
end;
