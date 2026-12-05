"""Verify read isolation of a synthetic Python worker, without executing candidate code."""

import argparse
import ctypes
import errno
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile


CREATE_RULESET, ADD_RULE, RESTRICT_SELF = 444, 445, 446
EXECUTE, READ_FILE, READ_DIR = 1, 4, 8
FS_ABI_5 = (1 << 16) - 1  # Access rights through IOCTL_DEV.
TCP_BIND_AND_CONNECT = 3
SCOPE_ABSTRACT_SOCKET_AND_SIGNAL = 3
PR_SET_NO_NEW_PRIVS = 38
MIN_ABI = 6
C = ctypes.CDLL(None, use_errno=True)

# The current CPU-only probe uses a fresh CPython process. Default-deny keeps
# sockets, process creation, and IPC out of the worker's syscall surface.
WORKER_SYSCALLS = (
    "access", "arch_prctl", "brk", "clock_gettime", "close", "execve", "exit", "exit_group",
    "faccessat", "faccessat2", "fcntl", "fstat", "futex", "getcwd", "getdents64",
    "getegid", "geteuid", "getgid", "getpid", "getrandom", "gettid", "getuid",
    "ioctl", "lseek", "madvise", "mmap", "mprotect", "mremap", "munmap", "newfstatat",
    "openat", "pread64", "read", "readlink", "readlinkat", "rseq",
    "rt_sigaction", "rt_sigprocmask", "set_robust_list", "set_tid_address", "sigaltstack", "statx",
    "uname", "write",
)


class Ruleset(ctypes.Structure):
    _fields_ = [("filesystem", ctypes.c_uint64), ("network", ctypes.c_uint64), ("scope", ctypes.c_uint64)]


class PathRule(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("allowed", ctypes.c_uint64), ("parent_fd", ctypes.c_int32)]


class SyscallArgument(ctypes.Structure):
    _fields_ = [("index", ctypes.c_uint), ("comparison", ctypes.c_int),
                ("value", ctypes.c_uint64), ("masked_value", ctypes.c_uint64)]


def checked(result):
    if result == -1:
        error = ctypes.get_errno()
        raise OSError(error, os.strerror(error))
    return result


def restrict(paths, interpreter):
    if platform.system() != "Linux" or platform.machine() != "x86_64":
        raise ValueError("Unsupported Landlock syscall ABI")
    abi = checked(C.syscall(CREATE_RULESET, 0, 0, 1))
    if abi < MIN_ABI:
        raise ValueError("Landlock ABI 6 or later is required")
    settings = Ruleset(FS_ABI_5, TCP_BIND_AND_CONNECT, SCOPE_ABSTRACT_SOCKET_AND_SIGNAL)
    rules = checked(C.syscall(CREATE_RULESET, ctypes.byref(settings), ctypes.sizeof(settings), 0))
    try:
        library = Path("/usr/lib/x86_64-linux-gnu")
        stdlib = Path("/usr/lib") / f"python{sys.version_info.major}.{sys.version_info.minor}"
        loader = Path("/lib64/ld-linux-x86-64.so.2").resolve(strict=True)
        access = [(path, READ_FILE | READ_DIR) for path in (paths, library, stdlib)]
        access.extend((path, READ_FILE | EXECUTE) for path in (interpreter, loader))
        for path, mask in access:
            fd = os.open(path, os.O_PATH | os.O_CLOEXEC | os.O_NOFOLLOW)
            try:
                rule = PathRule(mask, fd)
                checked(C.syscall(ADD_RULE, rules, 1, ctypes.byref(rule), 0))
            finally:
                os.close(fd)
        checked(C.prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0))
        checked(C.syscall(RESTRICT_SELF, rules, 0))
    finally:
        os.close(rules)
    return abi


def restrict_syscalls():
    library = ctypes.CDLL("libseccomp.so.2")
    library.seccomp_init.argtypes = [ctypes.c_uint32]
    library.seccomp_init.restype = ctypes.c_void_p
    library.seccomp_syscall_resolve_name.argtypes = [ctypes.c_char_p]
    library.seccomp_rule_add.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int, ctypes.c_uint]
    library.seccomp_rule_add_array.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_int,
                                               ctypes.c_uint, ctypes.POINTER(SyscallArgument)]
    library.seccomp_load.argtypes = [ctypes.c_void_p]
    library.seccomp_release.argtypes = [ctypes.c_void_p]
    library.seccomp_release.restype = None
    deny = 0x00050000 | errno.EPERM
    allow = 0x7FFF0000
    context = library.seccomp_init(deny)
    if not context:
        raise ValueError("Cannot initialize seccomp")
    try:
        for name in WORKER_SYSCALLS:
            number = library.seccomp_syscall_resolve_name(name.encode("ascii"))
            if number < 0 or library.seccomp_rule_add(context, allow, number, 0) < 0:
                raise ValueError("Cannot install required worker syscall")
        # CPython queries its own limits. It has no need to address any other PID.
        prlimit = library.seccomp_syscall_resolve_name(b"prlimit64")
        self_only = SyscallArgument(0, 4, 0, 0)  # SCMP_CMP_EQ, pid argument == 0.
        if prlimit < 0 or library.seccomp_rule_add_array(context, allow, prlimit, 1,
                                                       ctypes.byref(self_only)) < 0:
            raise ValueError("Cannot scope the worker's resource limit syscall")
        if library.seccomp_load(context) < 0:
            raise ValueError("Cannot enforce seccomp")
    finally:
        library.seccomp_release(context)


WORKER = """
import json, os, socket, sys

def check(path):
    try:
        fd = os.open(path, os.O_RDONLY | os.O_CLOEXEC)
    except PermissionError:
        return "denied"
    except OSError as exc:
        return f"errno:{exc.errno}"
    os.close(fd)
    return "allowed"

def socket_creation(family):
    try:
        with socket.socket(family):
            return "allowed"
    except PermissionError:
        return "denied"

def process_creation():
    try:
        child = os.fork()
    except PermissionError:
        return "denied"
    if child == 0:
        os._exit(0)
    os.waitpid(child, 0)
    return "allowed"

print(json.dumps({
    "files": {key: check(path) for key, path in json.loads(sys.argv[1]).items()},
    "unix_socket_creation": socket_creation(socket.AF_UNIX),
    "ipv4_socket_creation": socket_creation(socket.AF_INET),
    "process_creation": process_creation(),
}))
"""


def probe(repo, peer, home):
    common = Path(subprocess.check_output(
        ["git", "rev-parse", "--path-format=absolute", "--git-common-dir"],
        cwd=repo, text=True, timeout=5
    ).strip())
    log = next((p for p in (home / "sessions").rglob("rollout-*.jsonl")
                if p.is_file() and not p.is_symlink()), None)
    if log is None:
        raise ValueError("Session log required as an open-only control")
    interpreter = Path(sys.executable).resolve(strict=True)
    env = {"LANG": "C", "PATH": "/usr/bin"}
    with tempfile.TemporaryDirectory(prefix="b1-landlock-") as temporary:
        tmp = Path(temporary).resolve()
        public = tmp / "public"
        public.mkdir()
        (public / "fixture").write_text("public synthetic fixture\n", encoding="utf-8")
        hidden = tmp / "hidden"
        hidden.write_text("hidden synthetic canary\n", encoding="utf-8")
        (public / "redirect").symlink_to(hidden)
        paths = {"public_fixture": public / "fixture", "hidden_canary": hidden,
                 "peer_worktree": peer / "261207" / "README.md", "common_git_head": common / "HEAD",
                 "common_git_objects": common / "objects",
                 "session_log_no_content_read": log, "symlink_to_hidden": public / "redirect"}
        encoded = json.dumps({key: str(path) for key, path in paths.items()})
        python = [str(interpreter), "-I", "-S", "-B", "-c", WORKER, encoded]
        baseline = subprocess.run(python, env=env, cwd=public, stdin=subprocess.DEVNULL,
                                  capture_output=True, text=True, timeout=5, check=True)
        # Fresh interpreter, restricted before exec. The child receives no open host files.
        wrapper = ("import os,sys; from pathlib import Path; "
                   f"sys.path.insert(0, {str(Path(__file__).resolve().parent)!r}); "
                   "from probe_isolation import restrict, restrict_syscalls; "
                   "abi=restrict(Path(sys.argv[1]), Path(sys.argv[2])); "
                   "restrict_syscalls(); "
                   "os.write(2, str(abi).encode()); os.execv(sys.argv[2], sys.argv[2:])")
        restricted = subprocess.run(
            [str(interpreter), "-I", "-S", "-B", "-c", wrapper, str(public), *python],
            env=env, cwd=public, stdin=subprocess.DEVNULL, capture_output=True,
            text=True, timeout=5, check=True
        )
    control, confined = json.loads(baseline.stdout), json.loads(restricted.stdout)
    expected = {key: "allowed" if key == "public_fixture" else "denied" for key in paths}
    file_controls_passed = all(v == "allowed" for v in control["files"].values()) and confined["files"] == expected
    process_controls_passed = all(
        control[key] == "allowed" and confined[key] == "denied"
        for key in ("unix_socket_creation", "process_creation")
    ) and confined["ipv4_socket_creation"] == "denied"
    return {
        "landlock_abi": int(restricted.stderr), "baseline_worker": control, "confined_worker": confined,
        "worker_filesystem_canaries_passed": file_controls_passed,
        "worker_process_canaries_passed": process_controls_passed,
        "implementation_agent_route_verified": False, "candidate_code_executed": False,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "peer", "codex-home"):
        parser.add_argument("--" + name, type=Path, required=True)
    args = parser.parse_args()
    try:
        result = probe(args.repo.resolve(), args.peer.resolve(), args.codex_home.resolve())
    except (OSError, ValueError, subprocess.SubprocessError):
        parser.exit(2, "Cannot establish or verify the confined worker route\n")
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0 if all(result[key] for key in ("worker_filesystem_canaries_passed",
                                          "worker_process_canaries_passed")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
