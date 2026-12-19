Option Explicit

Dim shell, fs, folder, pythonw, launcher, result, launchError
Set shell = CreateObject("WScript.Shell")
Set fs = CreateObject("Scripting.FileSystemObject")
folder = fs.GetParentFolderName(WScript.ScriptFullName)
pythonw = fs.BuildPath(folder, ".venv\Scripts\pythonw.exe")
If Not fs.FileExists(pythonw) Then pythonw = "C:\Python312\pythonw.exe"
If Not fs.FileExists(pythonw) Then pythonw = "pythonw.exe"
launcher = fs.BuildPath(folder, "launch_menu.pyw")

shell.CurrentDirectory = folder
On Error Resume Next
result = shell.Run(Chr(34) & pythonw & Chr(34) & " " & Chr(34) & launcher & Chr(34), 0, True)
launchError = Err.Number
On Error GoTo 0

If launchError <> 0 Then
    MsgBox "Windows could not start Python for the fishing menu.", vbCritical, "Fishing Tool"
ElseIf result <> 0 Then
    MsgBox "The fishing menu exited with code " & result & ".", vbCritical, "Fishing Tool"
End If
