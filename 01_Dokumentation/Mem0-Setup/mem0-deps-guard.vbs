' mem0-deps-guard.vbs - startet den mem0-Deps-Guard ohne sichtbares Fenster.
'
' Wird vom Mem0-Watchdog aufgerufen, sobald Hermes startet (einmal je
' Hermes-Start). Geprueft werden: laeuft die Datenbank (Postgres-Service),
' sind psycopg/psycopg_pool/psycopg2 in der aktiven Plugin-Env vorhanden,
' stimmt die Deklaration des mem0-Plugins.
'
' Warum ueber wscript: Ein direkt gestartetes "powershell.exe -WindowStyle
' Hidden" ERZEUGT das Konsolenfenner zuerst sichtbar und blendet es erst
' danach aus -> kurzer Aufblitzer. Der wscript-Wrapper erzeugt das Kind-
' fenster von Anfang an ohne Fenster (Style 0). Gleiches Muster wie der
' Mem0-Watchdog selbst (watchdog-start.vbs).

Option Explicit
Dim fso, sh, scriptDir, cmd
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

' Pfad relativ zu diesem Skript -> keine absoluten Person-Pfade noetig.
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)

cmd = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File """ & scriptDir & "\post-update-fix.ps1"" -Action guard"

' 0 = kein Fenster, True = auf das Ende warten
sh.Run cmd, 0, True
