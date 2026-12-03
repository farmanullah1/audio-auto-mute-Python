; Audio Auto-Mute Guardian - NSIS Installer Script
; Compile with: makensis AudioAutoMute.nsi

!include "MUI2.nsh"
!include "FileFunc.nsh"
!include "x64.nsh"
!include "LogicLib.nsh"
!include "WinCore.nsh"

;==============================================================================
; Metadata & Configuration
;==============================================================================
!define PRODUCT_NAME "Audio Auto-Mute Guardian"
!define PRODUCT_VERSION "1.0.0"
!define PRODUCT_PUBLISHER "Audio Guardian Contributors"
!define PRODUCT_WEB_SITE "https://github.com/farmanullah1/audio-auto-mute-Python"
!define PRODUCT_DIR_REGKEY "Software\AudioAutoMute"
!define PRODUCT_UNINST_KEY "Software\Microsoft\Windows\CurrentVersion\Uninstall\AudioAutoMute"
!define PRODUCT_UNINST_ROOT_KEY "HKLM"

Name "${PRODUCT_NAME}"
OutFile "AudioAutoMute_Setup_v${PRODUCT_VERSION}.exe"
InstallDir "$PROGRAMFILES64\Audio Guardian Python"
InstallDirRegKey ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_DIR_REGKEY}" "Install_Dir"

; Request admin rights for Program Files installation
RequestExecutionLevel admin

;==============================================================================
; UI Settings
;==============================================================================
!define MUI_ICON "assets\icon.ico"
!define MUI_UNICON "assets\icon.ico"
!define MUI_WELCOMEPAGE_TITLE "Welcome to the ${PRODUCT_NAME} Setup Wizard"
!define MUI_WELCOMEPAGE_TEXT "This wizard will guide you through the installation of ${PRODUCT_NAME}.\n\nClick Next to continue."
!define MUI_FINISHPAGE_TITLE "Setup Completed"
!define MUI_FINISHPAGE_TEXT "Click Finish to close this wizard."
!define MUI_FINISHPAGE_RUN_NOTCHECKED
!define MUI_FINISHPAGE_SHOWREADME_NOTCHECKED

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH

!define MUI_UNWELCOMEPAGE_TITLE "Uninstall ${PRODUCT_NAME}"
!define MUI_UNWELCOMEPAGE_TEXT "This wizard will guide you through the uninstallation of ${PRODUCT_NAME}.\n\nClick Next to continue."
!define MUI_UNFINISHPAGE_TITLE "Uninstall Completed"
!define MUI_UNFINISHPAGE_TEXT "${PRODUCT_NAME} has been successfully removed from your computer.\n\nClick Finish to close this wizard."
!insertmacro MUI_UNPAGE_WELCOME
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_UNPAGE_FINISH

!insertmacro MUI_LANGUAGE "English"

;==============================================================================
; Variables
;==============================================================================
Var StartupShortcutCreated
Var StartupFolder

;==============================================================================
; Sections
;==============================================================================

Section "Main Application" SEC_MAIN
    SectionIn RO
    
    ; Set output path
    SetOutPath "$INSTDIR"
    
    ; Install application files (files are relative to this .nsi script location)
    File "..\dist\AudioAutoMute.exe"
    File "..\README.md"
    File "..\LICENSE"
    
    ; Create uninstaller
    WriteUninstaller "$INSTDIR\uninstall.exe"
    
    ; Registry for uninstaller
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "DisplayName" "${PRODUCT_NAME}"
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "UninstallString" "$INSTDIR\uninstall.exe"
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "DisplayVersion" "${PRODUCT_VERSION}"
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "Publisher" "${PRODUCT_PUBLISHER}"
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "URLInfoAbout" "${PRODUCT_WEB_SITE}"
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "InstallLocation" "$INSTDIR"
    WriteRegDWORD ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "NoModify" 1
    WriteRegDWORD ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "NoRepair" 1
    
    ; Install directory for future upgrades
    WriteRegStr ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_DIR_REGKEY}" "Install_Dir" "$INSTDIR"
    
    ; Desktop shortcut
    CreateShortCut "$DESKTOP\${PRODUCT_NAME}.lnk" "$INSTDIR\AudioAutoMute.exe" "" "$INSTDIR\AudioAutoMute.exe" 0
    
    ; Start Menu shortcuts
    CreateDirectory "$SMPROGRAMS\${PRODUCT_NAME}"
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk" "$INSTDIR\AudioAutoMute.exe" "" "$INSTDIR\AudioAutoMute.exe" 0
    CreateShortCut "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk" "$INSTDIR\uninstall.exe" "" "$INSTDIR\uninstall.exe" 0
    
    ; Startup folder shortcut (auto-start on login)
    ; Use the current user's Startup folder (%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup)
    ${If} $StartupShortcutCreated == ""
        StrCpy $StartupFolder "$APPDATA\Microsoft\Windows\Start Menu\Programs\Startup"
        CreateShortCut "$StartupFolder\${PRODUCT_NAME}.lnk" "$INSTDIR\AudioAutoMute.exe" "" "$INSTDIR\AudioAutoMute.exe" 0
        StrCpy $StartupShortcutCreated "1"
    ${EndIf}
    
    ; Set permissions for current user on install directory
    ; (allows non-admin users to run the app and write logs)
    ExecWait 'icacls "$INSTDIR" /grant "Users:(OI)(CI)RX" /T'
    
SectionEnd

;==============================================================================
; Uninstall Section
;==============================================================================

Section "Uninstall"
    ; Remove application files
    Delete "$INSTDIR\AudioAutoMute.exe"
    Delete "$INSTDIR\README.md"
    Delete "$INSTDIR\LICENSE"
    Delete "$INSTDIR\uninstall.exe"
    
    ; Remove shortcuts
    Delete "$DESKTOP\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\${PRODUCT_NAME}.lnk"
    Delete "$SMPROGRAMS\${PRODUCT_NAME}\Uninstall.lnk"
    
    ; Remove startup shortcut
    StrCpy $StartupFolder "$APPDATA\Microsoft\Windows\Start Menu\Programs\Startup"
    Delete "$StartupFolder\${PRODUCT_NAME}.lnk"
    
    ; Remove Start Menu folder
    RMDir "$SMPROGRAMS\${PRODUCT_NAME}"
    
    ; Registry cleanup
    DeleteRegKey ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}"
    DeleteRegKey ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_DIR_REGKEY}"
    
    ; Remove install directory if empty
    RMDir "$INSTDIR"
    
SectionEnd

;==============================================================================
; Functions
;==============================================================================

Function .onInit
    ; Check if already installed
    ReadRegStr $0 ${PRODUCT_UNINST_ROOT_KEY} "${PRODUCT_UNINST_KEY}" "UninstallString"
    ${If} $0 != ""
        MessageBox MB_YESNO|MB_ICONQUESTION \
            "${PRODUCT_NAME} is already installed.$\n$\nDo you want to uninstall the existing version first?" \
            IDYES UninstallExisting
            Abort
    ${EndIf}
    
    UninstallExisting:
    ClearErrors
    ExecWait '"$0" /S'
    ${If} ${Errors}
        MessageBox MB_OK|MB_ICONSTOP "Failed to uninstall existing version. Please uninstall manually first."
        Abort
    ${EndIf}
FunctionEnd

Function un.onInit
    ; Confirm uninstall
    MessageBox MB_YESNO|MB_ICONQUESTION \
        "Are you sure you want to uninstall ${PRODUCT_NAME}?" \
        IDYES Proceed
        Abort
    Proceed:
FunctionEnd

Function un.onUninstSuccess
    ; Hide success message (handled by MUI)
    HideWindow
FunctionEnd

;==============================================================================
; End
;==============================================================================