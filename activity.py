"""Windows activity notifications, scoped to the visible pet window."""
import ctypes as c
from ctypes import wintypes as w
import sys

from PyQt5.QtCore import QAbstractNativeEventFilter
from PyQt5.QtWidgets import QApplication


class Device(c.Structure):
    _fields_ = [('page', w.USHORT), ('usage', w.USHORT), ('flags', w.DWORD), ('target', w.HWND)]


class Header(c.Structure):
    _fields_ = [('kind', w.DWORD), ('size', w.DWORD), ('device', w.HANDLE), ('param', c.c_size_t)]


class MousePacket(c.Structure):
    _fields_ = [('header', Header), ('flags', w.USHORT), ('padding', w.USHORT),
                ('buttons', w.USHORT), ('data', w.USHORT), ('raw_buttons', w.DWORD),
                ('dx', w.LONG), ('dy', w.LONG), ('extra', w.DWORD)]


class PositionPacket(c.Structure):
    # Expose only the switch position and flags. The unused fields are never decoded.
    _fields_ = [('header', Header), ('position', w.USHORT), ('flags', w.USHORT), ('unused', c.c_byte*12)]


class Activity(QAbstractNativeEventFilter):
    WM_INPUT, RID_HEADER, RID_INPUT = 0xff, 0x10000005, 0x10000003
    INPUTSINK, REMOVE = 0x100, 1

    def __init__(self, notify):
        super().__init__()
        self.notify = notify
        self.light = None
        self.mouse_motion = False
        self.read_errors = 0
        self.target = None
        self.available = sys.platform == 'win32' and QApplication.platformName() == 'windows'
        if self.available:
            self.api = c.WinDLL('user32')
            self.api.RegisterRawInputDevices.argtypes = [c.POINTER(Device), w.UINT, w.UINT]
            self.api.GetRawInputData.argtypes = [w.HANDLE, w.UINT, w.LPVOID, c.POINTER(w.UINT), w.UINT]
            self.api.GetRawInputData.restype = w.UINT
            self.api.GetRegisteredRawInputDevices.argtypes = [c.POINTER(Device), c.POINTER(w.UINT), w.UINT]
            self.api.GetRegisteredRawInputDevices.restype = w.UINT
            self.header, self.mouse = Header(), MousePacket()

    def registered(self, target):
        # Registration belongs to the process, not the HWND cache. No input data is queried here.
        rows = (Device*16)()
        count = w.UINT(len(rows))
        n = self.api.GetRegisteredRawInputDevices(rows,c.byref(count),c.sizeof(Device))
        if n > len(rows):
            return True  # An inconclusive query must not interrupt a working device.
        return {2,6} <= {d.usage for d in rows[:n] if d.page==1 and d.target==target and d.flags & self.INPUTSINK}

    @property
    def needs_refresh(self):
        return self.read_errors >= 3

    def still_down(self, key):
        # Verify only a long-held light already received via WM_INPUT. Never discover new keys here.
        if not self.available or not self.target or self.light is None or key>=0x200:
            return None
        scan=(key&0xff) | (0xe000 if key&0x100 else 0)
        vk=self.api.MapVirtualKeyW(scan,3)
        if not vk:return None
        return bool(self.api.GetAsyncKeyState(vk) & 0x8000)

    def bind(self, target=None):
        if not self.available or (self.target==target and (not target or (not self.needs_refresh and self.registered(target)))):
            return False
        self.mouse_motion = False
        self.read_errors = 0
        flags = self.INPUTSINK if target else self.REMOVE
        devices = (Device*2)(Device(1, 6, flags, target), Device(1, 2, flags, target))
        ok = self.api.RegisterRawInputDevices(devices, 2, c.sizeof(Device))
        if self.target:
            QApplication.instance().removeNativeEventFilter(self)
        self.target = target if ok else None
        if self.target:
            QApplication.instance().installNativeEventFilter(self)
        return True

    def read(self, handle, command, packet):
        size = w.UINT(c.sizeof(packet))
        return self.api.GetRawInputData(handle, command, c.byref(packet), c.byref(size), c.sizeof(Header)) == c.sizeof(packet)

    @staticmethod
    def key_position(position, flags):
        if not 0 < position < 128:
            return None
        prefix = 0x200 if flags & 4 else 0x100 if flags & 2 else 0
        return position | prefix, not bool(flags & 1)

    def nativeEventFilter(self, event_type, message):
        if self.target and event_type == b'windows_generic_MSG':
            msg = w.MSG.from_address(int(message))
            if msg.message == self.WM_INPUT and msg.hWnd == self.target:
                if self.read(msg.lParam, self.RID_HEADER, self.header):
                    if self.header.kind == 1:
                        if self.light is None:
                            self.notify('typing')
                        else:
                            packet = PositionPacket()
                            try:
                                if not self.read(msg.lParam, self.RID_INPUT, packet):
                                    self.read_errors = min(3,self.read_errors+1)
                                    return False, 0
                                self.read_errors = 0
                                switch = self.key_position(packet.position, packet.flags)
                            finally:
                                c.memset(c.byref(packet), 0, c.sizeof(packet))
                            if switch is not None:
                                self.light(*switch)
                    elif self.header.kind == 0 and self.read(msg.lParam, self.RID_INPUT, self.mouse):
                        # Games can lock the pointer. Coalesce relative movement to one flag per tick.
                        if not self.mouse.flags & 1 and (self.mouse.dx or self.mouse.dy):
                            self.mouse_motion = True
                        if self.mouse.buttons & 0x15:
                            self.notify('click')
                        elif self.mouse.buttons & 0xc00:
                            self.notify('wheel')
                elif self.light is not None:
                    self.read_errors = min(3,self.read_errors+1)
        return False, 0
