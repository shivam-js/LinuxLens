"""Built-in realistic Linux laptop fixtures for --demo mode."""

from __future__ import annotations

DEMO_LSCPU = """Architecture:                         x86_64
CPU op-mode(s):                       32-bit, 64-bit
Address sizes:                        48 bits physical, 48 bits virtual
Byte Order:                           Little Endian
CPU(s):                               16
On-line CPU(s) list:                  0-15
Vendor ID:                            AuthenticAMD
Model name:                           AMD Ryzen 7 7840U w/ Radeon 780M Graphics
Thread(s) per core:                   2
Core(s) per socket:                   8
Socket(s):                            1
CPU max MHz:                          5132.0000
CPU min MHz:                          400.0000
Virtualization:                       AMD-V
Flags:                                fpu vme de pse tsc msr pae mce cx8 apic sep mtrr pge mca cmov pat pse36 clflush mmx fxsr sse sse2 ht syscall nx mmxext fxsr_opt pdpe1gb rdtscp lm constant_tsc rep_good amd_lbr_v2 nopl nonstop_tsc cpuid extd_apicid aperfmperf rapl pni pclmulqdq monitor ssse3 fma cx16 sse4_1 sse4_2 x2apic movbe popcnt aes xsave avx f16c rdrand lahf_lm cmp_legacy svm extapic cr8_legacy abm sse4a misalignsse 3dnowprefetch osvw ibs skinit wdt tce topoext perfctr_core perfctr_nb bpext perfctr_llc mwaitx cpb cat_l3 cdp_l3 hw_pstate ssbd mba perfmon_v2 ibrs ibpb stibp ibrs_enhanced vmmcall fsgsbase bmi1 avx2 smep bmi2 erms invpcid cqm rdt_a avx512f avx512dq rdseed adx smap avx512ifma clflushopt clwb avx512cd sha_ni avx512bw avx512vl xsaveopt xsavec xgetbv1 xsaves cqm_llc cqm_occup_llc cqm_mbm_total cqm_mbm_local avx512_bf16 clzero irperf xsaveerptr rdpru wbnoinvd cppc arat npt lbrv svm_lock nrip_save tsc_scale vmcb_clean flushbyasid decodeassists pausefilter pfthreshold v_vmsave_vmload vgif x2avic v_spec_ctrl vnmi avx512_vbmi umip pku ospke avx512_vbmi2 gfni vaes vpclmulqdq avx512_vnni avx512_bitalg avx512_vpopcntdq rdpid overflow_recov succor smca fsrm flush_l1d
"""

DEMO_FREE_B = """               total        used        free      shared  buff/cache   available
Mem:     16106127360  6442450944  4294967296   536870912  5368709120  9126805504
Swap:     8589934592   268435456  8321499136
"""

DEMO_DMIDECODE_MEMORY = """# dmidecode 3.5
Getting SMBIOS data from sysfs.
SMBIOS 3.5.0 present.

Handle 0x0010, DMI type 16, 23 bytes
Physical Memory Array
\tLocation: System Board Or Motherboard
\tUse: System Memory
\tError Correction Type: None
\tMaximum Capacity: 64 GB
\tError Information Handle: Not Provided
\tNumber Of Devices: 2

Handle 0x0011, DMI type 17, 92 bytes
Memory Device
\tArray Handle: 0x0010
\tTotal Width: 64 bits
\tData Width: 64 bits
\tSize: 16 GB
\tForm Factor: SODIMM
\tLocator: DIMM 0
\tBank Locator: P0 CHANNEL A
\tType: DDR5
\tSpeed: 5600 MT/s
\tManufacturer: Crucial Technology
\tConfigured Memory Speed: 5600 MT/s

Handle 0x0012, DMI type 17, 92 bytes
Memory Device
\tArray Handle: 0x0010
\tTotal Width: 64 bits
\tData Width: 64 bits
\tSize: No Module Installed
\tForm Factor: Unknown
\tLocator: DIMM 1
\tBank Locator: P0 CHANNEL B
\tType: Unknown
\tSpeed: Unknown
\tManufacturer: Unknown
\tConfigured Memory Speed: Unknown
"""

DEMO_LSBLK_JSON = """{
   "blockdevices": [
      {
         "name": "nvme0n1",
         "size": 1024209543168,
         "type": "disk",
         "mountpoint": null,
         "model": "Samsung SSD 980 PRO 1TB",
         "rota": false,
         "tran": "nvme",
         "children": [
            {
               "name": "nvme0n1p1",
               "size": 536870912,
               "type": "part",
               "mountpoint": "/boot/efi",
               "model": null,
               "rota": false,
               "tran": null
            },
            {
               "name": "nvme0n1p2",
               "size": 1023671623680,
               "type": "part",
               "mountpoint": "/",
               "model": null,
               "rota": false,
               "tran": null
            }
         ]
      }
   ]
}
"""

DEMO_LSPCI = """00:00.0 Host bridge [0600]: Advanced Micro Devices, Inc. [AMD] Phoenix Root Complex [1022:14e8]
c1:00.0 VGA compatible controller [0300]: Advanced Micro Devices, Inc. [AMD/ATI] Phoenix1 [1002:15bf] (rev c2)
\tSubsystem: Framework Computer Inc. Device [f111:0005]
\tKernel driver in use: amdgpu
\tKernel modules: amdgpu
"""

DEMO_OS_RELEASE = """PRETTY_NAME="Ubuntu 24.04.1 LTS"
NAME="Ubuntu"
VERSION_ID="24.04"
VERSION="24.04.1 LTS (Noble Numbat)"
VERSION_CODENAME=noble
ID=ubuntu
"""

DEMO_UNAME = "Linux framework-laptop 6.8.0-45-generic #45-Ubuntu SMP PREEMPT_DYNAMIC x86_64 x86_64 x86_64 GNU/Linux"

DEMO_DMI_SYSFS = {
    "sys_vendor": "Framework",
    "product_name": "Laptop 13 (AMD Ryzen 7040Series)",
    "product_version": "A7",
    "bios_vendor": "INSYDE Corp.",
    "bios_version": "03.05",
    "bios_date": "03/29/2024",
}
