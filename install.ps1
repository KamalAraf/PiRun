# Links skills/pi-run into Claude Code, GitHub Copilot and OpenCode.
# Directory junctions: no admin needed, and there is only one copy to edit.
$ErrorActionPreference = 'Stop'
$skill = Join-Path $PSScriptRoot 'skills\pi-run'
$targets = "$HOME\.claude\skills", "$HOME\.copilot\skills", "$HOME\.config\opencode\skills"
foreach ($dir in $targets) {
  $link = Join-Path $dir 'pi-run'
  New-Item -ItemType Directory -Force $dir | Out-Null
  if (Test-Path $link) {
    $item = Get-Item $link -Force
    if (-not $item.LinkType) { throw "$link is a real folder, not a link: move it away first" }
    $item.Delete()  # an old link: replace it
  }
  New-Item -ItemType Junction -Path $link -Target $skill | Out-Null
  "linked $link"
}
python -I "$skill\scripts\pi.py" selftest
