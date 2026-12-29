# Creates the two shortcuts in this folder. Run it again if the folder or Python moves.
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$python = Join-Path (Split-Path (python -c "import sys; print(sys.executable)")) "pythonw.exe"
$shell = New-Object -ComObject WScript.Shell
foreach ($s in @(@("Skill Manager", ""), @("Skill Manager (practice copy)", " --practice"))) {
  $l = $shell.CreateShortcut((Join-Path $here "$($s[0]).lnk"))
  $l.TargetPath = $python; $l.Arguments = "`"$here\app.pyw`"$($s[1])"; $l.WorkingDirectory = $here; $l.IconLocation = "$here\web\app.ico"; $l.Save()
}
