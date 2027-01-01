; Squibild Windows 8.1 / 10 / 11 Installer (Inno Setup 6)
#ifndef MyAppVersion
  #define MyAppVersion "5.1.0"
#endif
#ifndef MySourceDir
  #define MySourceDir "..\..\dist\Squibild"
#endif
#ifndef MyOutputDir
  #define MyOutputDir "..\..\release-files-windows"
#endif
#ifndef MyIconFile
  #define MyIconFile "squibild.ico"
#endif
#ifndef MyLicenseFile
  #define MyLicenseFile "..\..\LICENSE"
#endif
#define HelperTaskName "Squibild Print Screen Helper"

[Setup]
AppId={{7B4D2E89-3C1A-4F6B-9E2D-5A8C1F4E7B23}
AppName=Squibild
AppVersion={#MyAppVersion}
AppVerName=Squibild {#MyAppVersion}
AppPublisher=Joseph Palmer
AppPublisherURL=https://github.com/jpalmercht-create/squibild
AppSupportURL=https://github.com/jpalmercht-create/squibild/issues
AppUpdatesURL=https://github.com/jpalmercht-create/squibild/releases
DefaultDirName={autopf}\Squibild
DefaultGroupName=Squibild
DisableProgramGroupPage=yes
LicenseFile={#MyLicenseFile}
OutputDir={#MyOutputDir}
OutputBaseFilename=Squibild-{#MyAppVersion}-windows-x64-setup
SetupIconFile={#MyIconFile}
UninstallDisplayIcon={app}\Squibild.exe
; Windows 8.1 (6.3), Windows 10, Windows 11 (64-bit)
MinVersion=6.3
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
; Administrator rights are required to register the hidden per-user logon task
; that lets Print Screen capture over elevated (administrator) windows.
PrivilegesRequired=admin
UsePreviousAppDir=yes
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Start Squibild automatically when Windows starts"; GroupDescription: "Startup:"; Flags: unchecked

[Files]
Source: "{#MySourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\Squibild"; Filename: "{app}\Squibild.exe"
Name: "{autodesktop}\Squibild"; Filename: "{app}\Squibild.exe"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Squibild"; ValueData: """{app}\Squibild.exe"""; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\Squibild.exe"; Description: "{cm:LaunchProgram,Squibild}"; Flags: nowait postinstall skipifsilent runasoriginaluser

[Code]
procedure StopSquibildProcesses();
var
  ResultCode: Integer;
begin
  Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "{#HelperTaskName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /T /IM Squibild.exe', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
end;

function ExtractUninstallExecutable(const Value: String): String;
var
  S, LowerS, Rest: String;
  P, I, StartAt: Integer;
begin
  Result := '';
  S := Trim(Value);
  if S = '' then Exit;
  if S[1] = '"' then begin
    Rest := Copy(S, 2, Length(S) - 1);
    P := Pos('"', Rest);
    if P <= 1 then Exit;
    S := Copy(Rest, 1, P - 1);
    Result := Trim(S);
    Exit;
  end;
  LowerS := Lowercase(S);
  StartAt := 1;
  while StartAt <= Length(LowerS) - 3 do begin
    if Copy(LowerS, StartAt, 4) = '.exe' then begin
      I := StartAt + 4;
      if (I > Length(S)) or (S[I] = ' ') or (S[I] = #9) then begin
        Result := Trim(Copy(S, 1, StartAt + 3));
        Exit;
      end;
    end;
    StartAt := StartAt + 1;
  end;
end;

procedure CleanupLegacyPerUserInstall();
var
  UninstKey, UninstStr, UninstExe: String;
  ResultCode: Integer;
begin
  UninstKey := 'Software\Microsoft\Windows\CurrentVersion\Uninstall\{7B4D2E89-3C1A-4F6B-9E2D-5A8C1F4E7B23}_is1';
  if RegQueryStringValue(HKCU, UninstKey, 'UninstallString', UninstStr) then begin
    UninstExe := ExtractUninstallExecutable(UninstStr);
    if (UninstExe <> '') and FileExists(UninstExe) then begin
      Log('Removing prior per-user Squibild install: ' + UninstExe);
      Exec(UninstExe, '/VERYSILENT /NORESTART /SUPPRESSMSGBOXES', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  StopSquibildProcesses();
  CleanupLegacyPerUserInstall();
end;

procedure CreatePrintScreenHelperTask();
var
  Exe, Cmd, Ps, PsPath: String;
  ResultCode: Integer;
begin
  Exe := ExpandConstant('{app}\Squibild.exe');
  Cmd := '\"' + Exe + '\" --printscreen-helper';
  if Exec(ExpandConstant('{sys}\schtasks.exe'),
          '/Create /F /SC ONLOGON /RL HIGHEST /TN "{#HelperTaskName}" /TR "' + Cmd + '"',
          '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Log('schtasks /Create exit code: ' + IntToStr(ResultCode))
  else
    Log('Could not start schtasks to create the Print Screen helper task.');
  Ps := '$t = Get-ScheduledTask -TaskName ''{#HelperTaskName}''; ' +
        '$t.Settings.DisallowStartIfOnBatteries = $false; ' +
        '$t.Settings.StopIfGoingOnBatteries = $false; ' +
        '$t.Settings.ExecutionTimeLimit = ''PT0S''; ' +
        'Set-ScheduledTask -InputObject $t | Out-Null';
  PsPath := ExpandConstant('{sys}\WindowsPowerShell\v1.0\powershell.exe');
  if Exec(PsPath, '-NoProfile -NonInteractive -ExecutionPolicy Bypass -Command "' + Ps + '"',
          '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Log('Print Screen helper task settings exit code: ' + IntToStr(ResultCode));
  if Exec(ExpandConstant('{sys}\schtasks.exe'), '/Run /TN "{#HelperTaskName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode) then
    Log('schtasks /Run exit code: ' + IntToStr(ResultCode));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
    CreatePrintScreenHelperTask();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ResultCode: Integer;
begin
  if CurUninstallStep = usUninstall then begin
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/End /TN "{#HelperTaskName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    Exec(ExpandConstant('{sys}\schtasks.exe'), '/Delete /F /TN "{#HelperTaskName}"', '', SW_HIDE, ewWaitUntilTerminated, ResultCode);
    StopSquibildProcesses();
  end;
end;
