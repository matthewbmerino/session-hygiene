<#
.SYNOPSIS
  One-command installer for the Session Hygiene Suite on Windows (PowerShell).
.EXAMPLE
  .\install.ps1 -Target claude-code
  .\install.ps1 -Target hermes -Skills session-hygiene,clear-writing
  .\install.ps1 -Target antigravity-plugin
#>

param(
  [Parameter(Mandatory = $true)]
  [ValidateSet('claude-code', 'hermes', 'antigravity', 'antigravity-plugin', 'project')]
  [string]$Target,

  [string[]]$Skills = @('all'),

  [string]$ProjectDir = (Get-Location).Path,

  [switch]$DryRun
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillsRoot = Join-Path $RepoRoot 'skills'
$AgSrc = Join-Path $RepoRoot 'packaging\antigravity'
$AllSkills = @('session-hygiene', 'clear-writing', 'clean-engineering')

if ($Skills.Count -eq 1 -and $Skills[0] -eq 'all') {
  $SelectedSkills = $AllSkills
} else {
  $SelectedSkills = @()
  foreach ($item in $Skills) {
    foreach ($part in ($item -split ',')) {
      $trimmed = $part.Trim()
      if (-not $trimmed) { continue }
      if (-not (Test-Path (Join-Path $SkillsRoot $trimmed))) {
        throw "Unknown skill '$trimmed'. Available: $($AllSkills -join ', ')"
      }
      $SelectedSkills += $trimmed
    }
  }
}

function Copy-CleanSkill {
  param([string]$SkillName, [string]$Destination)
  $Src = Join-Path $SkillsRoot $SkillName
  if ($DryRun) {
    Write-Host "[dry-run] Would install '$SkillName' into: $Destination"
    return
  }
  if (Test-Path $Destination) {
    Remove-Item -Recurse -Force $Destination
  }
  New-Item -ItemType Directory -Force -Path $Destination | Out-Null
  Copy-Item (Join-Path $Src 'SKILL.md') (Join-Path $Destination 'SKILL.md')
  $RefDir = Join-Path $Src 'references'
  if (Test-Path $RefDir) {
    Copy-Item -Recurse $RefDir (Join-Path $Destination 'references')
  }
  $ScriptsDir = Join-Path $Src 'scripts'
  if (Test-Path $ScriptsDir) {
    $DestScripts = Join-Path $Destination 'scripts'
    New-Item -ItemType Directory -Force -Path $DestScripts | Out-Null
    Get-ChildItem -Path $ScriptsDir -Filter '*.py' | ForEach-Object {
      Copy-Item $_.FullName (Join-Path $DestScripts $_.Name)
    }
  }
}

function Install-IntoRoot {
  param([string]$RootDir, [string]$Label)
  foreach ($skill in $SelectedSkills) {
    $Dest = Join-Path $RootDir $skill
    Copy-CleanSkill -SkillName $skill -Destination $Dest
    if (-not $DryRun) {
      Write-Host "Installed '$skill' for $Label at: $Dest"
    }
  }
}

switch ($Target) {
  'claude-code' {
    Install-IntoRoot -RootDir (Join-Path $env:USERPROFILE '.claude\skills') -Label 'Claude Code'
  }
  'hermes' {
    Install-IntoRoot -RootDir (Join-Path $env:USERPROFILE '.hermes\skills') -Label 'Hermes Agent'
  }
  'antigravity' {
    Install-IntoRoot -RootDir (Join-Path $env:USERPROFILE '.gemini\config\skills') -Label 'Antigravity'
  }
  'antigravity-plugin' {
    $Dest = Join-Path $env:USERPROFILE '.gemini\config\plugins\session-hygiene'
    if ($DryRun) {
      Write-Host "[dry-run] Would install Antigravity plugin ($($SelectedSkills -join ', ')) into: $Dest"
    } else {
      if (Test-Path $Dest) { Remove-Item -Recurse -Force $Dest }
      New-Item -ItemType Directory -Force -Path (Join-Path $Dest 'skills') | Out-Null
      Copy-Item (Join-Path $AgSrc 'plugin.json') (Join-Path $Dest 'plugin.json')
      Copy-Item -Recurse (Join-Path $AgSrc 'assets') (Join-Path $Dest 'assets')
      Copy-Item (Join-Path $RepoRoot 'README.md') (Join-Path $Dest 'README.md')
      foreach ($skill in $SelectedSkills) {
        Copy-CleanSkill -SkillName $skill -Destination (Join-Path $Dest "skills\$skill")
      }
      Write-Host "Installed Session Hygiene Antigravity plugin ($($SelectedSkills -join ', ')) at: $Dest"
    }
  }
  'project' {
    Install-IntoRoot -RootDir (Join-Path $ProjectDir '.agents\skills') -Label 'project'
  }
}
