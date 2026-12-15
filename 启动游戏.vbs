' 无窗口启动大肥鱼爱吃米饭（VBScript，双击运行不出现黑框）
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
here = fso.GetParentFolderName(WScript.ScriptFullName)
shell.Run "pythonw.exe """ & here & "\大肥鱼爱吃米饭.pyw""", 0, False
