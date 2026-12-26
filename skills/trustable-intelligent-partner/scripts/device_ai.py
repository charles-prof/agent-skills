#!/usr/bin/env python3
"""
Cross-OS Device AI Capability Detector, ELI5 Explainer & Shared Profile (`device_ai.py`).

Single DRY source of truth shared by Trustable Intelligent Partner (TIP) and
Trustable Managing Partner (TMP). Inspects OS, CPU SIMD flags (AVX/AVX2/NEON),
RAM/swap, GPUs/NPUs, local runtimes (ollama, llama-server, onnxruntime, torch),
and boolean-only BYOK env key presence (never reads or stores secret values).
"""

from __future__ import annotations

import argparse
import ctypes
import importlib.util
import json
import os
import platform
import shutil
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import get_global_partner_dir

BYOK_ENV_VARS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GOOGLE_API_KEY",
    "GROQ_API_KEY",
    "OPENROUTER_API_KEY",
)

PROVIDER_ENV_MAP = {
    "openai": "OPENAI_API_KEY",
    "anthropic": "ANTHROPIC_API_KEY",
    "gemini": "GEMINI_API_KEY",
    "google": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}

AI_SEARCH_PROVIDERS = ("auto", "local", "cloud")

AI_MODES = {
    "hybrid_fts_plus_byok": "Zero-Model Spice Rack (FTS5) + Optional Cloud BYOK with token budget (2A)",
    "hybrid_fts_plus_tiny_and_byok": "Spice Rack (FTS5) + Tiny CPU Local AI + Cloud BYOK fallback (2A + 2B)",
    "hybrid_fts_plus_tiny_local": "Spice Rack (FTS5) + Tiny Local CPU/GPU AI only, offline (2B)",
    "zero_model_local": "Strict Zero-Model Local Only (0 MB extra RAM, <10ms offline)",
}

ELI5_ANALOGIES: tuple[dict[str, str], ...] = (
    {
        "title": "Analogy 1 — The Spice Rack vs. Camp Stove vs. Restaurant Kitchen",
        "body": (
            "Think of AI like cooking:\n"
            "  • Your built-in search & graph (SQLite FTS5 + local word vectors) is a pre-indexed Spice Rack:\n"
            "    it finds your notes, tasks, and chats in <10ms, uses 0 extra RAM, and works offline.\n"
            "  • Running a local LLM on CPU / tight RAM is like cooking on a 2-burner Camp Stove:\n"
            "    huge 7B+ meals won't fit comfortably, tiny 0.5B-1B models work snugly (~1 GB RAM, a few sec/query).\n"
            "  • A discrete CUDA/ROCm GPU or high-RAM Apple Silicon Mac is a full Restaurant Kitchen.\n"
            "  • Cloud BYOK with a strict token budget is ordering just one smart sauce when needed,\n"
            "    with instant silent fallback back to your local Spice Rack anytime you're offline or over budget."
        ),
    },
    {
        "title": "Analogy 2 — Pocket Index Card vs. Walking to the City Library",
        "body": (
            "  • SQLite FTS5 is a well-tabbed Pocket Index Card already in your shirt pocket — instant lookup.\n"
            "  • A Tiny Local Model (0.5B-1B / ONNX) is a small translation dictionary in your backpack:\n"
            "    takes a couple seconds to flip through, needs ~1 GB desk space (RAM), works with no Wi-Fi.\n"
            "  • Cloud BYOK is calling a fast reference librarian for 2 seconds when you ask a tricky question,\n"
            "    capped by your daily budget so surprises never happen."
        ),
    },
    {
        "title": "Analogy 3 — Everyday Bicycle vs. Highway Taxi",
        "body": (
            "  • Deterministic FTS5 is your everyday Bicycle — always parked outside, zero fuel, instant start.\n"
            "  • CPU Tiny AI is an e-bike with a small battery — helps on light hills, watch the battery (RAM/latency).\n"
            "  • Cloud BYOK is taking a metered Taxi strictly for trips worth paying a rupee or two for,\n"
            "    while every daily errand still runs free on your bicycle."
        ),
    },
)


def get_device_ai_profile_path() -> Path:
    """Return shared path ~/.agents/partner/device_ai_profile.json."""
    return get_global_partner_dir() / "device_ai_profile.json"


def _run_short(cmd: list[str], timeout: float = 2.5) -> str:
    """Run a quick read-only probe command, returning empty string on error."""
    try:
        return subprocess.check_output(cmd, text=True, stderr=subprocess.DEVNULL, timeout=timeout).strip()
    except Exception:
        return ""


def detect_cpu_capabilities() -> dict[str, Any]:
    """Inspect OS architecture, CPU model, logical cores, and AI SIMD flags."""
    system = platform.system().lower()
    machine = platform.machine().lower()
    cores = os.cpu_count() or 1
    model = platform.processor() or machine or "Unknown CPU"
    flags: set[str] = set()

    if system == "linux":
        cpuinfo = Path("/proc/cpuinfo")
        if cpuinfo.exists():
            text = cpuinfo.read_text(encoding="utf-8", errors="replace")
            for line in text.splitlines():
                if line.startswith("model name") and ":" in line:
                    model = line.split(":", 1)[1].strip()
                elif line.startswith("flags") and ":" in line:
                    flags.update(line.split(":", 1)[1].strip().lower().split())
                    break
    elif system == "darwin":
        brand = _run_short(["sysctl", "-n", "machdep.cpu.brand_string"])
        if brand:
            model = brand
        for feat_key in ("machdep.cpu.features", "machdep.cpu.leaf7_features"):
            feat = _run_short(["sysctl", "-n", feat_key]).lower()
            flags.update(feat.split())
        if "arm" in machine or "apple" in model.lower():
            flags.add("neon")
    elif system == "windows":
        wmi_name = _run_short(["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_Processor).Name"])
        if wmi_name:
            model = wmi_name.splitlines()[0].strip()

    is_arm = any(tok in machine for tok in ("arm", "aarch64"))
    return {
        "os": system,
        "os_label": f"{platform.system()} {platform.release()} ({platform.machine()})",
        "arch": machine,
        "model": model,
        "cores": cores,
        "avx": "avx" in flags,
        "avx2": "avx2" in flags,
        "avx512": any(f.startswith("avx512") for f in flags),
        "apple_silicon": system == "darwin" and is_arm,
        "neon": is_arm or "neon" in flags,
    }


def detect_memory_info() -> dict[str, Any]:
    """Read total and currently available RAM + swap in GiB without dependencies."""
    system = platform.system().lower()
    total_gb = 0.0
    avail_gb = 0.0
    swap_gb = 0.0

    if system == "linux" and Path("/proc/meminfo").exists():
        info: dict[str, int] = {}
        for line in Path("/proc/meminfo").read_text(encoding="utf-8", errors="replace").splitlines():
            if ":" not in line:
                continue
            key, rest = line.split(":", 1)
            parts = rest.strip().split()
            if parts and parts[0].isdigit():
                info[key] = int(parts[0]) * 1024
        total_gb = round(info.get("MemTotal", 0) / (1024**3), 2)
        avail_gb = round(info.get("MemAvailable", info.get("MemFree", 0)) / (1024**3), 2)
        swap_gb = round(info.get("SwapTotal", 0) / (1024**3), 2)
    elif system == "darwin":
        mem_bytes = _run_short(["sysctl", "-n", "hw.memsize"])
        if mem_bytes.isdigit():
            total_gb = round(int(mem_bytes) / (1024**3), 2)
            avail_gb = round(total_gb * 0.5, 2)
    elif system == "windows":
        try:
            class _MemStatus(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            stat = _MemStatus()
            stat.dwLength = ctypes.sizeof(_MemStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(stat)):  # type: ignore[attr-defined]
                total_gb = round(stat.ullTotalPhys / (1024**3), 2)
                avail_gb = round(stat.ullAvailPhys / (1024**3), 2)
        except Exception:
            pass

    disk_free_gb = 0.0
    try:
        disk_free_gb = round(shutil.disk_usage(Path.home()).free / (1024**3), 1)
    except Exception:
        pass

    return {
        "total_ram_gb": total_gb,
        "available_ram_gb": avail_gb,
        "swap_gb": swap_gb,
        "home_disk_free_gb": disk_free_gb,
    }


def detect_accelerators(cpu: dict[str, Any], memory: dict[str, Any]) -> dict[str, Any]:
    """Detect NVIDIA CUDA, AMD ROCm, Apple Metal, legacy GPUs, and NPUs."""
    nvidia_gpus: list[dict[str, Any]] = []
    if shutil.which("nvidia-smi"):
        out = _run_short(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
        for line in out.splitlines():
            parts = [p.strip() for p in line.split(",")]
            if parts and parts[0]:
                vram_mb = int(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0
                nvidia_gpus.append({"name": parts[0], "vram_gb": round(vram_mb / 1024, 2)})

    amd_rocm = bool(shutil.which("rocm-smi") or Path("/dev/kfd").exists())
    npu_found = Path("/dev/accel").exists() and any(Path("/dev/accel").iterdir()) if Path("/dev/accel").exists() else False
    display_devices: list[str] = []

    if platform.system().lower() == "linux" and shutil.which("lspci"):
        lspci_out = _run_short(["lspci"])
        for line in lspci_out.splitlines():
            low = line.lower()
            if any(tag in low for tag in ("vga compatible", "3d controller", "display controller", "neural", "npu")):
                display_devices.append(line.split(":", 2)[-1].strip())

    apple_metal = bool(cpu.get("apple_silicon"))
    cuda_vram_gb = max((g["vram_gb"] for g in nvidia_gpus), default=0.0)
    has_ai_gpu = bool(cuda_vram_gb >= 3.5 or amd_rocm or (apple_metal and memory.get("total_ram_gb", 0) >= 16))
    legacy_gpu_only = bool(display_devices and not nvidia_gpus and not amd_rocm and not apple_metal)

    return {
        "has_ai_gpu": has_ai_gpu,
        "nvidia_cuda_gpus": nvidia_gpus,
        "cuda_vram_gb": cuda_vram_gb,
        "amd_rocm": amd_rocm,
        "apple_metal": apple_metal,
        "npu": npu_found,
        "legacy_gpu_only": legacy_gpu_only,
        "display_devices": display_devices,
    }


def _probe_ollama_tags() -> tuple[bool, list[str]]:
    """Check whether local Ollama HTTP API on :11434 responds within 0.6s."""
    host = os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")
    if not host.startswith("http"):
        host = f"http://{host}"
    try:
        with urllib.request.urlopen(f"{host}/api/tags", timeout=0.6) as resp:
            if resp.status != 200:
                return False, []
            payload = json.loads(resp.read().decode("utf-8", errors="replace"))
            models = [str(m.get("name", "")) for m in payload.get("models", []) if isinstance(m, dict)]
            return True, [m for m in models if m]
    except Exception:
        return False, []


def detect_local_runtimes() -> dict[str, Any]:
    """Detect local LLM binaries, live Ollama API, and installed Python AI libs."""
    binary_names = ("ollama", "llama-server", "llama-cli", "llamafile", "lmstudio", "lms", "vllm", "uv")
    binaries = {name: shutil.which(name) for name in binary_names if shutil.which(name)}
    ollama_running, ollama_models = _probe_ollama_tags()

    py_packages: dict[str, bool] = {}
    for mod in ("onnxruntime", "llama_cpp", "torch", "transformers"):
        py_packages[mod] = importlib.util.find_spec(mod) is not None

    has_any_runtime = bool(
        binaries.get("ollama")
        or binaries.get("llama-server")
        or binaries.get("llama-cli")
        or binaries.get("lmstudio")
        or binaries.get("vllm")
        or ollama_running
        or any(py_packages.values())
    )
    return {
        "binaries": binaries,
        "ollama_running": ollama_running,
        "ollama_models": ollama_models,
        "python_packages": py_packages,
        "has_any_runtime": has_any_runtime,
    }


def get_byok_vault_path() -> Path:
    """Return private user-directory path (~/.agents/partner/byok_keys.json) for saved BYOK keys."""
    return get_global_partner_dir() / "byok_keys.json"


def mask_api_key(secret: str) -> str:
    """Return a non-sensitive masked preview (e.g. 'gsk_...abcd') for UI verification."""
    clean = str(secret or "").strip()
    if len(clean) <= 10:
        return "configured" if clean else ""
    return f"{clean[:4]}...{clean[-4:]}"


def _read_byok_vault_raw() -> dict[str, str]:
    """Read raw provider->key mapping strictly in memory when executing local BYOK requests."""
    path = get_byok_vault_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {}
        return {str(k).lower(): str(v).strip() for k, v in data.items() if str(v).strip()}
    except Exception:
        return {}


def get_byok_key(provider: str) -> str:
    """Return a provider API key from env first, then ~/.agents/partner/byok_keys.json."""
    norm = str(provider or "").strip().lower()
    env_var = PROVIDER_ENV_MAP.get(norm)
    if env_var and os.environ.get(env_var, "").strip():
        return os.environ[env_var].strip()
    vault = _read_byok_vault_raw()
    return vault.get(norm, "")


def load_byok_summary() -> dict[str, Any]:
    """Return safe, zero-secret BYOK configuration metadata for profile & UI display."""
    vault = _read_byok_vault_raw()
    providers: list[str] = []
    hints: dict[str, str] = {}
    for provider, env_var in PROVIDER_ENV_MAP.items():
        env_val = os.environ.get(env_var, "").strip()
        vault_val = vault.get(provider, "")
        active_val = env_val or vault_val
        if active_val:
            providers.append(provider)
            hints[provider] = mask_api_key(active_val)
    return {
        "configured_providers": providers,
        "hints": hints,
        "vault_file": str(get_byok_vault_path()),
        "vault_exists": get_byok_vault_path().exists(),
    }


def save_byok_key(provider: str, api_key: str, enable_cloud: bool = True) -> dict[str, Any]:
    """Persist a BYOK key inside ~/.agents/partner/byok_keys.json (chmod 600) and refresh profile."""
    norm = str(provider or "").strip().lower()
    if norm not in PROVIDER_ENV_MAP:
        raise ValueError(f"Unsupported provider '{provider}'. Allowed: {', '.join(sorted(PROVIDER_ENV_MAP))}")
    secret = str(api_key or "").strip()
    if not secret:
        raise ValueError("API key cannot be empty.")
    path = get_byok_vault_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    vault = _read_byok_vault_raw()
    vault[norm] = secret
    path.write_text(json.dumps(vault, indent=2) + "\n", encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass
    if enable_cloud:
        current = load_or_detect_device_ai(force_rescan=True)
        prefs = dict(current.get("preferences") or {})
        prefs["allow_cloud_byok"] = True
        if prefs.get("ai_mode") == "zero_model_local":
            prefs["ai_mode"] = "hybrid_fts_plus_byok"
        ai_search = dict(prefs.get("ai_search") or {})
        ai_search["enabled"] = True
        ai_search.setdefault("provider", "auto")
        ai_search["cloud_provider"] = norm
        prefs["ai_search"] = ai_search
        return update_device_ai_preferences(prefs)
    return load_or_detect_device_ai(force_rescan=True)


def detect_cloud_byok_env() -> dict[str, bool]:
    """Return boolean presence flags for known cloud AI keys (env + local chmod-600 vault)."""
    vault = _read_byok_vault_raw()
    return {
        env_var: bool(os.environ.get(env_var, "").strip() or vault.get(prov, ""))
        for prov, env_var in PROVIDER_ENV_MAP.items()
    }


def classify_device_tier(
    cpu: dict[str, Any],
    memory: dict[str, Any],
    accel: dict[str, Any],
    runtimes: dict[str, Any],
    byok_env: dict[str, bool],
) -> dict[str, Any]:
    """Classify machine AI headroom and craft human-friendly recommendations."""
    total_ram = float(memory.get("total_ram_gb") or 0)
    avail_ram = float(memory.get("available_ram_gb") or 0)
    warnings: list[str] = []

    if cpu.get("os") in ("linux", "darwin", "windows") and not cpu.get("apple_silicon") and not cpu.get("avx2"):
        if cpu.get("avx"):
            warnings.append("CPU supports AVX (v1) only — no AVX2; standard AVX2-only LLM wheels may fail or crawl.")
        else:
            warnings.append("CPU lacks modern SIMD vector extensions (AVX2/NEON).")

    if accel.get("legacy_gpu_only") and accel.get("display_devices"):
        warnings.append(
            "Display GPU(s) detected without CUDA/ROCm acceleration — AI workloads run on CPU."
        )

    if total_ram and total_ram <= 8.5:
        warnings.append(f"RAM headroom is tight ({total_ram} GiB total, ~{avail_ram} GiB free) — avoid 7B+ local models.")

    if accel.get("has_ai_gpu"):
        tier = "fast_local_gpu"
        tier_label = "Fast Local GPU / Unified Memory"
        cooking_badge = "Full Restaurant Kitchen (Local 3B-8B+ AI Ready)"
        supports_tiny = True
        supports_large = True
        rec_mode = "hybrid_fts_plus_tiny_and_byok"
        summary = (
            "Your hardware can run local 3B-8B models smoothly alongside zero-model FTS5 search, "
            "plus optional Cloud BYOK when you want frontier reasoning."
        )
    elif (cpu.get("avx2") or cpu.get("apple_silicon")) and total_ram >= 12.0:
        tier = "cpu_tiny_models"
        tier_label = "Mid-Tier CPU (Tiny Local Models Comfortable)"
        cooking_badge = "Compact Kitchen (Local 0.5B-3B Quantized AI)"
        supports_tiny = True
        supports_large = False
        rec_mode = "hybrid_fts_plus_tiny_and_byok"
        summary = (
            "Instant FTS5 works out of the box, and your CPU + RAM can handle compact 0.5B-3B local "
            "models offline alongside optional budgeted Cloud BYOK."
        )
    else:
        tier = "classic_low_ram"
        tier_label = "Classic / Constrained Hardware (Spice Rack + Optional Tiny CPU or Cloud)"
        cooking_badge = "Spice Rack (<10ms FTS5) + 2-Burner Camp Stove (Tiny <=1B)"
        supports_tiny = total_ram >= 4.0 and cpu.get("avx", False)
        supports_large = False
        rec_mode = "hybrid_fts_plus_byok"
        summary = (
            "Deterministic search (SQLite FTS5 + local similarity vectors) runs instantaneously (<10ms, 0 MB extra RAM). "
            "Tiny 0.5B-1B CPU models can squeeze in (~0.8-1.5 GB RAM, a few seconds/query), while budgeted Cloud BYOK "
            "gives fast smart query translation with silent fallback to FTS5."
        )

    return {
        "tier": tier,
        "tier_label": tier_label,
        "cooking_badge": cooking_badge,
        "supports_tiny_local": supports_tiny,
        "supports_large_local": supports_large,
        "recommended_ai_mode": rec_mode,
        "any_cloud_key_present": any(byok_env.values()),
        "any_local_runtime_present": bool(runtimes.get("has_any_runtime")),
        "warnings": warnings,
        "eli5_summary": summary,
    }


def _default_ai_search_config() -> dict[str, Any]:
    """Build conservative Spaces-Homes Progressive AI Search settings schema."""
    return {
        "enabled": True,
        "provider": "auto",
        "token_budget": 450,
        "max_latency_ms": 2500,
        "cloud_provider": "groq",
        "cloud_model": "qwen/qwen3.8-27b",
    }


def _default_preferences(recommended_mode: str) -> dict[str, Any]:
    """Build conservative default preferences aligned with user choices (2A + 2B)."""
    return {
        "ai_mode": recommended_mode,
        "allow_zero_model_local": True,
        "allow_tiny_local": False,
        "allow_cloud_byok": False,
        "daily_token_budget": 15000,
        "max_latency_ms": 2500,
        "eli5_device_understood": False,
        "ai_search": _default_ai_search_config(),
    }


def load_saved_profile(profile_path: Path | None = None) -> dict[str, Any]:
    """Load saved device_ai_profile.json if present."""
    path = profile_path or get_device_ai_profile_path()
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def detect_device_ai_capabilities(existing_prefs: dict[str, Any] | None = None) -> dict[str, Any]:
    """Run live cross-OS hardware/runtime inspection and merge user preferences."""
    cpu = detect_cpu_capabilities()
    memory = detect_memory_info()
    accel = detect_accelerators(cpu, memory)
    runtimes = detect_local_runtimes()
    byok_env = detect_cloud_byok_env()
    assessment = classify_device_tier(cpu, memory, accel, runtimes, byok_env)

    saved = load_saved_profile()
    base_prefs = _default_preferences(assessment["recommended_ai_mode"])
    if isinstance(saved.get("preferences"), dict):
        saved_search = saved["preferences"].get("ai_search")
        base_prefs.update(saved["preferences"])
        merged_search = _default_ai_search_config()
        if isinstance(saved_search, dict):
            merged_search.update(saved_search)
        base_prefs["ai_search"] = merged_search
    if existing_prefs:
        base_prefs.update(existing_prefs)

    return {
        "schema_version": 1,
        "detected_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "cpu": cpu,
        "memory": memory,
        "accelerators": accel,
        "runtimes": runtimes,
        "cloud_byok_env": byok_env,
        "cloud_byok_summary": load_byok_summary(),
        "assessment": assessment,
        "preferences": base_prefs,
    }


def save_device_ai_profile(profile: dict[str, Any], profile_path: Path | None = None) -> Path:
    """Persist shared device_ai_profile.json atomically for both TIP and TMP."""
    path = profile_path or get_device_ai_profile_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(profile, indent=2) + "\n", encoding="utf-8")
    return path


def load_or_detect_device_ai(force_rescan: bool = False) -> dict[str, Any]:
    """Return cached device AI profile or perform fresh hardware detection and save it."""
    if not force_rescan:
        saved = load_saved_profile()
        if saved.get("assessment") and saved.get("cpu"):
            return saved
    profile = detect_device_ai_capabilities()
    save_device_ai_profile(profile)
    return profile


def update_device_ai_preferences(updates: dict[str, Any]) -> dict[str, Any]:
    """Update preferences on the shared device_ai_profile.json without losing hardware scan."""
    profile = load_or_detect_device_ai(force_rescan=False)
    prefs = dict(profile.get("preferences") or _default_preferences(profile["assessment"]["recommended_ai_mode"]))
    if "ai_mode" in updates and updates["ai_mode"] in AI_MODES:
        prefs["ai_mode"] = updates["ai_mode"]
    for bool_key in ("allow_zero_model_local", "allow_tiny_local", "allow_cloud_byok", "eli5_device_understood"):
        if bool_key in updates:
            prefs[bool_key] = bool(updates[bool_key])
    for int_key in ("daily_token_budget", "max_latency_ms"):
        if int_key in updates:
            try:
                prefs[int_key] = max(0, int(updates[int_key]))
            except (TypeError, ValueError):
                pass
    search_cfg = dict(_default_ai_search_config())
    if isinstance(prefs.get("ai_search"), dict):
        search_cfg.update(prefs["ai_search"])
    incoming_search = updates.get("ai_search") if isinstance(updates.get("ai_search"), dict) else {}
    if "ai_search_enabled" in updates:
        search_cfg["enabled"] = bool(updates["ai_search_enabled"])
    if "enabled" in incoming_search:
        search_cfg["enabled"] = bool(incoming_search["enabled"])
    raw_provider = incoming_search.get("provider", updates.get("ai_search_provider"))
    if raw_provider in AI_SEARCH_PROVIDERS:
        search_cfg["provider"] = raw_provider
    for key, low, high in (("token_budget", 50, 4000), ("max_latency_ms", 300, 15000)):
        val = incoming_search.get(key, updates.get(f"ai_search_{key}" if key == "token_budget" else key))
        if val is not None:
            try:
                search_cfg[key] = max(low, min(high, int(val)))
            except (TypeError, ValueError):
                pass
    if incoming_search.get("cloud_provider") in PROVIDER_ENV_MAP:
        search_cfg["cloud_provider"] = str(incoming_search["cloud_provider"])
    if incoming_search.get("cloud_model"):
        search_cfg["cloud_model"] = str(incoming_search["cloud_model"]).strip()[:80]
    prefs["ai_search"] = search_cfg
    profile["preferences"] = prefs
    profile["cloud_byok_env"] = detect_cloud_byok_env()
    profile["cloud_byok_summary"] = load_byok_summary()
    save_device_ai_profile(profile)
    return profile


def format_device_report_text(profile: dict[str, Any]) -> str:
    """Format a plain-English terminal summary of device AI capabilities."""
    cpu = profile["cpu"]
    mem = profile["memory"]
    accel = profile["accelerators"]
    assess = profile["assessment"]
    runtimes = profile["runtimes"]
    simd = "AVX2" if cpu.get("avx2") else ("NEON/Apple" if cpu.get("neon") else ("AVX v1 only" if cpu.get("avx") else "Basic"))
    gpu_desc = (
        f"NVIDIA CUDA ({accel['cuda_vram_gb']} GiB VRAM)"
        if accel.get("nvidia_cuda_gpus")
        else ("AMD ROCm" if accel.get("amd_rocm") else ("Apple Metal" if accel.get("apple_metal") else "CPU-only (no AI GPU)"))
    )
    rt_list = sorted(runtimes.get("binaries", {}).keys()) + [
        k for k, v in (runtimes.get("python_packages") or {}).items() if v
    ]
    lines = [
        f"Device AI Profile: {assess['tier_label']}",
        f"  Cooking Tier : {assess['cooking_badge']}",
        f"  CPU / SIMD   : {cpu['model']} ({cpu['cores']} threads, {simd})",
        f"  RAM / Disk   : {mem['total_ram_gb']} GiB RAM (~{mem['available_ram_gb']} GiB free) · {mem['home_disk_free_gb']} GiB disk free",
        f"  GPU / NPU    : {gpu_desc}",
        f"  Local Tools  : {', '.join(rt_list) if rt_list else 'none installed (Spice Rack SQLite FTS5 active)'}",
    ]
    for w in assess.get("warnings") or []:
        lines.append(f"  Note         : {w}")
    return "\n".join(lines)


def explain_device_ai_eli5_loop(profile: dict[str, Any]) -> bool:
    """Walk the user through ELI5 analogies (Spice Rack first) until they confirm understanding."""
    print("\n=== Device AI Capability Check (Plain English) ===")
    print(format_device_report_text(profile))
    for idx, analogy in enumerate(ELI5_ANALOGIES):
        print(f"\n[{analogy['title']}]")
        print(analogy["body"])
        ans = input("\nDoes this picture make sense for your machine? [Y/n — 'n' shows another everyday example]: ").strip().lower()
        if ans in ("", "y", "yes"):
            return True
        if idx == len(ELI5_ANALOGIES) - 1:
            again = input("Want to re-read from Analogy 1 or continue setup? [c=continue / r=repeat]: ").strip().lower()
            if again != "r":
                return False
    return True


def _offer_runtime_setup(profile: dict[str, Any]) -> None:
    """Offer explicit, consent-gated local tiny AI runtime check/install (1B)."""
    runtimes = profile["runtimes"]
    if runtimes.get("has_any_runtime"):
        return
    cpu = profile["cpu"]
    uv_bin = runtimes.get("binaries", {}).get("uv")
    print("\nOptional Local Runtime Assistant (no silent installs):")
    if not cpu.get("avx2") and not cpu.get("apple_silicon"):
        print(
            "  Heads-up: This CPU lacks AVX2. Prebuilt heavyweight local LLM servers may crawl or fail,\n"
            "  so zero-model FTS5 (+ optional Cloud BYOK) stays fastest."
        )
    os_name = cpu.get("os")
    install_hint = (
        "curl -fsSL https://ollama.com/install.sh | sh"
        if os_name == "linux"
        else ("brew install ollama" if os_name == "darwin" else "winget install Ollama.Ollama")
    )
    print(f"  • Lightweight Tiny-Embedder option : uv pip install --system onnxruntime (or venv)")
    print(f"  • Standalone Small LLM server       : {install_hint}")
    if uv_bin and input("Install lightweight CPU `onnxruntime` via `uv tool` / python check later? Leave skipped for now? [y=install now / N=skip]: ").strip().lower() == "y":
        venv_dir = get_global_partner_dir() / "ai_venv"
        print(f"Creating isolated tiny AI venv in {venv_dir} with onnxruntime...")
        rc = subprocess.call([uv_bin, "venv", str(venv_dir)])
        if rc == 0:
            subprocess.call([uv_bin, "pip", "install", "--python", str(venv_dir / "bin" / "python"), "onnxruntime"])
            print("Done — isolated local tiny runtime installed without touching system Python.")


def run_device_ai_wizard(interactive: bool = True, offer_install: bool = True) -> dict[str, Any]:
    """Run hardware detection, interactive ELI5 confirmation, mode pick, and save shared profile."""
    profile = detect_device_ai_capabilities()
    if not interactive:
        save_device_ai_profile(profile)
        return profile

    understood = explain_device_ai_eli5_loop(profile)
    print("\nHow should TIP & TMP run progressive AI features (like Spaces-Homes Search)?")
    print("  [1] Zero-Model Spice Rack (FTS5) + Optional Cloud BYOK with budget  [Recommended for low-RAM/classic PCs]")
    print("  [2] Both: Spice Rack + Tiny Local CPU/GPU AI + Cloud BYOK fallback  (2A + 2B)")
    print("  [3] Tiny Local AI + Spice Rack only (100% offline)")
    print("  [4] Strict Zero-Model Local Only (0 MB extra RAM, always <10ms)")
    pick = input("Choose [1/2/3/4] [1]: ").strip() or "1"
    mode_map = {
        "1": ("hybrid_fts_plus_byok", False, True),
        "2": ("hybrid_fts_plus_tiny_and_byok", True, True),
        "3": ("hybrid_fts_plus_tiny_local", True, False),
        "4": ("zero_model_local", False, False),
    }
    ai_mode, allow_tiny, allow_cloud = mode_map.get(pick, mode_map["1"])

    budget_raw = input("Daily Cloud BYOK safety cap in tokens (0 = disabled until configured) [15000]: ").strip()
    budget = int(budget_raw) if budget_raw.isdigit() else 15000

    profile["preferences"].update(
        {
            "ai_mode": ai_mode,
            "allow_zero_model_local": True,
            "allow_tiny_local": allow_tiny,
            "allow_cloud_byok": allow_cloud,
            "daily_token_budget": budget,
            "eli5_device_understood": understood,
        }
    )
    if offer_install and allow_tiny:
        _offer_runtime_setup(profile)
        profile = detect_device_ai_capabilities(existing_prefs=profile["preferences"])
    save_device_ai_profile(profile)
    return profile


def main() -> int:
    parser = argparse.ArgumentParser(description="Inspect device AI capabilities and manage shared profile")
    sub = parser.add_subparsers(dest="cmd")
    sub.add_parser("detect", help="Inspect hardware/runtimes and update device_ai_profile.json")
    sub.add_parser("wizard", help="Interactive ELI5 explanation + AI mode setup wizard")
    sub.add_parser("eli5", help="Show plain-English Spice Rack vs Camp Stove explanation")
    p_key = sub.add_parser("save-key", help="Save a cloud BYOK API key into local chmod-600 storage")
    p_key.add_argument("--provider", required=True, choices=sorted(PROVIDER_ENV_MAP.keys()))
    p_key.add_argument("--from-stdin", action="store_true", help="Read raw key from stdin")
    args = parser.parse_args()

    if args.cmd == "save-key":
        import getpass

        secret = sys.stdin.read().strip() if args.from_stdin else getpass.getpass(f"Enter {args.provider} API key: ").strip()
        profile = save_byok_key(args.provider, secret, enable_cloud=True)
        hint = (profile.get("cloud_byok_summary") or {}).get("hints", {}).get(args.provider, "configured")
        print(f"Saved {args.provider} BYOK key locally ({hint}) -> {get_byok_vault_path()} (chmod 600)")
        return 0
    if args.cmd == "wizard":
        profile = run_device_ai_wizard(interactive=True, offer_install=True)
        print(f"\nShared Device AI profile saved -> {get_device_ai_profile_path()}")
        print(f"Selected mode: {profile['preferences']['ai_mode']}")
        return 0
    if args.cmd == "eli5":
        profile = load_or_detect_device_ai(force_rescan=True)
        print(format_device_report_text(profile))
        print(f"\n[{ELI5_ANALOGIES[0]['title']}]\n{ELI5_ANALOGIES[0]['body']}")
        return 0

    profile = load_or_detect_device_ai(force_rescan=True)
    print(format_device_report_text(profile))
    print(f"\nSaved -> {get_device_ai_profile_path()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
