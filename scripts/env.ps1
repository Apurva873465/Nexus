# =====================================================================
# Nexus - Development Environment Setup (Phase 0)
# ---------------------------------------------------------------------
# Purpose:
#   Redirect large package caches to the D: drive so nothing heavy is
#   written to the C: drive (which has almost no free space on this PC).
#
# Usage (PowerShell):
#   . D:\YT_Shorts\Nexus\scripts\env.ps1
#   (dot-source it so the variables persist in the current session)
#
# The script is idempotent - it can be run as often as needed.
# =====================================================================

$NexusRoot = Split-Path -Parent $PSScriptRoot        # scripts\ -> project root
if (-not $env:NEXUS_ROOT) { $env:NEXUS_ROOT = $NexusRoot }

$CacheRoot = Join-Path $env:NEXUS_ROOT '.cache'

# Create cache folders
foreach ($c in @('pip', 'npm', 'cargo-target', 'hf', 'torch', 'pyc')) {
    $p = Join-Path $CacheRoot $c
    if (-not (Test-Path $p)) { New-Item -ItemType Directory -Force -Path $p | Out-Null }
}

# --- Python / pip ---
$env:PIP_CACHE_DIR       = Join-Path $CacheRoot 'pip'
$env:PYTHONPYCACHEPREFIX = Join-Path $CacheRoot 'pyc'

# --- Node / npm ---
$env:npm_config_cache = Join-Path $CacheRoot 'npm'

# --- Rust / Cargo (build artifacts) ---
$env:CARGO_TARGET_DIR = Join-Path $CacheRoot 'cargo-target'

# --- HuggingFace / Torch (used by later media/AI phases) ---
$env:HF_HOME    = Join-Path $CacheRoot 'hf'
$env:TORCH_HOME = Join-Path $CacheRoot 'torch'

# --- Ollama local models (keep model blobs on D:) ---
# NOTE: For an already-running Ollama service this must be set as a
# user/system environment variable and the service restarted, otherwise
# Ollama keeps using its default location on C:.
$env:OLLAMA_MODELS = Join-Path $env:NEXUS_ROOT 'models\ollama'
if (-not (Test-Path $env:OLLAMA_MODELS)) { New-Item -ItemType Directory -Force -Path $env:OLLAMA_MODELS | Out-Null }

Write-Host "[Nexus] Environment ready."
Write-Host ("         NEXUS_ROOT        = {0}" -f $env:NEXUS_ROOT)
Write-Host ("         Cache directory   = {0}" -f $CacheRoot)
Write-Host ("         CARGO_TARGET_DIR  = {0}" -f $env:CARGO_TARGET_DIR)
Write-Host ("         OLLAMA_MODELS     = {0}" -f $env:OLLAMA_MODELS)
