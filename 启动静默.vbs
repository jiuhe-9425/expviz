' ============================================================
'  Experimental Data Visualization Tool - silent launcher (Windows)
'
'  Same function as the .cmd launcher, but with NO console window.
'  The desktop shortcut points at pythonw.exe directly, so this
'  file is only needed as a fallback.
'
'  IMPORTANT: keep this file **pure ASCII**.
'  VBScript reads source files using the system ANSI code page;
'  UTF-8 literals get mis-decoded and can break the parser.
' ============================================================
Option Explicit

Dim fso, sh, base, pyw, launcher, pathDirs, d, f, i
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")

base = fso.GetParentFolderName(WScript.ScriptFullName)
launcher = fso.BuildPath(base, "launcher.py")

If Not fso.FileExists(launcher) Then
    MsgBox "Cannot find launcher.py:" & vbCrLf & launcher, vbExclamation, "Data Visualization Tool"
    WScript.Quit 1
End If

pyw = ""

' 1) Ask the official Python launcher where Python lives
On Error Resume Next
Dim pyOut
pyOut = sh.Exec("py -3 -c ""import sys;print(sys.executable)"" 2^>nul")
If Err.Number = 0 Then
    pyOut = Replace(pyOut, vbCr, "")
    pyOut = Replace(pyOut, vbLf, "")
    If Len(pyOut) > 0 Then
        If fso.FileExists(pyOut) Then
            pyw = fso.BuildPath(fso.GetParentFolderName(pyOut), "pythonw.exe")
        End If
    End If
End If
On Error GoTo 0

' 2) Otherwise scan PATH
If Len(pyw) = 0 Then
    pathDirs = Split(sh.Environment("PROCESS")("PATH"), ";")
    For i = 0 To UBound(pathDirs)
        d = Trim(pathDirs(i))
        If Len(d) > 0 And fso.FolderExists(d) Then
            f = fso.BuildPath(d, "pythonw.exe")
            If fso.FileExists(f) Then
                pyw = f
                Exit For
            End If
        End If
    Next
End If

If Len(pyw) = 0 Then
    pyw = "python.exe"
End If

' window style 0 = hidden
sh.Run """" & pyw & """ """ & launcher & """ --first-run", 0, False
