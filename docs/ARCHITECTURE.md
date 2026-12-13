# LinuxLens Architecture

```text
User -> Typer/Rich CLI -> ConversationManager (dialogue + TTL fact cache)
     -> HardwareOrchestrator (privacy consent gate + Ollama / offline deterministic)
     -> ToolRegistry (allow-list + strict Pydantic schemas)
     -> SafeCommandRunner (non-root guard, shell=False, timeout, output cap)
     -> PrivilegeBoundary (non-root /proc & /sys, scoped sudo -n, or Unix-socket helper)
     -> Parsers (CPU, memory, storage, GPU, OS/DMI)
     -> HardwareFactEnvelope (versioned JSON + explicit status & unavailable fields)
     -> Grounded Answer Generator -> User
```

## Allow-Listed Tool Catalogue

| Tool | Primary Source | Fallback Source | Privilege | Cache Category |
| :--- | :--- | :--- | :--- | :--- |
| `get_cpu_info` | `lscpu` | `/proc/cpuinfo` | None | `static` |
| `get_memory_summary` | `free -b` | `/proc/meminfo` | None | `dynamic` |
| `get_memory_topology` | `dmidecode -t memory` | `/proc/meminfo` (partial) | Scoped `sudo -n` / helper | `static` |
| `get_block_devices` | `lsblk -J -b` | `/sys/block` | None | `dynamic` |
| `get_gpu_info` | `lspci -nnk` + `nvidia-smi` | `/sys/class/drm` | None | `static` |
| `get_system_identity` | `/sys/class/dmi/id` | — | None | `static` |
| `get_os_info` | `/etc/os-release` + `uname -a` | `platform.uname` | None | `static` |
