Unicode true
ManifestDPIAware true
ManifestSupportedOS all
RequestExecutionLevel user
SetCompressor /SOLID zlib
SetDatablockOptimize on
!include MUI2.nsh
!include LogicLib.nsh
!include FileFunc.nsh
!include x64.nsh
!include WinVer.nsh
!define KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\character-voice-studio"
!define CLIENT "Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
!define APPID "character-voice-studio"
!define IDENT "App\studio-install.ini"

Name "Voice Studio"
OutFile "${SETUP}"
InstallDir "$LOCALAPPDATA\Programs\${APPID}"
BrandingText "Voice Studio  ${VERSION}"
VIProductVersion "${VERSION}"
VIAddVersionKey "ProductVersion" "${VERSION}"
VIAddVersionKey "ProductName" "Voice Studio"
VIAddVersionKey "FileDescription" "Voice Studio for Windows x64"
VIAddVersionKey "FileVersion" "${VERSION}"
VIAddVersionKey "LegalCopyright" "Voice Studio contributors"
ShowInstDetails nevershow
ShowUninstDetails nevershow
!define MUI_ICON "${ICONFILE}"
!define MUI_UNICON "${ICONFILE}"
!define MUI_ABORTWARNING
!define MUI_WELCOMEPAGE_TITLE "Install Voice Studio"
!define MUI_WELCOMEPAGE_TEXT "Create, clone and record voices on this PC.$\r$\n$\r$\nSetup installs Voice Studio for your Windows account. Open the app to choose your speech engine and start the model download when you are ready.$\r$\n$\r$\nAllow 35 GB of free space for setup and recordings."
!insertmacro MUI_PAGE_WELCOME
!define MUI_DIRECTORYPAGE_TEXT_TOP "Choose an empty local folder you can write to. To update a previous installation, choose its existing folder. Your voice library, settings and downloaded models stay in place."
!define MUI_PAGE_CUSTOMFUNCTION_LEAVE DirectoryCheck
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!define MUI_FINISHPAGE_TEXT "Voice Studio is installed. Open it to review the download size and choose when to get the speech files. You can pause and resume the download."
!define MUI_FINISHPAGE_RUN "$INSTDIR\Voice Studio.exe"
!define MUI_FINISHPAGE_RUN_TEXT "Open Voice Studio"
!define MUI_FINISHPAGE_SHOWREADME
!define MUI_FINISHPAGE_SHOWREADME_FUNCTION DesktopLink
!define MUI_FINISHPAGE_SHOWREADME_TEXT "Create a desktop shortcut"
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED
!insertmacro MUI_PAGE_FINISH
!define MUI_UNCONFIRMPAGE_TEXT_TOP "Uninstall Voice Studio from the folder below? Setup will keep your voice library, settings, downloads and models in this folder. You can reinstall here later."
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "English"

Var Portable
Var Previous

!macro CheckClosed
  IfFileExists "$INSTDIR\.venv\Scripts\pythonw.exe" 0 +5
  ClearErrors
  FileOpen $1 "$INSTDIR\.venv\Scripts\pythonw.exe" a
  IfErrors busy
  FileClose $1
  IfFileExists "$INSTDIR\App\tools\desktop\VoiceStudio.exe" 0 +5
  ClearErrors
  FileOpen $1 "$INSTDIR\App\tools\desktop\VoiceStudio.exe" a
  IfErrors busy
  FileClose $1
  Goto ok
  busy:
    MessageBox MB_ICONEXCLAMATION|MB_OK "Close Voice Studio and try again." /SD IDOK
    SetErrorLevel 3
    Abort
  ok:
!macroend

Function .onInit
  SetShellVarContext current
  ${IfNot} ${RunningX64}
  ${OrIfNot} ${AtLeastWin10}
    MessageBox MB_ICONSTOP|MB_OK "Voice Studio requires Windows 10 or 11 on a 64-bit PC." /SD IDOK
    Abort
  ${EndIf}
  SetRegView 64
  ReadRegDWORD $0 HKLM "SOFTWARE\Microsoft\NET Framework Setup\NDP\v4\Full" "Release"
  ${If} $0 < 528040
    MessageBox MB_ICONSTOP|MB_OK "Install Microsoft .NET Framework 4.8 or later, then run setup again." /SD IDOK
    Abort
  ${EndIf}
  StrCpy $Portable "0"
  ${GetParameters} $0
  ClearErrors
  ${GetOptions} "$0" "/PORTABLE" $1
  ${IfNot} ${Errors}
    StrCpy $Portable "1"
  ${EndIf}
  ReadRegStr $Previous HKCU "${KEY}" "InstallLocation"
  ${If} $Previous != ""
  ${AndIf} $Portable == "0"
  ${AndIf} ${FileExists} "$Previous\${IDENT}"
    StrCpy $INSTDIR "$Previous"
  ${EndIf}
FunctionEnd

Function DirectoryCheck
  ; FindFirst may return "." for an empty directory. Treat only real entries as occupied.
  ClearErrors
  FindFirst $1 $2 "$INSTDIR\*.*"
  IfErrors empty
  entries:
    StrCmp $2 "." next
    StrCmp $2 ".." next
    FindClose $1
    Goto occupied
  next:
    ClearErrors
    FindNext $1 $2
    IfErrors finished entries
  finished:
    FindClose $1
    Goto empty
  occupied:
  ReadINIStr $0 "$INSTDIR\${IDENT}" "Studio" "Id"
  ${If} $0 != "${APPID}"
    MessageBox MB_ICONEXCLAMATION|MB_OK "Choose an empty folder or a folder created by this installer. Keep source checkouts and personal folders separate." /SD IDOK
    SetErrorLevel 2
    Abort
  ${EndIf}
  empty:
  !insertmacro CheckClosed
FunctionEnd

Function Prerequisites
  ; The WebView2 per-machine entry lives in the 32-bit registry view.
  SetRegView 32
  ReadRegStr $0 HKLM "${CLIENT}" "pv"
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    ReadRegStr $0 HKCU "${CLIENT}" "pv"
  ${EndIf}
  SetRegView 64
  ${If} $0 == ""
  ${OrIf} $0 == "0.0.0.0"
    MessageBox MB_ICONQUESTION|MB_YESNO "Voice Studio needs Microsoft Edge WebView2 to display the app. Download and install this Microsoft component now?" /SD IDNO IDYES getWebview
    Abort
    getWebview:
    InitPluginsDir
    File /oname=$PLUGINSDIR\WebViewSetup.exe "${WEBVIEW}"
    DetailPrint "Setting up Microsoft Edge WebView2…"
    ExecWait '"$PLUGINSDIR\WebViewSetup.exe" /silent /install' $0
    ${If} $0 != 0
      MessageBox MB_ICONSTOP|MB_OK "WebView2 could not be installed. Install the Microsoft WebView2 Evergreen Runtime and retry." /SD IDOK
      Abort
    ${EndIf}
  ${EndIf}
  vc:
  ReadRegDWORD $0 HKLM "SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" "Installed"
  ; A stale registry entry alone does not guarantee that the x64 runtime is available.
  ${DisableX64FSRedirection}
  ${IfNot} ${FileExists} "$SYSDIR\vcruntime140.dll"
  ${OrIfNot} ${FileExists} "$SYSDIR\vcruntime140_1.dll"
    StrCpy $0 0
  ${EndIf}
  ${EnableX64FSRedirection}
  ${If} $0 != 1
    MessageBox MB_ICONQUESTION|MB_YESNO "Voice Studio needs the Microsoft Visual C++ Redistributable (x64). Open the Microsoft download in your browser? Run the downloaded setup, then return here." /SD IDNO IDYES getVC
    Abort
    getVC:
    ExecShell "open" "https://aka.ms/vc14/vc_redist.x64.exe"
    MessageBox MB_ICONINFORMATION|MB_RETRYCANCEL "After installing the Microsoft component, click Retry." /SD IDCANCEL IDRETRY vc
    Abort
  ${EndIf}
FunctionEnd

Function DesktopLink
  ${If} $Portable == "0"
    CreateShortcut "$DESKTOP\Voice Studio.lnk" "$INSTDIR\Voice Studio.exe"
    WriteINIStr "$INSTDIR\${IDENT}" "Studio" "Desktop" "1"
  ${EndIf}
FunctionEnd

Section
  Call DirectoryCheck
  Call Prerequisites
  SetOutPath "$INSTDIR"
  CreateDirectory "$INSTDIR\App"
  WriteINIStr "$INSTDIR\${IDENT}" "Studio" "Id" "${APPID}"
  WriteINIStr "$INSTDIR\${IDENT}" "Studio" "Portable" "$Portable"
  File /r "${PAYLOAD}\*"
  WriteUninstaller "$INSTDIR\Uninstall.exe"
  ${If} $Portable == "0"
    CreateDirectory "$SMPROGRAMS\Voice Studio"
    CreateShortcut "$SMPROGRAMS\Voice Studio\Voice Studio.lnk" "$INSTDIR\Voice Studio.exe"
    CreateShortcut "$SMPROGRAMS\Voice Studio\Voice Studio downloads.lnk" "$INSTDIR\Voice Studio.exe" "--manage-downloads"
    WriteRegStr HKCU "${KEY}" "DisplayName" "Voice Studio"
    WriteRegStr HKCU "${KEY}" "DisplayVersion" "${VERSION}"
    WriteRegStr HKCU "${KEY}" "DisplayIcon" "$INSTDIR\Voice Studio.exe"
    WriteRegStr HKCU "${KEY}" "InstallLocation" "$INSTDIR"
    WriteRegStr HKCU "${KEY}" "UninstallString" '$\"$INSTDIR\Uninstall.exe$\"'
    WriteRegStr HKCU "${KEY}" "QuietUninstallString" '$\"$INSTDIR\Uninstall.exe$\" /S'
    WriteRegDWORD HKCU "${KEY}" "NoModify" 1
    WriteRegDWORD HKCU "${KEY}" "NoRepair" 1
  ${EndIf}
  SetErrorLevel 0
SectionEnd

Section "Uninstall"
  SetShellVarContext current
  SetRegView 64
  ReadINIStr $0 "$INSTDIR\${IDENT}" "Studio" "Id"
  ${If} $0 != "${APPID}"
    Abort
  ${EndIf}
  !insertmacro CheckClosed
  ReadRegStr $0 HKCU "${KEY}" "InstallLocation"
  ${If} $0 == "$INSTDIR"
    DeleteRegKey HKCU "${KEY}"
    Delete "$SMPROGRAMS\Voice Studio\Voice Studio.lnk"
    Delete "$SMPROGRAMS\Voice Studio\Voice Studio downloads.lnk"
    RMDir "$SMPROGRAMS\Voice Studio"
    ReadINIStr $1 "$INSTDIR\${IDENT}" "Studio" "Desktop"
    ${If} $1 == 1
      Delete "$DESKTOP\Voice Studio.lnk"
    ${EndIf}
  ${EndIf}
  SetOutPath "$TEMP"
  !include "${REMOVE}"
  Delete "$INSTDIR\Uninstall.exe"
  ; Retain the ownership marker so this exact folder can be reinstalled without touching work.
  WriteINIStr "$INSTDIR\${IDENT}" "Studio" "Desktop" "0"
SectionEnd
