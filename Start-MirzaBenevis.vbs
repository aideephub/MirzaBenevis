' Launch MirzaBenevis on Windows without opening a console window.
Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")
baseDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = baseDir & "\.venv\Scripts\pythonw.exe"
mainPy = baseDir & "\main.py"
If fso.FileExists(pythonw) Then
    shell.CurrentDirectory = baseDir
    shell.Run Chr(34) & pythonw & Chr(34) & " " & Chr(34) & mainPy & Chr(34), 0, False
Else
    shell.CurrentDirectory = baseDir
    shell.Run "pythonw " & Chr(34) & mainPy & Chr(34), 0, False
End If
