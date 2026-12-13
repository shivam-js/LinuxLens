"""Multi-distro Linux command output fixtures for parser and integration tests."""

UBUNTU_LSCPU = """Architecture:                         x86_64
CPU(s):                               8
Vendor ID:                            GenuineIntel
Model name:                           11th Gen Intel(R) Core(TM) i7-1165G7 @ 2.80GHz
Thread(s) per core:                   2
Core(s) per socket:                   4
Socket(s):                            1
CPU max MHz:                          4700.0000
CPU min MHz:                          400.0000
Virtualization:                       VT-x
Flags:                                fpu vme de pse tsc msr pae avx2
"""

FEDORA_LSCPU_NO_MHZ = """Architecture:        aarch64
CPU(s):              8
Model name:          Cortex-A78AE
Thread(s) per core:  1
Core(s) per socket:  8
Socket(s):           1
"""

PROC_CPUINFO_FALLBACK = """processor\t: 0
vendor_id\t: GenuineIntel
model name\t: Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz
physical id\t: 0
core id\t\t: 0
cpu cores\t: 2
flags\t\t: fpu vme de pse

processor\t: 1
vendor_id\t: GenuineIntel
model name\t: Intel(R) Core(TM) i5-8250U CPU @ 1.60GHz
physical id\t: 0
core id\t\t: 1
cpu cores\t: 2
flags\t\t: fpu vme de pse
"""

PROC_MEMINFO_SAMPLE = """MemTotal:       16384000 kB
MemFree:         4096000 kB
MemAvailable:    8192000 kB
Buffers:          512000 kB
Cached:          3584000 kB
SwapTotal:       2097152 kB
SwapFree:        1048576 kB
"""

DMIDECODE_UNKNOWN_MAX = """Handle 0x0001, DMI type 16, 23 bytes
Physical Memory Array
\tMaximum Capacity: Unknown
\tNumber Of Devices: 2

Handle 0x0002, DMI type 17, 40 bytes
Memory Device
\tSize: 8192 MB
\tForm Factor: SODIMM
\tLocator: DIMM A
\tType: DDR4
\tSpeed: 3200 MT/s
\tManufacturer: Samsung
\tConfigured Memory Speed: 3200 MT/s

Handle 0x0003, DMI type 17, 40 bytes
Memory Device
\tSize: No Module Installed
\tLocator: DIMM B
"""

HYBRID_LSPCI = """00:02.0 VGA compatible controller [0300]: Intel Corporation TigerLake-LP GT2 [Iris Xe Graphics] [8086:9a49] (rev 01)
\tSubsystem: Lenovo Device [17aa:5089]
\tKernel driver in use: i915
\tKernel modules: i915
01:00.0 3D controller [0302]: NVIDIA Corporation GA107M [GeForce RTX 3050 Mobile] [10de:25a2] (rev a1)
\tKernel driver in use: nvidia
\tKernel modules: nvidiafb, nouveau, nvidia_drm, nvidia
"""

NVIDIA_SMI_SAMPLE = "NVIDIA GeForce RTX 3050 Laptop GPU, 550.90.07, 4096\n"

ARCH_OS_RELEASE = """NAME="Arch Linux"
PRETTY_NAME="Arch Linux"
ID=arch
BUILD_ID=rolling
"""
