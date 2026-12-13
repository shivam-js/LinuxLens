"""Orchestrates allow-listed tool validation, safe execution, fallbacks, and parsing."""

from __future__ import annotations

import platform
from pathlib import Path
from typing import Any

from linuxlens import demo_fixtures
from linuxlens.config import AppConfig
from linuxlens.discovery import SystemCapabilities
from linuxlens.execution import SafeCommandRunner
from linuxlens.models import HardwareFactEnvelope, ToolStatus
from linuxlens.parsers import (
    parse_dmidecode_memory,
    parse_free_bytes,
    parse_lsblk_json,
    parse_lscpu,
    parse_lspci_gpu,
    parse_nvidia_smi,
    parse_os_release,
    parse_proc_cpuinfo,
    parse_proc_meminfo,
    parse_sysfs_drm,
    parse_uname,
)
from linuxlens.privilege import read_sysfs_file, run_dmidecode_memory
from linuxlens.tools.registry import get_tool_definition


class ToolExecutor:
    """Executes allow-listed hardware tools and returns normalized HardwareFactEnvelopes."""

    def __init__(
        self,
        config: AppConfig,
        capabilities: SystemCapabilities,
        runner: SafeCommandRunner | None = None,
    ) -> None:
        self.config = config
        self.capabilities = capabilities
        self.runner = runner or SafeCommandRunner(config)

    def execute(self, tool_name: str, raw_args: dict[str, Any] | None = None) -> HardwareFactEnvelope:
        """Validate tool_name and args, run fixed command or fallback, and normalize output."""
        params = self.runner.validate_and_record(tool_name, raw_args)
        defn = get_tool_definition(tool_name)
        assert defn is not None

        dispatch = {
            "get_cpu_info": self._run_cpu_info,
            "get_memory_summary": self._run_memory_summary,
            "get_memory_topology": self._run_memory_topology,
            "get_block_devices": self._run_block_devices,
            "get_gpu_info": self._run_gpu_info,
            "get_system_identity": self._run_system_identity,
            "get_os_info": self._run_os_info,
        }
        handler = dispatch[tool_name]
        return handler(params)

    def _run_cpu_info(self, params: Any) -> HardwareFactEnvelope:
        include_flags = bool(params.include_flags)
        if self.config.demo_mode:
            data = parse_lscpu(demo_fixtures.DEMO_LSCPU, include_flags=include_flags)
            return HardwareFactEnvelope(
                tool="get_cpu_info",
                status=ToolStatus.KNOWN,
                source=["lscpu (demo)"],
                data=data,
            )

        lscpu_path = self.capabilities.binary_path("lscpu")
        if lscpu_path:
            res = self.runner.run_fixed(lscpu_path, ())
            if res.ok:
                try:
                    data = parse_lscpu(res.stdout, include_flags=include_flags)
                    return HardwareFactEnvelope(
                        tool="get_cpu_info",
                        status=ToolStatus.KNOWN,
                        source=["lscpu"],
                        data=data,
                    )
                except ValueError as exc:
                    return HardwareFactEnvelope(
                        tool="get_cpu_info",
                        status=ToolStatus.PARSE_ERROR,
                        source=["lscpu"],
                        error=str(exc),
                        diagnostics={"raw_output_preview": res.stdout[:500]},
                    )
            if res.timed_out:
                return HardwareFactEnvelope(
                    tool="get_cpu_info",
                    status=ToolStatus.UNAVAILABLE,
                    source=["lscpu"],
                    error=res.error_message,
                )

        proc_cpu = read_sysfs_file("/proc/cpuinfo")
        if proc_cpu:
            try:
                data = parse_proc_cpuinfo(proc_cpu, include_flags=include_flags)
                return HardwareFactEnvelope(
                    tool="get_cpu_info",
                    status=ToolStatus.PARTIAL,
                    source=["/proc/cpuinfo"],
                    data=data,
                    unavailable=["architecture/min-max MHz: lscpu not available, used /proc/cpuinfo fallback"],
                )
            except ValueError as exc:
                return HardwareFactEnvelope(
                    tool="get_cpu_info",
                    status=ToolStatus.PARSE_ERROR,
                    source=["/proc/cpuinfo"],
                    error=str(exc),
                )

        return HardwareFactEnvelope(
            tool="get_cpu_info",
            status=ToolStatus.UNAVAILABLE,
            unavailable=["lscpu not installed and /proc/cpuinfo not readable"],
        )

    def _run_memory_summary(self, params: Any) -> HardwareFactEnvelope:
        if self.config.demo_mode:
            data = parse_free_bytes(demo_fixtures.DEMO_FREE_B)
            return HardwareFactEnvelope(
                tool="get_memory_summary",
                status=ToolStatus.KNOWN,
                source=["free -b (demo)"],
                data=data,
            )

        free_path = self.capabilities.binary_path("free")
        if free_path:
            res = self.runner.run_fixed(free_path, ("-b",))
            if res.ok:
                try:
                    data = parse_free_bytes(res.stdout)
                    return HardwareFactEnvelope(
                        tool="get_memory_summary",
                        status=ToolStatus.KNOWN,
                        source=["free -b"],
                        data=data,
                    )
                except ValueError as exc:
                    return HardwareFactEnvelope(
                        tool="get_memory_summary",
                        status=ToolStatus.PARSE_ERROR,
                        source=["free -b"],
                        error=str(exc),
                        diagnostics={"raw_output_preview": res.stdout[:500]},
                    )

        meminfo = read_sysfs_file("/proc/meminfo")
        if meminfo:
            try:
                data = parse_proc_meminfo(meminfo)
                return HardwareFactEnvelope(
                    tool="get_memory_summary",
                    status=ToolStatus.KNOWN,
                    source=["/proc/meminfo"],
                    data=data,
                )
            except ValueError as exc:
                return HardwareFactEnvelope(
                    tool="get_memory_summary",
                    status=ToolStatus.PARSE_ERROR,
                    source=["/proc/meminfo"],
                    error=str(exc),
                )

        return HardwareFactEnvelope(
            tool="get_memory_summary",
            status=ToolStatus.UNAVAILABLE,
            unavailable=["free not installed and /proc/meminfo not readable"],
        )

    def _run_memory_topology(self, params: Any) -> HardwareFactEnvelope:
        include_empty = bool(params.include_empty_slots)
        if self.config.demo_mode:
            data = parse_dmidecode_memory(
                demo_fixtures.DEMO_DMIDECODE_MEMORY,
                include_empty_slots=include_empty,
            )
            return HardwareFactEnvelope(
                tool="get_memory_topology",
                status=ToolStatus.KNOWN,
                source=["dmidecode -t memory (demo)"],
                data=data,
            )

        res, mechanism = run_dmidecode_memory(self.runner, self.capabilities, self.config)
        if res is not None and res.ok:
            try:
                data = parse_dmidecode_memory(res.stdout, include_empty_slots=include_empty)
                unavailable: list[str] = []
                status = ToolStatus.KNOWN
                if data.get("maximum_capacity_bytes") is None:
                    status = ToolStatus.PARTIAL
                    unavailable.append("maximum_capacity_bytes: not reported by SMBIOS/DMI")
                return HardwareFactEnvelope(
                    tool="get_memory_topology",
                    status=status,
                    source=[f"dmidecode -t memory ({mechanism})"],
                    data=data,
                    unavailable=unavailable,
                )
            except ValueError as exc:
                return HardwareFactEnvelope(
                    tool="get_memory_topology",
                    status=ToolStatus.PARSE_ERROR,
                    source=["dmidecode -t memory"],
                    error=str(exc),
                )

        # Fallback: /proc/meminfo gives installed/total memory only; NEVER infer max capacity or slots!
        meminfo = read_sysfs_file("/proc/meminfo")
        if meminfo:
            try:
                summary = parse_proc_meminfo(meminfo)
                reason = (
                    "permission denied (configure scoped sudoers or privilege helper for dmidecode -t memory)"
                    if (res and res.permission_denied) or mechanism == "sudo_permission_denied"
                    else "dmidecode not installed or failed"
                )
                return HardwareFactEnvelope(
                    tool="get_memory_topology",
                    status=ToolStatus.PARTIAL,
                    source=["/proc/meminfo"],
                    data={
                        "installed_bytes": summary["total_bytes"],
                        "total_slots": None,
                        "used_slots": None,
                        "free_slots": None,
                        "maximum_capacity_bytes": None,
                        "modules": [],
                    },
                    unavailable=[
                        f"total_slots: {reason}",
                        f"used_slots: {reason}",
                        f"free_slots: {reason}",
                        f"maximum_capacity_bytes: {reason}",
                    ],
                )
            except ValueError:
                pass

        return HardwareFactEnvelope(
            tool="get_memory_topology",
            status=ToolStatus.PERMISSION_DENIED if (res and res.permission_denied) else ToolStatus.UNAVAILABLE,
            unavailable=["dmidecode -t memory unavailable and /proc/meminfo not readable"],
            error=res.error_message if res else None,
        )

    def _run_block_devices(self, params: Any) -> HardwareFactEnvelope:
        dev_filter = params.device_type.value
        if self.config.demo_mode:
            data = parse_lsblk_json(demo_fixtures.DEMO_LSBLK_JSON, device_type_filter=dev_filter)
            return HardwareFactEnvelope(
                tool="get_block_devices",
                status=ToolStatus.KNOWN,
                source=["lsblk -J -b (demo)"],
                data=data,
            )

        lsblk_path = self.capabilities.binary_path("lsblk")
        if lsblk_path:
            res = self.runner.run_fixed(
                lsblk_path,
                ("-J", "-b", "-o", "NAME,SIZE,TYPE,MOUNTPOINT,MODEL,ROTA,TRAN"),
            )
            if res.ok:
                try:
                    data = parse_lsblk_json(res.stdout, device_type_filter=dev_filter)
                    return HardwareFactEnvelope(
                        tool="get_block_devices",
                        status=ToolStatus.KNOWN,
                        source=["lsblk -J -b"],
                        data=data,
                    )
                except ValueError as exc:
                    return HardwareFactEnvelope(
                        tool="get_block_devices",
                        status=ToolStatus.PARSE_ERROR,
                        source=["lsblk -J -b"],
                        error=str(exc),
                        diagnostics={"raw_output_preview": res.stdout[:500]},
                    )
            return HardwareFactEnvelope(
                tool="get_block_devices",
                status=ToolStatus.UNAVAILABLE,
                source=["lsblk -J -b"],
                error=res.error_message,
            )

        sys_block = Path("/sys/block")
        if sys_block.exists():
            devices = [{"name": p.name, "type": "disk", "size_bytes": None, "transport": None} for p in sys_block.iterdir()]
            return HardwareFactEnvelope(
                tool="get_block_devices",
                status=ToolStatus.PARTIAL,
                source=["/sys/block"],
                data={"devices": devices, "count": len(devices)},
                unavailable=["sizes/models/transport: lsblk not installed"],
            )

        return HardwareFactEnvelope(
            tool="get_block_devices",
            status=ToolStatus.UNAVAILABLE,
            unavailable=["lsblk not installed and /sys/block not available"],
        )

    def _run_gpu_info(self, params: Any) -> HardwareFactEnvelope:
        include_driver = bool(params.include_driver_details)
        if self.config.demo_mode:
            gpus = parse_lspci_gpu(demo_fixtures.DEMO_LSPCI)
            return HardwareFactEnvelope(
                tool="get_gpu_info",
                status=ToolStatus.KNOWN,
                source=["lspci -nnk (demo)"],
                data={"gpus": gpus, "count": len(gpus)},
            )

        lspci_path = self.capabilities.binary_path("lspci")
        if not lspci_path:
            drm_gpus = parse_sysfs_drm()
            if drm_gpus:
                return HardwareFactEnvelope(
                    tool="get_gpu_info",
                    status=ToolStatus.PARTIAL,
                    source=["/sys/class/drm"],
                    data={"gpus": drm_gpus, "count": len(drm_gpus)},
                    unavailable=["marketing model names: lspci not installed, used /sys/class/drm fallback"],
                )
            return HardwareFactEnvelope(
                tool="get_gpu_info",
                status=ToolStatus.UNAVAILABLE,
                unavailable=["lspci not installed and /sys/class/drm unavailable"],
            )

        res = self.runner.run_fixed(lspci_path, ("-nnk",))
        if not res.ok:
            return HardwareFactEnvelope(
                tool="get_gpu_info",
                status=ToolStatus.UNAVAILABLE,
                source=["lspci -nnk"],
                error=res.error_message,
            )

        gpus = parse_lspci_gpu(res.stdout)
        sources = ["lspci -nnk"]

        nvidia_path = self.capabilities.binary_path("nvidia-smi")
        if include_driver and nvidia_path and gpus:
            nv_res = self.runner.run_fixed(
                nvidia_path,
                ("--query-gpu=name,driver_version,memory.total", "--format=csv,noheader,nounits"),
            )
            if nv_res.ok:
                sources.append("nvidia-smi")
                nv_list = parse_nvidia_smi(nv_res.stdout)
                nv_idx = 0
                for gpu in gpus:
                    if "nvidia" in gpu["description"].lower() and nv_idx < len(nv_list):
                        gpu["nvidia_smi"] = nv_list[nv_idx]
                        nv_idx += 1

        return HardwareFactEnvelope(
            tool="get_gpu_info",
            status=ToolStatus.KNOWN if gpus else ToolStatus.UNAVAILABLE,
            source=sources,
            data={"gpus": gpus, "count": len(gpus)},
            unavailable=[] if gpus else ["No VGA/3D/Display controllers found in lspci output"],
        )

    def _run_system_identity(self, params: Any) -> HardwareFactEnvelope:
        include_bios = bool(params.include_bios)
        if self.config.demo_mode:
            data = dict(demo_fixtures.DEMO_DMI_SYSFS)
            if not include_bios:
                for k in ("bios_vendor", "bios_version", "bios_date"):
                    data.pop(k, None)
            if self.config.redact_sensitive_identifiers:
                data["serial_redacted"] = True
            return HardwareFactEnvelope(
                tool="get_system_identity",
                status=ToolStatus.KNOWN,
                source=["/sys/class/dmi/id (demo)"],
                data=data,
            )

        dmi_dir = Path("/sys/class/dmi/id")
        if not dmi_dir.exists():
            return HardwareFactEnvelope(
                tool="get_system_identity",
                status=ToolStatus.UNAVAILABLE,
                unavailable=["/sys/class/dmi/id not available"],
            )

        fields = ["sys_vendor", "product_name", "product_version"]
        if include_bios:
            fields.extend(["bios_vendor", "bios_version", "bios_date"])

        data: dict[str, Any] = {}
        unavailable: list[str] = []
        for field in fields:
            val = read_sysfs_file(str(dmi_dir / field))
            if val is not None:
                data[field] = val
            else:
                data[field] = None
                unavailable.append(f"{field}: not readable or not exposed")

        if self.config.redact_sensitive_identifiers:
            data["serial_redacted"] = True

        status = ToolStatus.KNOWN if not unavailable else (
            ToolStatus.PARTIAL if any(v is not None for v in data.values()) else ToolStatus.UNAVAILABLE
        )
        return HardwareFactEnvelope(
            tool="get_system_identity",
            status=status,
            source=["/sys/class/dmi/id"],
            data=data,
            unavailable=unavailable,
        )

    def _run_os_info(self, params: Any) -> HardwareFactEnvelope:
        if self.config.demo_mode:
            data = {
                **parse_os_release(demo_fixtures.DEMO_OS_RELEASE),
                **parse_uname(demo_fixtures.DEMO_UNAME),
            }
            return HardwareFactEnvelope(
                tool="get_os_info",
                status=ToolStatus.KNOWN,
                source=["/etc/os-release (demo)", "uname -a (demo)"],
                data=data,
            )

        data: dict[str, Any] = {}
        sources: list[str] = []
        unavailable: list[str] = []

        os_release = read_sysfs_file("/etc/os-release")
        if os_release:
            data.update(parse_os_release(os_release))
            sources.append("/etc/os-release")
        else:
            unavailable.append("/etc/os-release: not readable")

        uname_path = self.capabilities.binary_path("uname")
        if uname_path:
            res = self.runner.run_fixed(uname_path, ("-a",))
            if res.ok:
                data.update(parse_uname(res.stdout))
                sources.append("uname -a")
        else:
            u = platform.uname()
            data.update(
                {
                    "kernel_name": u.system,
                    "kernel_release": u.release,
                    "architecture": u.machine,
                }
            )
            sources.append("platform.uname")

        status = ToolStatus.KNOWN if sources else ToolStatus.UNAVAILABLE
        return HardwareFactEnvelope(
            tool="get_os_info",
            status=status,
            source=sources,
            data=data,
            unavailable=unavailable,
        )
