' Mem0 Watchdog - Watchdog-Start ausserhalb der interaktiven Electron-Sitzung.
' Muster 1:1 wie Hermes_Gateway.vbs (das funktioniert).
'
' Warum der Wrapper noetig ist: Ein direkt per powershell gestarteter
' Watchdog ist ein Kind der aufrufenden Shell bzw. der interaktiven
' Sitzung und wird beim Beenden von Hermes mit abgeschossen — bevor er
' "Hermes AUS" sehen kann. Genau das war der Fehler am 23.10.2026, 14:34
' (Log endete bei Check #40, kein #41). wscript.exe //B laeuft als
' Dienst-Prozess und beendet Electron nichts.
'
' 0 = fensterlos, False = nicht auf Beendigung warten.

Option Explicit
Dim sh, fso, scriptDir
Set sh = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
' Pfad relativ zu diesem Skript - kein Person-Pfad im Repo.
scriptDir = fso.GetParentFolderName(WScript.ScriptFullName)
sh.CurrentDirectory = scriptDir
sh.Run "powershell.exe -ExecutionPolicy Bypass -WindowStyle Hidden -File """ & scriptDir & "\watchdog-llama-server.ps1""", 0, False