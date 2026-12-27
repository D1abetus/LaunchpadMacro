; Installer for Inno Setup 6. The version and the built app's folder are given
; on the command line: ISCC /DVersion=1.2.3 /DDist=folder setup.iss
[Setup]
AppId={{6B0E2B0C-5E0D-4E0B-9C55-2F8C6A3D71A4}
AppName=Launchpad Macro
AppVersion={#Version}
DefaultDirName={localappdata}\Programs\LaunchpadMacro
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DisableDirPage=yes
DisableProgramGroupPage=yes
CloseApplications=no
OutputDir=output
OutputBaseFilename=LaunchpadMacroSetup
SetupIconFile=launchpad_macro\icon.ico
UninstallDisplayIcon={app}\LaunchpadMacro.exe
WizardStyle=modern
SolidCompression=yes

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "{#Dist}\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autodesktop}\Launchpad Macro"; Filename: "{app}\LaunchpadMacro.exe"; WorkingDir: "{app}"
Name: "{autoprograms}\Launchpad Macro"; Filename: "{app}\LaunchpadMacro.exe"; WorkingDir: "{app}"

[Run]
Filename: "{app}\LaunchpadMacro.exe"; Description: "Start Launchpad Macro"; WorkingDir: "{app}"; Flags: nowait postinstall

[UninstallRun]
Filename: "{app}\LaunchpadMacro.exe"; Parameters: "--quit"; RunOnceId: "Quit"

[Code]
var
  Installed: Boolean;

function AppFile: String;
begin
  Result := ExpandConstant('{app}\LaunchpadMacro.exe');
end;

{ Windows refuses to open a program's file for writing while it runs. }
function IsRunning: Boolean;
var
  Stream: TFileStream;
begin
  Result := False;
  if FileExists(AppFile) then
    try
      Stream := TFileStream.Create(AppFile, fmOpenReadWrite);
      Stream.Free;
    except
      Result := True;
    end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Code, Tries: Integer;
begin
  Result := '';
  if not IsRunning then
    exit;
  { Closes the app the normal way, which saves the pads. }
  Exec(AppFile, '--quit', '', SW_HIDE, ewWaitUntilTerminated, Code);
  for Tries := 1 to 60 do
  begin
    if not IsRunning then
      exit;
    Sleep(250);
  end;
  Result := 'Launchpad Macro is still running. Right-click its icon by the clock, choose Quit and try again.';
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    Installed := True;
end;

{ After an update that did not go through, bring the old version back up. }
procedure DeinitializeSetup;
var
  Code: Integer;
begin
  if WizardSilent and not Installed then
    try
      if FileExists(AppFile) then
        Exec(AppFile, '', '', SW_SHOWNORMAL, ewNoWait, Code);
    except
      { Setup ended before it knew the folder, so the app was not touched. }
    end;
end;
