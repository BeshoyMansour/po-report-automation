' SAP GUI Scripting TEMPLATE - not tested against a live SAP system.
' It reuses the session you are already logged on to, so no password is ever stored.
' Needs scripting enabled by SAP Basis (server parameter sapgui/user_scripting) and on your PC.
Option Explicit
Dim sapGui, app, conn, session

On Error Resume Next
Set sapGui = GetObject("SAPGUI")
If Err.Number <> 0 Then
  WScript.Echo "SAP GUI is not running. Log on first."
  WScript.Quit 1
End If
On Error GoTo 0

Set app = sapGui.GetScriptingEngine
Set conn = app.Children(0)
Set session = conn.Children(0)

session.findById("wnd[0]/tbar[0]/okcd").text = "/nME2N"   ' purchase orders by PO number
session.findById("wnd[0]").sendVKey 0

' >>> Record your own selection, execute and export steps with
'     SAP GUI "Script Recording and Playback" and paste them here.
'     Screen IDs differ between systems, so they cannot be written in advance.
'     Then delete the two lines below.
WScript.Echo "Template only: recorded export steps are missing."
WScript.Quit 2
' <<<
