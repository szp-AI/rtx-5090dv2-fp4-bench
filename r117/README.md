# Binding a Windows acquisition to one physical board

The public measurements omit device addresses and process names. This code lets a local operator check that the management handle, GPU counters and a CUDA context refer to the same board. It adds no throughput credit.

## Local procedure

Use an isolated 64-bit Windows Python process. Keep the private directory outside any published work tree. Create a new local file once. The second command reopens it without initializing CUDA.

```text
python -I -B -S r117/bind117.py --enrol <private-directory>/board.dpapi
python -I -B -S r117/bind117.py --passive <private-directory>/board.dpapi
```

The local reference contains a random key and a keyed commitment to the one NVML device identity. Windows DPAPI protects the file for the current account. The check requires exactly one NVML device, the expected model, a matching vendor and product and a unique matching PCI address under domain zero. It joins DXGI adapter identifiers with WDDM physical counts and addresses. Two identical display names can refer to different locations. Ambiguity causes rejection.

For a measured run, wrap the counter source in `Epoch.source` before constructing the original paired reader and bind the existing monitor before its idle checks. Check both CUDA identity functions, the local adapter identifier and node mask inside the retained context before any test rows and after the last row. Recheck the management identity on each full sample. Release the context and close the measurement before re-enumerating the adapters. All counter names still reach the original busy-device checks. This includes other adapters. No exceptions for a competing interpreter are introduced.

Each healthy channel must see a valid target instance on physical node zero. Simultaneous healthy channels must have a valid target instance in common. The added observation contains only six counts per poll. They are the two target set sizes, the two valid subset sizes, the common target count and the common valid count. The paired reader continues to enforce retry timing, outage limits and utilization. Both channels use the same Windows provider.

A separate 32-byte file with a `.private` suffix links exact local files and their roles to the enrolled board. Keep both types of private files local. Public replay checks accounting and consistency only. It cannot certify the physical origin of reports, establish external attestation or exclude work below the providers' resolution. DPAPI does not protect against another program acting as the same account.

## Offline checks

```text
python -I -B -S r117/test117.py
```

The test uses synthetic addresses and the R78 paired-channel policy. It exhausts 59,049 observation pairs over three target and two other instances, each absent, valid or invalid per channel. Exactly 17,919 combinations have an acceptable single poll under the stipulated previous healthy poll. The remaining 41,130 fail. There are 59 additional rejection checks. The tests need no driver or local identity. No measured CUDA result is included.

## Interface references

- [CUDA device management](https://docs.nvidia.com/cuda/archive/13.2.2/cuda-driver-api/group__CUDA__DEVICE.html)
- [NVML device queries](https://docs.nvidia.com/deploy/nvml-api/latest/api/group__nvmlDeviceQueries.html)
- [DXGI adapter description](https://learn.microsoft.com/en-us/windows/win32/api/dxgi/ns-dxgi-dxgi_adapter_desc1)
- [Windows adapter address](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/d3dkmthk/ns-d3dkmthk-_d3dkmt_adapteraddress)
- [Windows data protection](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata)
