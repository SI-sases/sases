"""Window and accessibility scene graph.

Uses Windows UI Automation through PowerShell so no extra Python package is
required.  Pixels/OCR can be added as another provider without changing the
agent.
"""
from __future__ import annotations

import base64
import json
import subprocess
from dataclasses import dataclass, field


@dataclass
class Element:
    eid: str
    role: str
    name: str
    bbox: tuple[int, int, int, int]
    value: str = ""
    enabled: bool = True
    focused: bool = False
    offscreen: bool = False
    automation_id: str = ""

    @property
    def center(self) -> tuple[int, int]:
        x, y, w, h = self.bbox
        return x + w // 2, y + h // 2


@dataclass
class Scene:
    window: str
    bbox: tuple[int, int, int, int]
    elements: list[Element] = field(default_factory=list)

    def editable(self) -> list[Element]:
        return [e for e in self.elements if e.role == "edit" and not e.offscreen]


_SCRIPT = r'''
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$root = [System.Windows.Automation.AutomationElement]::RootElement
$desc = [System.Windows.Automation.TreeScope]::Descendants
$children = [System.Windows.Automation.TreeScope]::Children
$target = '__TITLE__'
$windows = $root.FindAll($children, [System.Windows.Automation.Condition]::TrueCondition)
$win = $null
foreach ($w in $windows) {
  if ($w.Current.Name -and $w.Current.Name.ToLower().Contains($target.ToLower())) { $win = $w; break }
}
if ($null -eq $win) { Write-Output '{"error":"window_not_found"}'; exit 2 }
$r = $win.Current.BoundingRectangle
$items = @()
$all = $win.FindAll($desc, [System.Windows.Automation.Condition]::TrueCondition)
$i = 0
foreach ($e in $all) {
  try {
    $c = $e.Current
    $type = $c.ControlType.ProgrammaticName -replace '^ControlType\.', ''
    if ($type -notin @('Edit','Button','ComboBox','Document','Text','MenuItem','ListItem','Hyperlink','CheckBox','RadioButton')) { continue }
    $b = $c.BoundingRectangle
    if ($b.Width -le 0 -or $b.Height -le 0) { continue }
    $value = ''
    $vp = $null
    if ($e.TryGetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern, [ref]$vp)) { $value = [string]$vp.Current.Value }
    $items += [pscustomobject]@{
      eid = "e$i"; role = $type.ToLower(); name = [string]$c.Name; value = $value;
      x = [int]$b.X; y = [int]$b.Y; w = [int]$b.Width; h = [int]$b.Height;
      enabled = [bool]$c.IsEnabled; focused = [bool]$c.HasKeyboardFocus;
      offscreen = [bool]$c.IsOffscreen; automation_id = [string]$c.AutomationId
    }
    $i++
  } catch { }
}
$out = [pscustomobject]@{ window = [string]$win.Current.Name; x = [int]$r.X; y = [int]$r.Y; w = [int]$r.Width; h = [int]$r.Height; elements = $items }
$out | ConvertTo-Json -Depth 6 -Compress
'''


def observe(window_title: str, timeout: int = 20) -> Scene:
    script = _SCRIPT.replace("__TITLE__", window_title.replace("'", "''"))
    encoded = base64.b64encode(script.encode("utf-16le")).decode("ascii")
    proc = subprocess.run(
        ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-EncodedCommand", encoded],
        capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout,
    )
    raw = (proc.stdout or "").strip()
    if not raw:
        raise RuntimeError((proc.stderr or "empty scene").strip()[:300])
    data = json.loads(raw.splitlines()[-1])
    if data.get("error"):
        raise RuntimeError(data["error"])
    elements = [
        Element(str(item.get("eid")), str(item.get("role")), str(item.get("name") or ""),
                (int(item["x"]), int(item["y"]), int(item["w"]), int(item["h"])),
                str(item.get("value") or ""), bool(item.get("enabled")),
                bool(item.get("focused")), bool(item.get("offscreen")),
                str(item.get("automation_id") or ""))
        for item in (data.get("elements") or [])
    ]
    return Scene(str(data.get("window") or window_title),
                 (int(data["x"]), int(data["y"]), int(data["w"]), int(data["h"])), elements)
