"""004: single-process, deny-by-default local capability broker.

The model can propose only an identifier. Approval and execution belong to the
operator and classical runtime. The same-UID host and its installed applications
are trusted; this is not an OS sandbox.
"""
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import stat
import subprocess
import threading
import time
from types import MappingProxyType

SCHEMA="jarvis.operation.v1"
TTL=60
MAX_PENDING=16
MAX_LEDGER=8*1024*1024
MAX_RECORD=64*1024
CAPABILITIES=MappingProxyType({
    "system_snapshot":"Read CPU, RAM and GPU measurements",
    "disk_home":"Read home filesystem capacity",
    "uptime":"Read Linux system uptime",
    "process_list":"List up to 32 process names and PIDs (no command lines)",
    "launch_calculator":"Launch GNOME Calculator",
    "launch_terminal":"Launch GNOME Terminal (no command arguments)",
    "launch_blender":"Launch Blender (no file or command arguments)",
    "open_home":"Open home directory in Nautilus",
    "open_documents":"Open Documents directory in Nautilus",
    "open_downloads":"Open Downloads directory in Nautilus",
})
APPS=MappingProxyType({
    "launch_calculator":"/usr/bin/gnome-calculator",
    "launch_terminal":"/usr/bin/gnome-terminal",
    "launch_blender":"/usr/bin/blender",
})
DIRECTORIES=MappingProxyType({"open_home":"","open_documents":"Documents","open_downloads":"Downloads"})

def canonical(obj):
    return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True,allow_nan=False).encode("utf-8")

def seal(obj):
    return {**obj,"sha256":hashlib.sha256(canonical(obj)).hexdigest()}

def verify(record):
    if not isinstance(record,dict) or "sha256" not in record:
        return False
    return seal({k:v for k,v in record.items() if k!="sha256"})==record

def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()

class Audit:
    def __init__(self,path):
        self.path=Path(path)

    def _open(self,flags):
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        fd=os.open(self.path,flags|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
        st=os.fstat(fd)
        if not stat.S_ISREG(st.st_mode) or st.st_uid!=os.getuid() or st.st_mode&0o077 or st.st_nlink!=1:
            os.close(fd)
            raise OSError("Unsafe audit file")
        return fd

    def append(self,record,*,reserve=False):
        data=canonical(record)+b"\n"
        if len(data)>MAX_RECORD:
            raise OSError("Audit record too large")
        fd=self._open(os.O_WRONLY|os.O_APPEND|os.O_CREAT)
        try:
            if os.fstat(fd).st_size+len(data)+(MAX_RECORD if reserve else 0)>MAX_LEDGER:
                raise OSError("Audit full; archive the ledger with server stopped")
            if os.write(fd,data)!=len(data):
                raise OSError("Short audit write")
            os.fsync(fd)
        finally:
            os.close(fd)

    def recent(self):
        try:
            fd=self._open(os.O_RDONLY)
        except FileNotFoundError:
            return []
        with os.fdopen(fd,"rb") as stream:
            data=stream.read(MAX_LEDGER+1)
        if len(data)>MAX_LEDGER or (data and not data.endswith(b"\n")):
            raise OSError("Invalid audit ledger")
        rows=[json.loads(line) for line in data.splitlines()]
        if not all(verify(row) for row in rows):
            raise OSError("Audit checksum mismatch")
        return rows[-20:]

class Desktop:
    def __init__(self):
        self.children=[]

    def target(self,capability):
        if capability in APPS:
            return {"executable":APPS[capability],"arguments":[]}
        if capability in DIRECTORIES:
            path=Path.home()/DIRECTORIES[capability]
            # Fixed aliases only; reject symlinked components, including home.
            if not path.is_absolute() or path.resolve(strict=True)!=path:
                raise ValueError("Directory alias must resolve without symlinks")
            st=path.stat()
            if not stat.S_ISDIR(st.st_mode):
                raise ValueError("Directory unavailable")
            return {"executable":"/usr/bin/nautilus","arguments":["--",str(path)],
                    "directory_identity":[st.st_dev,st.st_ino]}
        return {"scope":"home filesystem" if capability=="disk_home" else "local system"}

    def execute(self,capability,target):
        # Reconstruct target from the fixed catalogue, never from model input.
        if self.target(capability)!=target:
            raise ValueError("Approved target changed")
        if capability=="system_snapshot":
            from . import context
            return {"status":"OBSERVED","data":context.snapshot()}
        if capability=="disk_home":
            d=shutil.disk_usage(Path.home())
            return {"status":"OBSERVED","data":{"total_bytes":d.total,"used_bytes":d.used,"free_bytes":d.free}}
        if capability=="uptime":
            with open("/proc/uptime",encoding="ascii") as f:
                seconds=float(f.read(128).split()[0])
            return {"status":"OBSERVED","data":{"uptime_seconds":seconds}}
        if capability=="process_list":
            rows=[]
            scanned=0
            truncated=False
            with os.scandir("/proc") as entries:
                for entry in entries:
                    if scanned>=4096:
                        truncated=True
                        break
                    scanned+=1
                    if not entry.name.isascii() or not entry.name.isdecimal():
                        continue
                    if len(rows)>=32:
                        truncated=True
                        break
                    try:
                        with open("/proc/"+entry.name+"/comm","rb") as f:
                            name=f.read(256).decode("utf-8","replace").strip()
                        rows.append({"pid":int(entry.name),"name":name})
                    except OSError:
                        continue
            return {"status":"OBSERVED","data":{"processes":sorted(rows,key=lambda r:r["pid"]),"truncated":truncated}}
        if capability not in APPS and capability not in DIRECTORIES:
            raise ValueError("Unknown capability")
        self.children=[p for p in self.children if p.poll() is None]
        if len(self.children)>=8:
            raise RuntimeError("Desktop launch limit reached")
        exe=target["executable"]
        if not os.path.isfile(exe) or not os.access(exe,os.X_OK):
            raise OSError("Approved application is not installed")
        p=subprocess.Popen([exe,*target["arguments"]],shell=False,stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,
                           start_new_session=True,close_fds=True)
        code=p.poll()
        if code is None:
            self.children.append(p)
        return {"status":"SPAWNED" if code is None else "EXITED",
                "data":{"pid":p.pid,"exit_code":code,"window_verified":False}}

class Broker:
    def __init__(self,audit,desktop=None,clock=time.monotonic):
        self.audit=audit
        self.desktop=Desktop() if desktop is None else desktop
        self.clock=clock
        self.lock=threading.RLock()
        self.enabled=False
        self.allowed=frozenset()
        self.revision=0
        self.pending={}

    def _record(self,op_id,capability,disposition,**details):
        record=seal({"schema":SCHEMA,"operation_id":op_id,"capability":capability,
                     "disposition":disposition,"policy_revision":self.revision,
                     "timestamp_utc":now(),**details})
        self.audit.append(record,reserve=disposition=="STARTED")
        return record

    def status(self):
        with self.lock:
            return {"enabled":self.enabled,"allowed":sorted(self.allowed),"revision":self.revision,
                    "catalogue":dict(CAPABILITIES)}

    def configure(self,enabled,allowed,revision):
        if type(enabled) is not bool or type(revision) is not int or not isinstance(allowed,list) or len(allowed)>len(CAPABILITIES):
            raise ValueError("Invalid policy")
        if any(not isinstance(x,str) or x not in CAPABILITIES for x in allowed) or len(set(allowed))!=len(allowed):
            raise ValueError("Invalid capability list")
        with self.lock:
            # A stale enable must never undo a later revocation. Disable always wins.
            if enabled and revision!=self.revision:
                raise ValueError("Stale operation policy")
            self.enabled=enabled
            self.allowed=frozenset(allowed) if enabled else frozenset()
            self.revision+=1
            # Revocation is immediate for not-yet-started operations.
            revoked=list(self.pending.values())
            self.pending.clear()
            for p in revoked:
                self._record(p["operation_id"],p["capability"],"REVOKED",target=p["target"])
            return self.status()

    def propose(self,capability,revision):
        if not isinstance(capability,str) or capability not in CAPABILITIES or type(revision) is not int:
            raise ValueError("Invalid operation proposal")
        with self.lock:
            for token,p in list(self.pending.items()):
                if p["deadline"]<=self.clock():
                    self._record(p["operation_id"],p["capability"],"DENIED",reason="Expired",target=p["target"])
                    del self.pending[token]
            op_id=secrets.token_hex(16)
            if revision!=self.revision or not self.enabled or capability not in self.allowed:
                return {"receipt":self._record(op_id,capability,"DENIED",reason="Policy disabled, stale or not allowed")}
            if len(self.pending)>=MAX_PENDING:
                return {"receipt":self._record(op_id,capability,"DENIED",reason="Pending operation limit")}
            try:
                target=self.desktop.target(capability)
            except (OSError,ValueError,RuntimeError):
                return {"receipt":self._record(op_id,capability,"DENIED",reason="Target unavailable")}
            token=secrets.token_urlsafe(32)
            proposal={"operation_id":op_id,"capability":capability,"target":target,
                      "revision":self.revision,"deadline":self.clock()+TTL}
            receipt=self._record(op_id,capability,"AWAITING_APPROVAL",target=target)
            self.pending[token]=proposal
            return {"receipt":receipt,"approval_token":token,"expires_in_seconds":TTL}

    def decide(self,token,approve):
        if not isinstance(token,str) or len(token)!=43 or type(approve) is not bool:
            raise ValueError("Invalid approval")
        with self.lock:
            p=self.pending.pop(token,None)
            if p is None:
                raise ValueError("Unknown, revoked or consumed approval")
            op_id,capability,target=p["operation_id"],p["capability"],p["target"]
            if not approve:
                return self._record(op_id,capability,"REJECTED",target=target)
            if (self.clock()>=p["deadline"] or p["revision"]!=self.revision
                    or not self.enabled or capability not in self.allowed):
                return self._record(op_id,capability,"DENIED",reason="Expired or revoked",target=target)
            # Durable STARTED before side effects; token is already consumed.
            self._record(op_id,capability,"STARTED",target=target)
            try:
                outcome=self.desktop.execute(capability,target)
            except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as exc:
                return self._record(op_id,capability,"FAILED",target=target,error=type(exc).__name__)
            return self._record(op_id,capability,outcome["status"],target=target,data=outcome["data"])

    def ledger(self):
        with self.lock:
            return self.audit.recent()
