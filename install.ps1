<#
.SYNOPSIS
  One-command installer for the Session Hygiene Suite on Windows (PowerShell).
.DESCRIPTION
  Installs Session Hygiene Suite skills or the Antigravity plugin bundle into standard
  platform locations, environment-variable override locations, or a custom -Dest path.

  Supported environment variable overrides:
    HERMES_HOME             Base dir for Hermes Agent (default: $env:USERPROFILE\.hermes -> skills\)
    ANTIGRAVITY_CONFIG_DIR  Base dir for Antigravity (default: $env:USERPROFILE\.gemini\config -> skills\ or plugins\session-hygiene)
    CODEX_HOME              Base dir for OpenAI Codex CLI (default: $env:USERPROFILE\.codex -> skills\)
    CLAUDE_CONFIG_DIR       Base dir for Claude Code (default: $env:USERPROFILE\.claude -> skills\)
.EXAMPLE
  .\install.ps1 -Target codex
  .\install.ps1 -Target claude-code
  .\install.ps1 -Target hermes -Skills session-hygiene,clear-writing
  .\install.ps1 -Target antigravity-plugin
  .\install.ps1 -Target hermes -Dest .\custom-skills -DryRun
#>

param(
  [string]$Target,

  [string[]]$Skills = @('all'),

  [string]$ProjectDir,

  [string]$Dest,

  [switch]$DryRun,

  [switch]$Help
)

$ErrorActionPreference = 'Stop'
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillsRoot = Join-Path $RepoRoot 'skills'
$AgSrc = Join-Path $RepoRoot 'packaging\antigravity'
$AllSkills = @('session-hygiene', 'clear-writing', 'clean-engineering')
$ValidTargets = @('claude-code', 'codex', 'hermes', 'antigravity', 'antigravity-plugin', 'project')

function Show-Usage {
  $usage = @"
Usage: .\install.ps1 -Target <platform> [-Skills <list|all>] [-ProjectDir <path>] [-Dest <path>] [-DryRun]

Targets:
  hermes              Install skill(s) to `$env:HERMES_HOME\skills (default: `$env:USERPROFILE\.hermes\skills)
  antigravity-plugin  Install full plugin bundle to `$env:ANTIGRAVITY_CONFIG_DIR\plugins\session-hygiene
  antigravity         Install standalone skill(s) to `$env:ANTIGRAVITY_CONFIG_DIR\skills
  codex               Install skill(s) to `$env:CODEX_HOME\skills (default: `$env:USERPROFILE\.codex\skills)
  claude-code         Install skill(s) to `$env:CLAUDE_CONFIG_DIR\skills (default: `$env:USERPROFILE\.claude\skills)
  project             Install skill(s) into <ProjectDir>\.agents\skills

Options:
  -Target <platform>      Target platform (required)
  -Skills <list|all>      Comma-separated skill names or 'all' (default: all)
                          Available: session-hygiene, clear-writing, clean-engineering
  -ProjectDir <path>      Existing project directory for -Target project (default: current directory)
  -Dest <path>            Override destination directory directly (parent directory must exist)
  -DryRun                 Print resolved destinations without creating or modifying files
  -Help                   Show this help message

Environment overrides:
  HERMES_HOME             Base directory for Hermes Agent (default: `$env:USERPROFILE\.hermes)
  ANTIGRAVITY_CONFIG_DIR  Base directory for Antigravity (default: `$env:USERPROFILE\.gemini\config)
  CODEX_HOME              Base directory for OpenAI Codex CLI (default: `$env:USERPROFILE\.codex)
  CLAUDE_CONFIG_DIR       Base directory for Claude Code (default: `$env:USERPROFILE\.claude)
"@
  Write-Host $usage
}

function Fail {
  param(
    [string]$Message,
    [int]$Code = 1,
    [switch]$WithUsage
  )
  [Console]::Error.WriteLine("Error: $Message")
  if ($WithUsage) {
    Show-Usage
  }
  exit $Code
}

function Remove-TrailingSeparators {
  param([string]$PathValue)
  if ([string]::IsNullOrEmpty($PathValue)) {
    return $PathValue
  }
  if ($PathValue -match '^[A-Za-z]:[\\/]+$') {
    return $PathValue.Substring(0, 2) + '\'
  }
  if ($PathValue -match '^[\\/]+$') {
    return $PathValue.Substring(0, 1)
  }
  return $PathValue.TrimEnd('\', '/')
}

function Resolve-BaseDir {
  param(
    [string]$EnvName,
    [string]$EnvValue,
    [string]$DefaultRelative
  )
  if ($null -ne $EnvValue -and $EnvValue.Length -gt 0) {
    if ([string]::IsNullOrWhiteSpace($EnvValue)) {
      Fail "$EnvName is set to whitespace; provide a valid directory path." 2
    }
    return Remove-TrailingSeparators $EnvValue
  }
  $userHome = if (-not [string]::IsNullOrWhiteSpace($env:USERPROFILE)) { $env:USERPROFILE } else { $env:HOME }
  if ([string]::IsNullOrWhiteSpace($userHome)) {
    Fail "Neither USERPROFILE nor HOME is set; set $EnvName or pass -Dest <path>." 1
  }
  return Remove-TrailingSeparators (Join-Path $userHome $DefaultRelative)
}

if ($Help) {
  Show-Usage
  exit 0
}

if ([string]::IsNullOrWhiteSpace($Target)) {
  Fail "Missing required -Target parameter. Valid targets: $($ValidTargets -join ', ')." 2 -WithUsage
}

if ($Target -notin $ValidTargets) {
  Fail "Unsupported target '$Target'. Valid targets: $($ValidTargets -join ', ')." 2 -WithUsage
}

if ($null -eq $Skills -or $Skills.Count -eq 0) {
  Fail "-Skills requires 'all' or a comma-separated list of skills (available: $($AllSkills -join ', '))." 2
}

if ($Skills.Count -eq 1 -and $Skills[0].Trim() -eq 'all') {
  $SelectedSkills = @($AllSkills)
} else {
  $SelectedSkills = @()
  foreach ($item in $Skills) {
    if ([string]::IsNullOrWhiteSpace($item)) {
      Fail "-Skills contains an empty skill name (available: $($AllSkills -join ', '))." 2
    }
    foreach ($part in ($item -split ',')) {
      $trimmed = $part.Trim()
      if ([string]::IsNullOrEmpty($trimmed)) {
        Fail "-Skills contains an empty skill name in '$item' (available: $($AllSkills -join ', '))." 2
      }
      if ($trimmed -cnotin $AllSkills -or -not (Test-Path -LiteralPath (Join-Path $SkillsRoot $trimmed) -PathType Container)) {
        Fail "Unknown skill '$trimmed'. Available: $($AllSkills -join ', ')." 2
      }
      if ($trimmed -cnotin $SelectedSkills) {
        $SelectedSkills += $trimmed
      }
    }
  }
}

if ($SelectedSkills.Count -eq 0) {
  Fail "No valid skills selected (available: $($AllSkills -join ', '))." 2
}

$ProjectDirExplicit = $PSBoundParameters.ContainsKey('ProjectDir')
$DestExplicit = $PSBoundParameters.ContainsKey('Dest')

if ($ProjectDirExplicit -or ($Target -eq 'project' -and -not $DestExplicit)) {
  if (-not $ProjectDirExplicit) {
    $ProjectDir = (Get-Location).Path
  }
  if ([string]::IsNullOrWhiteSpace($ProjectDir)) {
    Fail "-ProjectDir requires a non-empty directory path." 2
  }
  $ProjectDir = Remove-TrailingSeparators $ProjectDir
  if (-not (Test-Path -LiteralPath $ProjectDir)) {
    Fail "Project directory does not exist: $ProjectDir (create it first or pass an existing directory to -ProjectDir)." 1
  }
  if (-not (Test-Path -LiteralPath $ProjectDir -PathType Container)) {
    Fail "Project path is not a directory: $ProjectDir" 1
  }
}

$DestResolved = $null
if ($DestExplicit) {
  if ([string]::IsNullOrWhiteSpace($Dest)) {
    Fail "-Dest requires a non-empty directory path." 2
  }
  $DestResolved = Remove-TrailingSeparators $Dest
  if ($DestResolved -eq '\' -or $DestResolved -eq '/' -or $DestResolved -match '^[A-Za-z]:\\?$') {
    Fail "Refusing to install directly into filesystem root '$Dest'." 2
  }
  $DestParent = Split-Path -Parent $DestResolved
  if ([string]::IsNullOrEmpty($DestParent)) {
    $DestParent = (Get-Location).Path
  }
  if (-not (Test-Path -LiteralPath $DestParent -PathType Container)) {
    Fail "Parent directory for -Dest does not exist: $DestParent (create it first or pass a valid -Dest path)." 1
  }
  if ((Test-Path -LiteralPath $DestResolved) -and -not (Test-Path -LiteralPath $DestResolved -PathType Container)) {
    Fail "-Dest exists and is not a directory: $DestResolved" 1
  }
}

function Copy-CleanSkill {
  param([string]$SkillName, [string]$Destination)
  $Src = Join-Path $SkillsRoot $SkillName
  if ($DryRun) {
    Write-Host "[dry-run] Would install '$SkillName' into: $Destination"
    return
  }
  try {
    if (Test-Path -LiteralPath $Destination) {
      Remove-Item -LiteralPath $Destination -Recurse -Force
    }
    New-Item -ItemType Directory -Force -Path $Destination | Out-Null
    Copy-Item -LiteralPath (Join-Path $Src 'SKILL.md') -Destination (Join-Path $Destination 'SKILL.md')
    $RefDir = Join-Path $Src 'references'
    if (Test-Path -LiteralPath $RefDir -PathType Container) {
      Copy-Item -LiteralPath $RefDir -Destination (Join-Path $Destination 'references') -Recurse
    }
    $ScriptsDir = Join-Path $Src 'scripts'
    if (Test-Path -LiteralPath $ScriptsDir -PathType Container) {
      $DestScripts = Join-Path $Destination 'scripts'
      New-Item -ItemType Directory -Force -Path $DestScripts | Out-Null
      Get-ChildItem -LiteralPath $ScriptsDir -Filter '*.py' | ForEach-Object {
        Copy-Item -LiteralPath $_.FullName -Destination (Join-Path $DestScripts $_.Name)
      }
    }
  } catch {
    Fail "Failed to install '$SkillName' into '$Destination': $($_.Exception.Message)" 1
  }
}

function Install-IntoRoot {
  param([string]$RootDir, [string]$Label)
  if ((Test-Path -LiteralPath $RootDir) -and -not (Test-Path -LiteralPath $RootDir -PathType Container)) {
    Fail "$Label skills path exists and is not a directory: $RootDir" 1
  }
  if (-not $DryRun) {
    try {
      New-Item -ItemType Directory -Force -Path $RootDir | Out-Null
    } catch {
      Fail "Cannot create $Label skills directory '$RootDir': $($_.Exception.Message)" 1
    }
  }
  foreach ($skill in $SelectedSkills) {
    $SkillDest = Join-Path $RootDir $skill
    Copy-CleanSkill -SkillName $skill -Destination $SkillDest
    if (-not $DryRun) {
      Write-Host "Installed '$skill' for $Label at: $SkillDest"
    }
  }
}

switch ($Target) {
  'claude-code' {
    $RootDir = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path (Resolve-BaseDir 'CLAUDE_CONFIG_DIR' $env:CLAUDE_CONFIG_DIR '.claude') 'skills'
    }
    Install-IntoRoot -RootDir $RootDir -Label 'Claude Code'
  }
  'codex' {
    $RootDir = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path (Resolve-BaseDir 'CODEX_HOME' $env:CODEX_HOME '.codex') 'skills'
    }
    Install-IntoRoot -RootDir $RootDir -Label 'Codex CLI'
  }
  'hermes' {
    $RootDir = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path (Resolve-BaseDir 'HERMES_HOME' $env:HERMES_HOME '.hermes') 'skills'
    }
    Install-IntoRoot -RootDir $RootDir -Label 'Hermes Agent'
  }
  'antigravity' {
    $RootDir = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path (Resolve-BaseDir 'ANTIGRAVITY_CONFIG_DIR' $env:ANTIGRAVITY_CONFIG_DIR '.gemini\config') 'skills'
    }
    Install-IntoRoot -RootDir $RootDir -Label 'Antigravity'
  }
  'antigravity-plugin' {
    $PluginDest = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path (Resolve-BaseDir 'ANTIGRAVITY_CONFIG_DIR' $env:ANTIGRAVITY_CONFIG_DIR '.gemini\config') 'plugins\session-hygiene'
    }
    if ((Test-Path -LiteralPath $PluginDest) -and -not (Test-Path -LiteralPath $PluginDest -PathType Container)) {
      Fail "Antigravity plugin path exists and is not a directory: $PluginDest" 1
    }
    if ($DryRun) {
      Write-Host "[dry-run] Would install Antigravity plugin ($($SelectedSkills -join ', ')) into: $PluginDest"
      foreach ($skill in $SelectedSkills) {
        Write-Host "[dry-run]   - skill '$skill' -> $(Join-Path $PluginDest "skills\$skill")"
      }
    } else {
      try {
        New-Item -ItemType Directory -Force -Path $PluginDest | Out-Null
        foreach ($entry in @('skills', 'assets', 'plugin.json', 'README.md')) {
          $entryPath = Join-Path $PluginDest $entry
          if (Test-Path -LiteralPath $entryPath) {
            Remove-Item -LiteralPath $entryPath -Recurse -Force
          }
        }
        New-Item -ItemType Directory -Force -Path (Join-Path $PluginDest 'skills') | Out-Null
        Copy-Item -LiteralPath (Join-Path $AgSrc 'plugin.json') -Destination (Join-Path $PluginDest 'plugin.json')
        Copy-Item -LiteralPath (Join-Path $AgSrc 'assets') -Destination (Join-Path $PluginDest 'assets') -Recurse
        Copy-Item -LiteralPath (Join-Path $RepoRoot 'README.md') -Destination (Join-Path $PluginDest 'README.md')
      } catch {
        Fail "Failed to prepare Antigravity plugin directory '$PluginDest': $($_.Exception.Message)" 1
      }
      foreach ($skill in $SelectedSkills) {
        Copy-CleanSkill -SkillName $skill -Destination (Join-Path $PluginDest "skills\$skill")
      }
      Write-Host "Installed Session Hygiene Antigravity plugin ($($SelectedSkills -join ', ')) at: $PluginDest"
    }
  }
  'project' {
    $RootDir = if ($DestExplicit) {
      $DestResolved
    } else {
      Join-Path $ProjectDir '.agents\skills'
    }
    Install-IntoRoot -RootDir $RootDir -Label 'project'
  }
}
