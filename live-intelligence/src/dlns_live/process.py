"""What the launcher and the analyzer need from the operating system.

macOS and Linux have process groups and signals. Windows has neither in that form: a program is
asked to stop with a console Ctrl-Break, a child does not notice that its parent is gone, and
what a killed program had started goes on running unless a job object ends it.
"""

from __future__ import annotations

import contextlib
import os
import signal
import subprocess
import sys
import threading
import time
from collections.abc import Callable

WINDOWS = sys.platform == "win32"
CLOSE_WAIT_S = 4.0  # Windows gives a program 5 s at most when its console window is closed
_interrupted = threading.Event()  # Windows: a stop was asked for already
_on_break = None
_job: int | None = None  # Windows: closed by the system when this process ends, however it ends


def start(cmd: list[str]) -> subprocess.Popen:
    """Start a program that a Ctrl-C in this console does not reach."""
    if WINDOWS:
        return subprocess.Popen(cmd, creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    return subprocess.Popen(cmd, start_new_session=True)


def ask_to_stop(child: subprocess.Popen) -> None:
    """As by Ctrl-C. A new process group on Windows ignores Ctrl-C, but not Ctrl-Break."""
    with contextlib.suppress(OSError):
        os.kill(child.pid, signal.CTRL_BREAK_EVENT if WINDOWS else signal.SIGINT)


def kill_tree(child: subprocess.Popen) -> None:
    """End a child made by `start` and what it started. On Windows the interpreter of a virtual
    environment is itself a child of `python.exe`, so ending only the child is not enough."""
    if not WINDOWS:
        with contextlib.suppress(OSError):
            os.killpg(child.pid, signal.SIGKILL)
        return
    if child.poll() is None:
        with contextlib.suppress(OSError, subprocess.SubprocessError):
            subprocess.run(
                ["taskkill", "/F", "/T", "/PID", str(child.pid)], capture_output=True, timeout=10
            )
    with contextlib.suppress(OSError):
        child.kill()


def interrupt_self() -> None:
    """Ctrl-C to this process, from any of its threads."""
    if WINDOWS:  # os.kill would end the process there, without any clean-up
        signal.raise_signal(signal.SIGINT)
    else:
        os.kill(os.getpid(), signal.SIGINT)


def stop_signals() -> list[signal.Signals]:
    """Signals other than Ctrl-C that ask a program to end; Ctrl-Break also stands for a closed
    console window on Windows."""
    names = ("SIGTERM", "SIGBREAK") if WINDOWS else ("SIGTERM", "SIGHUP")
    found = [getattr(signal, n) for n in names if hasattr(signal, n)]
    return [s for s in found if signal.getsignal(s) != signal.SIG_IGN]  # ignored under nohup


def take_children_along() -> None:
    """Windows: whatever this process starts from now on (ffmpeg) ends when it ends. Elsewhere
    the launcher ends the process group."""
    global _job
    if not WINDOWS or _job is not None:
        return
    import ctypes
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_int64),
            ("PerJobUserTimeLimit", ctypes.c_int64),
            ("LimitFlags", w.DWORD),
            ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t),
            ("ActiveProcessLimit", w.DWORD),
            ("Affinity", ctypes.c_size_t),
            ("PriorityClass", w.DWORD),
            ("SchedulingClass", w.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("Basic", Basic),
            ("IoInfo", ctypes.c_uint64 * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t),
            ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t),
            ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.CreateJobObjectW.restype = w.HANDLE
    k.CreateJobObjectW.argtypes = [ctypes.c_void_p, w.LPCWSTR]
    k.SetInformationJobObject.argtypes = [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]
    k.GetCurrentProcess.restype = w.HANDLE
    k.AssignProcessToJobObject.argtypes = [w.HANDLE, w.HANDLE]
    job = k.CreateJobObjectW(None, None)
    info = Extended()
    info.Basic.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if (
        job
        and k.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        and k.AssignProcessToJobObject(job, k.GetCurrentProcess())
    ):
        _job = job  # never closed here: that would end this process too
    else:
        print("warning: ffmpeg may go on running if the analyzer is killed", flush=True)


def _parent_watch(pid: int) -> Callable[[], bool]:
    """A function that says whether process `pid`, which started this one, still runs."""
    if not WINDOWS:
        return lambda: os.getppid() == pid
    import ctypes
    from ctypes import wintypes as w

    k = ctypes.WinDLL("kernel32", use_last_error=True)
    k.OpenProcess.restype = w.HANDLE
    k.OpenProcess.argtypes = [w.DWORD, w.BOOL, w.DWORD]
    k.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    # Held open: a process ID is given to another process once nothing refers to it.
    handle = k.OpenProcess(0x00100000, False, pid)  # SYNCHRONIZE
    return lambda: bool(handle) and k.WaitForSingleObject(handle, 0) == 0x102  # WAIT_TIMEOUT


def stop_with_parent(parent: int, poll_s: float = 1.0, wait_s: float = 10.0) -> None:
    """A launcher that was killed cannot stop its analyzer, which would go on holding the
    camera, the port and the session: end as by Ctrl-C, or at once if that does not work."""
    running = _parent_watch(parent)
    while running():
        time.sleep(poll_s)
    if not _interrupted.is_set():  # a second Ctrl-C would cut the clean-up short
        interrupt_self()
    with contextlib.suppress(Exception):  # the output may have gone with the launcher
        print("the launcher is gone: stopping", flush=True)
    time.sleep(wait_s)
    os._exit(1)


def _break_as_ctrl_c() -> None:
    """Take Ctrl-Break, and a console window that is closed, as Ctrl-C. Python's own SIGBREAK
    handler would not do: it cannot wake a main thread that sleeps or waits."""
    global _on_break
    import ctypes
    from ctypes import wintypes as w

    @ctypes.WINFUNCTYPE(w.BOOL, w.DWORD)
    def on_event(event: int) -> bool:  # called on a thread of its own
        if event == 0:
            return False  # Ctrl-C itself: Python handles it
        _interrupted.set()
        signal.raise_signal(signal.SIGINT)
        if event != 1:
            # The system ends the process when this returns. In a virtual environment it may
            # end it sooner, with the `python.exe` above it: every frame is stored already.
            time.sleep(CLOSE_WAIT_S)
        return True

    _on_break = on_event  # must outlive this call
    ctypes.WinDLL("kernel32").SetConsoleCtrlHandler(on_event, True)


def follow_parent(parent: int | None = None) -> None:
    """For a program started by `start`: end on Ctrl-C, on Ctrl-Break and with process `parent`
    (by default the one that started this one; on Windows that is not the launcher itself when
    Python runs from a virtual environment, so the launcher gives its own ID)."""
    # A launcher in the background (`nohup … &`) hands down an ignored SIGINT, which is how it
    # asks this process to end: it then waited 10 s and killed it.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    if WINDOWS:
        _break_as_ctrl_c()
    threading.Thread(target=stop_with_parent, args=(parent or os.getppid(),), daemon=True).start()


def plain_output() -> None:
    """A Windows console or log file may not know a character (a team name): print `?` then,
    instead of failing."""
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, ValueError):
            stream.reconfigure(errors="replace")
