"""Parser tests across multiple Linux distributions and malformed inputs."""

from __future__ import annotations

import pytest

from linuxlens import demo_fixtures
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
)
from tests.fixtures.outputs import (
    ARCH_OS_RELEASE,
    DMIDECODE_UNKNOWN_MAX,
    FEDORA_LSCPU_NO_MHZ,
    HYBRID_LSPCI,
    NVIDIA_SMI_SAMPLE,
    PROC_CPUINFO_FALLBACK,
    PROC_MEMINFO_SAMPLE,
    UBUNTU_LSCPU,
)


def test_lscpu_and_proc_cpuinfo_parsers() -> None:
    u = parse_lscpu(UBUNTU_LSCPU, include_flags=True)
    assert u["architecture"] == "x86_64"
    assert u["physical_cores"] == 4
    assert u["logical_cpus"] == 8
    assert "avx2" in u["flags"]

    f = parse_lscpu(FEDORA_LSCPU_NO_MHZ, include_flags=False)
    assert f["architecture"] == "aarch64"
    assert f["cpu_max_mhz"] is None

    fb = parse_proc_cpuinfo(PROC_CPUINFO_FALLBACK)
    assert fb["logical_cpus"] == 2
    assert fb["physical_cores"] == 2


def test_memory_parsers_and_unknown_max_capacity() -> None:
    free_res = parse_free_bytes(demo_fixtures.DEMO_FREE_B)
    assert free_res["total_bytes"] == 16106127360

    meminfo_res = parse_proc_meminfo(PROC_MEMINFO_SAMPLE)
    assert meminfo_res["total_bytes"] == 16384000 * 1024

    dmi_known = parse_dmidecode_memory(demo_fixtures.DEMO_DMIDECODE_MEMORY, include_empty_slots=True)
    assert dmi_known["maximum_capacity_bytes"] == 64 * 1024**3
    assert dmi_known["total_slots"] == 2
    assert dmi_known["used_slots"] == 1
    assert dmi_known["free_slots"] == 1
    assert len(dmi_known["modules"]) == 2

    dmi_unknown = parse_dmidecode_memory(DMIDECODE_UNKNOWN_MAX, include_empty_slots=False)
    assert dmi_unknown["maximum_capacity_bytes"] is None
    assert dmi_unknown["installed_bytes"] == 8192 * 1024**2
    assert len(dmi_unknown["modules"]) == 1


def test_lsblk_lspci_nvidia_and_os_release_parsers() -> None:
    disks = parse_lsblk_json(demo_fixtures.DEMO_LSBLK_JSON, device_type_filter="disk")
    assert disks["count"] == 1
    assert disks["devices"][0]["transport"] == "nvme"
    assert disks["devices"][0]["rotational"] is False

    gpus = parse_lspci_gpu(HYBRID_LSPCI)
    assert len(gpus) == 2
    assert gpus[0]["kernel_driver"] == "i915"
    assert gpus[1]["kernel_driver"] == "nvidia"

    nv = parse_nvidia_smi(NVIDIA_SMI_SAMPLE)
    assert nv[0]["driver_version"] == "550.90.07"
    assert nv[0]["vram_bytes"] == 4096 * 1024**2

    arch = parse_os_release(ARCH_OS_RELEASE)
    assert arch["distro_id"] == "arch"


def test_malformed_outputs_raise_value_error() -> None:
    with pytest.raises(ValueError):
        parse_lsblk_json("{not valid json")
    with pytest.raises(ValueError):
        parse_free_bytes("corrupted output")
    with pytest.raises(ValueError):
        parse_dmidecode_memory("nothing useful here")


def test_sysfs_drm_gpu_fallback(tmp_path=None) -> None:
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory() as tmp:
        drm = Path(tmp)
        card = drm / "card0" / "device"
        card.mkdir(parents=True)
        (card / "vendor").write_text("0x1002\n", encoding="utf-8")
        (card / "uevent").write_text("DRIVER=amdgpu\nPCI_ID=1002:15BF\nPCI_SLOT_NAME=0000:c1:00.0\n", encoding="utf-8")
        # Connector entry should be ignored
        (drm / "card0-eDP-1").mkdir()

        gpus = parse_sysfs_drm(drm)
        assert len(gpus) == 1
        assert gpus[0]["kernel_driver"] == "amdgpu"
        assert "AMD/ATI" in gpus[0]["description"]
        assert gpus[0]["pci_slot"] == "0000:c1:00.0"
