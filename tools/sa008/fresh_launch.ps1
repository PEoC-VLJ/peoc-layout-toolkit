# SA-008 Test H: launch KLayout in a fresh process with an EMPTY, isolated KLayout home and the extractor macro folder
# of this repository. The user's own KLayout configuration (%USERPROFILE%\KLayout) is neither read nor written.
#   powershell -ExecutionPolicy Bypass -File tools\sa008\fresh_launch.ps1 [-Interactive]
param([switch]$Interactive)
$repo = (Resolve-Path "$PSScriptRoot\..\..").Path
$klayout = "$env:APPDATA\KLayout\klayout_app.exe"
$home_ = Join-Path $env:TEMP ("peoc_fresh_home_" + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Force $home_ | Out-Null
$env:KLAYOUT_HOME = $home_
$env:PEOC_REPO = $repo
# documented installation: one macro file in <KLayout home>\pymacros + PEOC_REPO pointing to this repository
New-Item -ItemType Directory -Force (Join-Path $home_ 'pymacros') | Out-Null
Copy-Item "$repo\resources\PEoC_Probe_Resistance.lym" (Join-Path $home_ 'pymacros\PEoC_Probe_Resistance.lym')
$args_ = @('-e')
if (-not $Interactive) {
  # the check runs as a second autorun macro, 4 s after normal start-up (as in a user session; no -rm start-up script)
  $chk = ($repo + '\tools\sa008\fresh_launch_check.py').Replace('\', '/')
  $lym = @"
<?xml version="1.0" encoding="utf-8"?>
<klayout-macro><description>SA-008 fresh launch check</description><category>pymacros</category><autorun>true</autorun>
<autorun-early>false</autorun-early><priority>10</priority><show-in-menu>false</show-in-menu><interpreter>python</interpreter>
<text>import pya
_peoc_chk_timer = pya.QTimer()
_peoc_chk_timer.setSingleShot(True)
_peoc_chk_timer.timeout = lambda: exec(open(r'$chk', encoding='utf8').read(), {'__name__': '__peoc_check__'})
_peoc_chk_timer.start(4000)
</text></klayout-macro>
"@
  Set-Content -Path (Join-Path $home_ 'pymacros\zz_fresh_launch_check.lym') -Value $lym -Encoding UTF8
}
$p = Start-Process -FilePath $klayout -ArgumentList $args_ -WorkingDirectory $repo -PassThru
if (-not $Interactive) {
  $rec = "$repo\docs\SA-008\evidence\test_h_fresh_launch.json"; $t0 = Get-Date
  while (((Get-Date) - $t0).TotalSeconds -lt 180 -and -not ((Test-Path $rec) -and (Get-Item $rec).LastWriteTime -gt $t0)) { Start-Sleep -Milliseconds 500 }
  Start-Sleep -Seconds 2
  if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }      # test instance only (isolated home)
  "record written: $((Test-Path $rec) -and (Get-Item $rec).LastWriteTime -gt $t0); isolated home $home_"
} else { "KLayout started with isolated home $home_" }
