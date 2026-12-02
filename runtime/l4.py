"""Phase 7 L4（軟體層）：使用成熟 KVM 核心介面。"""

from __future__ import annotations

import ctypes
import fcntl
import os
import struct
from typing import Any

KVMIO = 0xAE


def _IO(t, nr):
    return (t << 8) | nr


def _IOW(t, nr, size):
    return (1 << 30) | (size << 16) | (t << 8) | nr


KVM_GET_API_VERSION_N = _IO(KVMIO, 0x00)
KVM_CREATE_VM_N = _IO(KVMIO, 0x01)
KVM_GET_VCPU_MMAP_SIZE_N = _IO(KVMIO, 0x04)
KVM_CREATE_VCPU_N = _IO(KVMIO, 0x41)
_KVM_USERSPACE_MEMORY_REGION_SIZE = 4 + 4 + 8 + 8 + 8
KVM_SET_USER_MEMORY_REGION_N = _IOW(KVMIO, 0x46, _KVM_USERSPACE_MEMORY_REGION_SIZE)


class _KvmSegment(ctypes.Structure):
    _fields_ = [("base", ctypes.c_uint64), ("limit", ctypes.c_uint32),
                ("selector", ctypes.c_uint16), ("type", ctypes.c_uint8),
                ("present", ctypes.c_uint8), ("dpl", ctypes.c_uint8),
                ("db", ctypes.c_uint8), ("s", ctypes.c_uint8),
                ("l", ctypes.c_uint8), ("g", ctypes.c_uint8),
                ("avl", ctypes.c_uint8), ("unusable", ctypes.c_uint8),
                ("padding", ctypes.c_uint8)]


class _KvmDtable(ctypes.Structure):
    _fields_ = [("base", ctypes.c_uint64), ("limit", ctypes.c_uint16),
                ("padding", ctypes.c_uint16 * 3)]


class _KvmSregs(ctypes.Structure):
    _fields_ = [("cs", _KvmSegment), ("ds", _KvmSegment), ("es", _KvmSegment),
                ("fs", _KvmSegment), ("gs", _KvmSegment), ("ss", _KvmSegment),
                ("tr", _KvmSegment), ("ldt", _KvmSegment),
                ("gdt", _KvmDtable), ("idt", _KvmDtable),
                ("cr0", ctypes.c_uint64), ("cr2", ctypes.c_uint64),
                ("cr3", ctypes.c_uint64), ("cr4", ctypes.c_uint64),
                ("cr8", ctypes.c_uint64), ("efer", ctypes.c_uint64),
                ("apic_base", ctypes.c_uint64),
                ("interrupt_bitmap", ctypes.c_uint64 * 4)]


class _KvmRegs(ctypes.Structure):
    _fields_ = [("rax", ctypes.c_uint64), ("rbx", ctypes.c_uint64),
                ("rcx", ctypes.c_uint64), ("rdx", ctypes.c_uint64),
                ("rsi", ctypes.c_uint64), ("rdi", ctypes.c_uint64),
                ("rsp", ctypes.c_uint64), ("rbp", ctypes.c_uint64),
                ("r8", ctypes.c_uint64), ("r9", ctypes.c_uint64),
                ("r10", ctypes.c_uint64), ("r11", ctypes.c_uint64),
                ("r12", ctypes.c_uint64), ("r13", ctypes.c_uint64),
                ("r14", ctypes.c_uint64), ("r15", ctypes.c_uint64),
                ("rip", ctypes.c_uint64), ("rflags", ctypes.c_uint64)]


KVM_SET_REGS_N = _IOW(KVMIO, 0x82, ctypes.sizeof(_KvmRegs))
KVM_SET_SREGS_N = _IOW(KVMIO, 0x84, ctypes.sizeof(_KvmSregs))
KVM_RUN_N = _IO(KVMIO, 0x80)

KVM_EXIT_HLT = 5


def kvm_available() -> bool:
    if not os.path.exists("/dev/kvm"):
        return False
    try:
        fd = os.open("/dev/kvm", os.O_RDWR)
    except OSError:
        return False
    try:
        ver = fcntl.ioctl(fd, KVM_GET_API_VERSION_N, 0)
        return ver >= 12
    except OSError:
        return False
    finally:
        os.close(fd)


def kvm_api_version() -> int:
    if not os.path.exists("/dev/kvm"):
        return -1
    try:
        fd = os.open("/dev/kvm", os.O_RDWR)
        ver = fcntl.ioctl(fd, KVM_GET_API_VERSION_N, 0)
        os.close(fd)
        return ver
    except OSError:
        return -1


class KVMRunner:
    def __init__(self, mem_size: int = 0x1000) -> None:
        self.mem_size = mem_size
        self.kvm_fd = -1
        self.vm_fd = -1
        self.vcpu_fd = -1
        self.mem = None
        self.exit_reason = None
        self.error: str | None = None
        self._vcpu_mmap = None

    def setup(self) -> bool:
        try:
            self.kvm_fd = os.open("/dev/kvm", os.O_RDWR)
            ver = fcntl.ioctl(self.kvm_fd, KVM_GET_API_VERSION_N, 0)
            if ver < 12:
                self.error = f"bad api version {ver}"
                return False
            self.vm_fd = fcntl.ioctl(self.kvm_fd, KVM_CREATE_VM_N, 0)
            import mmap as _mmap
            self.mem = _mmap.mmap(-1, self.mem_size, prot=_mmap.PROT_READ | _mmap.PROT_WRITE)
            code = bytes([0xB8, 0x42, 0x00, 0xF4])
            self.mem[0:len(code)] = code
            buf_addr = ctypes.addressof(ctypes.c_char.from_buffer(self.mem))
            region = struct.pack("IIQQQ", 0, 0, 0, self.mem_size, buf_addr)
            fcntl.ioctl(self.vm_fd, KVM_SET_USER_MEMORY_REGION_N, region)
            self.vcpu_fd = fcntl.ioctl(self.vm_fd, KVM_CREATE_VCPU_N, 0)
            vcpu_mmap_size = fcntl.ioctl(self.kvm_fd, KVM_GET_VCPU_MMAP_SIZE_N, 0)
            self._vcpu_mmap = _mmap.mmap(self.vcpu_fd, vcpu_mmap_size,
                                        prot=_mmap.PROT_READ | _mmap.PROT_WRITE)
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            return False
        return True

    def run_guest(self) -> dict[str, Any]:
        if self.kvm_fd < 0:
            if not self.setup():
                return {"ok": False, "error": self.error or "setup failed",
                        "exit_reason": None}
        try:
            sregs = _KvmSregs()
            for seg in (sregs.cs, sregs.ds, sregs.es, sregs.fs, sregs.gs, sregs.ss):
                seg.base = 0
                seg.limit = 0xFFFF
                seg.selector = 0
                seg.type = 3
                seg.present = 1
                seg.dpl = 0
                seg.db = 0
                seg.s = 1
                seg.l = 0
                seg.g = 0
                seg.avl = 0
                seg.unusable = 0
            sregs.cr0 = 0
            sregs.cr4 = 0
            sregs.efer = 0
            fcntl.ioctl(self.vcpu_fd, KVM_SET_SREGS_N, sregs)
            regs = _KvmRegs()
            regs.rip = 0
            regs.rflags = 0x2
            fcntl.ioctl(self.vcpu_fd, KVM_SET_REGS_N, regs)
            fcntl.ioctl(self.vcpu_fd, KVM_RUN_N, 0)
            exit_reason = struct.unpack("I", self._vcpu_mmap[8:12])[0]
            self.exit_reason = exit_reason
            return {"ok": True, "exit_reason": exit_reason,
                    "halted": exit_reason == KVM_EXIT_HLT}
        except Exception as e:  # noqa: BLE001
            self.error = str(e)
            return {"ok": False, "error": str(e), "exit_reason": self.exit_reason}
        finally:
            self.cleanup()

    def cleanup(self) -> None:
        if self._vcpu_mmap is not None:
            try:
                self._vcpu_mmap.close()
            except Exception:  # noqa: BLE001
                pass
            self._vcpu_mmap = None
        for fd in (self.vcpu_fd, self.vm_fd, self.kvm_fd):
            if fd and fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
        self.vcpu_fd = -1
        self.vm_fd = -1
        self.kvm_fd = -1
        if self.mem is not None:
            try:
                self.mem.close()
            except Exception:
                pass
        self.mem = None


def kvm_status() -> dict[str, Any]:
    return {
        "kvm_available": kvm_available(),
        "api_version": kvm_api_version(),
        "dev_kvm_exists": os.path.exists("/dev/kvm"),
    }


__all__ = ["kvm_available", "kvm_api_version", "KVMRunner", "kvm_status"]
