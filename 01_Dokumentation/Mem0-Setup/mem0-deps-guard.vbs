' mem0-deps-guard.vbs - startet den mem0-Deps-Guard ohne sichtbares Fenster.
'
' Warum: Ein Task, der direkt "powershell.exe -WindowStyle Hidden" startet, ERZEUGT
' das Konsolenfenner zuerst sichtbar und blendet es erst danach aus -> alle
' 5 Minuten ein kurzer Fenster-Aufblitzer. Der wscript.exe-Wrapper erzeugt das
' Kindfenster von Anfang an ohne Fenster (Style 0), der Task-Trigger sieht
' deshalb nichts.
'
' Gleiches Muster wie der Mem0-Watchdog (watchdog-start.vbs).

Option Explicit
Dim fso, sh, scriptDir, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

' Pfad relativ zu diesem Skript -> keine absoluten Person-Pfade noetig.
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & scriptDir & "\post-update-fix.ps1"" -Action guard"

' 0 = kein Fenster, True = auf das Ende warten (Task-Result = Exitcode des Skripts)
sh.Run cmd, 0, True
