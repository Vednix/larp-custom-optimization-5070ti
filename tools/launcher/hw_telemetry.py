"""Lightweight 5-second CPU & GPU hardware telemetry logger for LARP sessions.

Runs silently alongside larp.exe (stops automatically when --pid exits) and writes:
  timestamp,gpu_temp_c,gpu_clock_mhz,mem_clock_mhz,gpu_power_w,gpu_util_pct,vram_used_mb,cpu_util_pct,cpu_eff_mhz,cpu_temp_c

Sources (zero pip dependencies, Windows stdlib + ctypes only):
- GPU: direct in-process NVML (nvml.dll, zero subprocess spawn!) with nvidia-smi fallback
- CPU util & effective MHz: Win32 PDH English counters (works on PT-BR / any OS locale)
- CPU temp: auto-reads HWiNFO64 Shared Memory if running
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import mmap
import os
import struct
import subprocess
import time
from datetime import datetime
from pathlib import Path


# ---------------- Process existence check ----------------

def pid_alive(pid: int) -> bool:
    if pid <= 0:
        return True
    if os.name != "nt":
        try:
            os.kill(pid, 0)
            return True
        except OSError:
            return False
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    STILL_ACTIVE = 259
    k32 = ctypes.windll.kernel32
    h = k32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not h:
        return False
    try:
        code = wintypes.DWORD(0)
        if k32.GetExitCodeProcess(h, ctypes.byref(code)):
            return code.value == STILL_ACTIVE
        return False
    finally:
        k32.CloseHandle(h)


# ---------------- Direct in-process NVML (zero process spawn!) ----------------

class _NvmlUtilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _NvmlMemory(ctypes.Structure):
    _fields_ = [
        ("total", ctypes.c_ulonglong),
        ("free", ctypes.c_ulonglong),
        ("used", ctypes.c_ulonglong),
    ]


class NvmlGpuMonitor:
    """In-process NVML reader via nvml.dll (zero process spawn overhead per sample)."""

    def __init__(self) -> None:
        self.lib = None
        self.dev = ctypes.c_void_p()
        if os.name != "nt":
            return
        candidates = [
            "nvml.dll",
            r"C:\Windows\System32\nvml.dll",
            r"C:\Program Files\NVIDIA Corporation\NVSMI\nvml.dll",
        ]
        for cand in candidates:
            try:
                lib = ctypes.WinDLL(cand)
                if lib.nvmlInit_v2() == 0:
                    dev = ctypes.c_void_p()
                    if lib.nvmlDeviceGetHandleByIndex_v2(ctypes.c_uint(0), ctypes.byref(dev)) == 0:
                        self.lib = lib
                        self.dev = dev
                        return
                    lib.nvmlShutdown()
            except Exception:
                continue

    def sample(self) -> list[str]:
        if self.lib is None:
            return _sample_nvidia_smi_fallback()
        try:
            temp = ctypes.c_uint(0)
            gr_clk = ctypes.c_uint(0)
            mem_clk = ctypes.c_uint(0)
            pwr_mw = ctypes.c_uint(0)
            util = _NvmlUtilization()
            mem = _NvmlMemory()

            t_s = f"{temp.value}" if self.lib.nvmlDeviceGetTemperature(self.dev, ctypes.c_uint(0), ctypes.byref(temp)) == 0 else ""
            g_s = f"{gr_clk.value}" if self.lib.nvmlDeviceGetClockInfo(self.dev, ctypes.c_uint(0), ctypes.byref(gr_clk)) == 0 else ""
            m_s = f"{mem_clk.value}" if self.lib.nvmlDeviceGetClockInfo(self.dev, ctypes.c_uint(2), ctypes.byref(mem_clk)) == 0 else ""
            p_s = f"{pwr_mw.value / 1000.0:.2f}" if self.lib.nvmlDeviceGetPowerUsage(self.dev, ctypes.byref(pwr_mw)) == 0 else ""
            u_s = f"{util.gpu}" if self.lib.nvmlDeviceGetUtilizationRates(self.dev, ctypes.byref(util)) == 0 else ""
            v_s = f"{int(mem.used // (1024 * 1024))}" if self.lib.nvmlDeviceGetMemoryInfo(self.dev, ctypes.byref(mem)) == 0 else ""
            return [t_s, g_s, m_s, p_s, u_s, v_s]
        except Exception:
            return ["", "", "", "", "", ""]

    def close(self) -> None:
        if self.lib is not None:
            try:
                self.lib.nvmlShutdown()
            except Exception:
                pass
            self.lib = None


def _sample_nvidia_smi_fallback() -> list[str]:
    try:
        flags = subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0
        out = subprocess.check_output(
            [
                "nvidia-smi",
                "--query-gpu=temperature.gpu,clocks.gr,clocks.mem,power.draw,utilization.gpu,memory.used",
                "--format=csv,noheader,nounits",
            ],
            text=True,
            timeout=3,
            creationflags=flags,
        ).strip()
        parts = [p.strip() for p in out.splitlines()[0].split(",")]
        if len(parts) == 6:
            return parts
    except Exception:
        pass
    return ["", "", "", "", "", ""]


# ---------------- PDH English CPU counters ----------------

class PDH_FMT_COUNTERVALUE(ctypes.Structure):
    _fields_ = [
        ("CStatus", wintypes.DWORD),
        ("doubleValue", ctypes.c_double),
    ]


class CpuPdhMonitor:
    """Reads CPU utilization (%) and effective clock (MHz) via language-independent PDH English API."""

    def __init__(self) -> None:
        self.ok = False
        self.base_mhz = self._read_base_mhz()
        if os.name != "nt":
            return
        try:
            self.pdh = ctypes.windll.pdh
            self.query = ctypes.c_void_p()
            if self.pdh.PdhOpenQueryW(None, 0, ctypes.byref(self.query)) != 0:
                return
            self.c_util = ctypes.c_void_p()
            self.c_perf = ctypes.c_void_p()
            r1 = self.pdh.PdhAddEnglishCounterW(
                self.query,
                r"\Processor Information(_Total)\% Processor Time",
                0,
                ctypes.byref(self.c_util),
            )
            r2 = self.pdh.PdhAddEnglishCounterW(
                self.query,
                r"\Processor Information(_Total)\% Processor Performance",
                0,
                ctypes.byref(self.c_perf),
            )
            if r1 == 0 and r2 == 0:
                self.pdh.PdhCollectQueryData(self.query)
                self.ok = True
        except Exception:
            self.ok = False

    @staticmethod
    def _read_base_mhz() -> float:
        try:
            import winreg
            with winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"HARDWARE\DESCRIPTION\System\CentralProcessor\0",
            ) as k:
                mhz, _ = winreg.QueryValueEx(k, "~MHz")
                return float(mhz)
        except Exception:
            return 3400.0

    def sample(self) -> tuple[float | None, float | None]:
        if not self.ok:
            return None, None
        try:
            if self.pdh.PdhCollectQueryData(self.query) != 0:
                return None, None
            PDH_FMT_DOUBLE = 0x00000200
            v_util = PDH_FMT_COUNTERVALUE()
            v_perf = PDH_FMT_COUNTERVALUE()
            u_ok = self.pdh.PdhGetFormattedCounterValue(self.c_util, PDH_FMT_DOUBLE, None, ctypes.byref(v_util)) == 0
            p_ok = self.pdh.PdhGetFormattedCounterValue(self.c_perf, PDH_FMT_DOUBLE, None, ctypes.byref(v_perf)) == 0
            util = round(v_util.doubleValue, 1) if u_ok else None
            eff_mhz = round(self.base_mhz * (v_perf.doubleValue / 100.0), 0) if p_ok and v_perf.doubleValue > 0 else None
            return util, eff_mhz
        except Exception:
            return None, None

    def close(self) -> None:
        if self.ok:
            try:
                self.pdh.PdhCloseQuery(self.query)
            except Exception:
                pass
            self.ok = False


# ---------------- Optional CPU Temp (HWiNFO64 Shared Memory) ----------------

def read_hwinfo_cpu_temp() -> float | None:
    """Reads CPU Tctl/Tdie / Package temperature from HWiNFO64 Shared Memory if active."""
    if os.name != "nt":
        return None
    try:
        mm = mmap.mmap(-1, 64, tagname="Global\\HWiNFO_SENS_SM2", access=mmap.ACCESS_READ)
    except Exception:
        return None
    try:
        hdr = struct.unpack_from("<IIIqIIIIII", mm, 0)
        if hdr[0] != 0x53695748:  # 'HWiS'
            return None
        off_read, sz_read, num_read = hdr[7], hdr[8], hdr[9]
        total_size = off_read + sz_read * num_read
        mm.close()
        mm = mmap.mmap(-1, total_size, tagname="Global\\HWiNFO_SENS_SM2", access=mmap.ACCESS_READ)
        best = None
        for i in range(num_read):
            base = off_read + i * sz_read
            t_read = struct.unpack_from("<I", mm, base)[0]
            if t_read != 1:
                continue
            label = mm[base + 12 : base + 140].split(b"\x00", 1)[0].decode("latin-1", errors="ignore").lower()
            val = struct.unpack_from("<d", mm, base + 284)[0]
            if val <= 0 or val > 130:
                continue
            if "tctl/tdie" in label or "cpu package" in label or "cpu (tctl" in label:
                return round(val, 1)
            if "cpu" in label and "die" in label and best is None:
                best = round(val, 1)
        return best
    except Exception:
        return None
    finally:
        try:
            mm.close()
        except Exception:
            pass


def main() -> None:
    ap = argparse.ArgumentParser(description="Lightweight CPU/GPU telemetry logger for LARP sessions.")
    ap.add_argument("--pid", type=int, default=0, help="Target process PID to watch (exits when PID exits).")
    ap.add_argument("--out", required=True, help="Output CSV path.")
    ap.add_argument("--interval", type=float, default=5.0, help="Sampling interval in seconds (default: 5).")
    ap.add_argument("--once", action="store_true", help="Take 1 sample and exit (for testing).")
    args = ap.parse_args()

    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    gpu_mon = NvmlGpuMonitor()
    cpu_mon = CpuPdhMonitor()

    header = "timestamp,gpu_temp_c,gpu_clock_mhz,mem_clock_mhz,gpu_power_w,gpu_util_pct,vram_used_mb,cpu_util_pct,cpu_eff_mhz,cpu_temp_c\n"
    try:
        with out_path.open("w", encoding="utf-8", buffering=1) as fp:
            fp.write(header)
            if args.once:
                time.sleep(0.35)
                gpu = gpu_mon.sample()
                cu, cmhz = cpu_mon.sample()
                ctemp = read_hwinfo_cpu_temp()
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                fp.write(
                    f"{ts},{','.join(gpu)},{'' if cu is None else cu},{'' if cmhz is None else int(cmhz)},{'' if ctemp is None else ctemp}\n"
                )
                return

            time.sleep(1.0)
            while pid_alive(args.pid):
                gpu = gpu_mon.sample()
                cu, cmhz = cpu_mon.sample()
                ctemp = read_hwinfo_cpu_temp()
                ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                fp.write(
                    f"{ts},{','.join(gpu)},{'' if cu is None else cu},{'' if cmhz is None else int(cmhz)},{'' if ctemp is None else ctemp}\n"
                )
                slept = 0.0
                while slept < args.interval:
                    if args.pid > 0 and not pid_alive(args.pid):
                        break
                    step = min(1.0, args.interval - slept)
                    time.sleep(step)
                    slept += step
    finally:
        gpu_mon.close()
        cpu_mon.close()


if __name__ == "__main__":
    main()
