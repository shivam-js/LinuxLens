# LinuxLens — Local Hardware Q&A Assistant for Linux Laptops

A local-first conversational assistant that inspects real Linux laptop hardware through **safe, allow-listed, read-only tools**, parses command outputs into **versioned normalized JSON envelopes**, and answers questions strictly from verified system facts.

## Key Engineering & Safety Guarantees

- **No arbitrary shell execution**: There is no `run_command` or `bash` tool. Every tool name is allow-listed in `src/linuxlens/tools/registry.py` and mapped to a fixed executable path and fixed argument tuple.
- **`shell=False` everywhere**: All subprocess calls use `subprocess.run([exe, *fixed_args], shell=False, timeout=5, capture_output=True, text=True)` with bounded output size.
- **Strict parameter validation**: All tool arguments use Pydantic v2 models with `extra="forbid"` and strict enums/booleans—shell metacharacters are rejected before execution and logged as `SecurityEvent`s.
- **Least-privilege `dmidecode` handling**:
  - Application refuses to run as root (`os.geteuid() == 0`).
  - Strategy C (default): non-root fallbacks (`/proc/meminfo`, `/proc/cpuinfo`, `/sys/class/dmi/id`, `lscpu`, `lsblk`, `lspci`, `free`).
  - Strategy A: optional scoped `sudo -n /usr/sbin/dmidecode -t memory` (`scripts/linuxlens-sudoers.example`).
  - Strategy B: optional Unix-socket privilege helper (`scripts/linuxlens_priv_helper.py`).
- **Anti-hallucination**: Missing or permission-restricted fields (such as `maximum_capacity_bytes` when `dmidecode` is unavailable) remain `null` with explicit `unavailable` reasons—never guessed or inferred from installed RAM.
- **Privacy & Offline-First**: Defaults to local inference (`Ollama` on `127.0.0.1:11434` with `llama3.2:3b` or deterministic offline mode). Cloud providers are blocked unless explicit user consent is granted.

## Quick Start

```bash
# Install in editable mode
pip install -e ".[dev]"

# Inspect discovered tools on your Linux laptop
linuxlens capabilities

# Run the Section 17 demonstration scenario (works offline on any OS via fixtures)
linuxlens demo

# Single-shot question
linuxlens ask "Can I add more RAM?" --demo --offline

# Interactive chat (uses local Ollama if running, or --offline deterministic mode)
linuxlens chat --offline
```

## Running Tests

```bash
# With pytest
pytest -v

# Or zero-dependency runner
python tests/run_all.py
```
