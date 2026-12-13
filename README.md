# LinuxLens

[![CI](https://github.com/shivam-js/LinuxLens/actions/workflows/ci.yml/badge.svg)](https://github.com/shivam-js/LinuxLens/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.11%2B-blue.svg)
![License](https://img.shields.io/badge/license-MIT-green.svg)

**A local conversational hardware Q&A assistant for Linux laptops** that inspects real system hardware through **safe, allow-listed, read-only tools**, normalizes command outputs into **versioned JSON envelopes**, and answers questions strictly from verified system facts — never guessing or hallucinating specifications.

---

## Why LinuxLens?

General-purpose chatbots guess hardware specs or try to run arbitrary shell commands. **LinuxLens** enforces a strict **Ask → Gather → Answer** architecture:

1. **No arbitrary shell execution** — There is no `run_command` or `bash` tool. The LLM can only select from 7 allow-listed, business-level tools.
2. **`shell=False` & fixed arguments** — Every command runs via `subprocess.run([resolved_path, *fixed_args], shell=False, timeout=5)` with output-size caps and ANSI/control-character sanitization.
3. **Strict parameter validation** — All tool arguments use Pydantic v2 schemas (`extra="forbid"`, strict enums/booleans). Shell metacharacters are rejected before execution and logged as `SecurityEvent`s.
4. **Least-privilege `dmidecode` handling** — The app refuses to run as `root` (`os.geteuid() == 0`). It defaults to non-root `/proc` and `/sys` fallbacks, with optional scoped `sudo -n` or a narrow Unix-socket privilege helper (`systemd`).
5. **Anti-hallucination guarantees** — Missing or permission-restricted fields (such as `maximum_capacity_bytes`) remain `null` with explicit `unavailable` reasons rather than being inferred from installed RAM.
6. **Privacy & offline-first** — Runs locally with **Ollama** (`llama3.2:3b`), local **OpenAI-compatible** servers (`vLLM` / `llama.cpp`), or a zero-network **deterministic offline mode**. Cloud providers are blocked unless explicit user consent is granted, and sensitive identifiers (`serial`, `uuid`, `hostname`) are redacted.

---

## Architecture

```text
User ─▶ Typer/Rich CLI ─▶ ConversationManager (dialogue + TTL fact cache)
     ─▶ HardwareOrchestrator (privacy consent gate + Ollama / OpenAI-compat / offline)
     ─▶ ToolRegistry (allow-list + strict Pydantic schemas)
     ─▶ SafeCommandRunner (non-root guard, shell=False, timeout, ANSI sanitization)
     ─▶ PrivilegeBoundary (non-root /proc & /sys, scoped sudo -n, or Unix-socket helper)
     ─▶ Parsers (CPU, memory, storage, GPU, OS/DMI)
     ─▶ HardwareFactEnvelope (versioned JSON + explicit status & unavailable fields)
     ─▶ Grounded Answer Generator ─▶ User
```

## Allow-Listed Tool Catalogue

| Tool | Primary Source | Fallback Source | Privilege | Cache TTL |
| :--- | :--- | :--- | :--- | :--- |
| `get_cpu_info` | `lscpu` | `/proc/cpuinfo` | None | Static (`3600s`) |
| `get_memory_summary` | `free -b` | `/proc/meminfo` | None | Dynamic (`30s`) |
| `get_memory_topology` | `dmidecode -t memory` | Omitted if `dmidecode` absent | Scoped `sudo -n` / helper | Static (`3600s`) |
| `get_block_devices` | `lsblk -J -b` | `/sys/block` | None | Dynamic (`30s`) |
| `get_gpu_info` | `lspci -nnk` + `nvidia-smi` | `/sys/class/drm` | None | Static (`3600s`) |
| `get_system_identity` | `/sys/class/dmi/id` | — | None | Static (`3600s`) |
| `get_os_info` | `/etc/os-release` + `uname -a` | `platform.uname` | None | Static (`3600s`) |

---

## Quick Start

### 1. Install Locally (Linux Laptop)

```bash
git clone https://github.com/shivam-js/LinuxLens.git
cd LinuxLens
./scripts/install_linux.sh
```

Or install manually with `pip`:

```bash
pip install -e ".[dev]"
```

### 2. Run Diagnostics & Demo

```bash
# Check non-root safety, discovered binaries, privilege helper, and Ollama status
linuxlens doctor

# Inspect discovered tools and /proc or /sys capabilities
linuxlens capabilities

# Run the built-in end-to-end demonstration scenario (works offline on any OS)
linuxlens demo
```

### 3. Ask Questions & Interactive Chat

```bash
# Single-shot question (deterministic offline or local Ollama)
linuxlens ask "Can I add more RAM?" --offline
linuxlens ask "Is my SSD NVMe?" --json

# Interactive multi-turn chat (handles follow-ups like "And what about the GPU?")
linuxlens chat --offline
```

Inside `linuxlens chat`, you can also use:
- `/tools` — show discovered binaries and `/proc` or `/sys` sources
- `/cache` — inspect cached hardware envelopes and TTL staleness
- `/security` — inspect blocked tool-call `SecurityEvent`s
- `/privacy` — view active provider, consent state, and redaction settings
- `/export <file>` — export cached hardware facts as JSON
- `/clear` — reset conversation history and fact cache

---

## Optional: Least-Privilege `dmidecode` Setup

LinuxLens **never** runs as `root`. To unlock full DIMM slot counts and motherboard maximum RAM capacity:

- **Option A — Scoped `sudoers` rule**:
  ```bash
  sudo cp scripts/linuxlens-sudoers.example /etc/sudoers.d/linuxlens
  sudo visudo -f /etc/sudoers.d/linuxlens   # replace <username>
  ```
- **Option B — Narrow Unix-socket `systemd` helper**:
  ```bash
  sudo cp scripts/linuxlens_priv_helper.py /usr/local/bin/linuxlens_priv_helper.py
  sudo cp scripts/linuxlens-priv-helper.service /etc/systemd/system/
  sudo systemctl enable --now linuxlens-priv-helper.service
  ```

---

## Running Tests

```bash
# With pytest
pytest -v

# Zero-dependency test runner
python tests/run_all.py
```

The test suite covers allow-list enforcement, shell metacharacter injection prevention, `shell=False` verification, root-execution refusal, multi-distro parser fixtures, anti-hallucination on missing `dmidecode` data, command-output prompt-injection immunity, multi-turn topic switching, and cloud consent gating.
