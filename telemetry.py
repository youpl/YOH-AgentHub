"""Optional, local-only Claude Code transcript aggregation. Never returns prompt text."""
from __future__ import annotations
from datetime import datetime
import json
from pathlib import Path
import time

MAX_FILES = 400
MAX_BYTES = 16 * 1024 * 1024
MAX_LINE = 1024 * 1024

def count(v):
    return v if type(v) is int and v >= 0 else None

class ClaudeTelemetry:
    def __init__(self, path: Path):
        self.path=path.resolve()
        self.cache={}
    def _read(self,path,meta):
        stamp=(meta.st_mtime_ns,meta.st_size)
        if path in self.cache and self.cache[path][0]==stamp:
            return self.cache[path][1]
        rows=[]
        with path.open("rb") as f:
            if meta.st_size>MAX_BYTES:
                f.seek(-MAX_BYTES,2);f.readline(MAX_LINE)
            while line:=f.readline(MAX_LINE):
                if len(line)>=MAX_LINE and not line.endswith(b"\n"):
                    while (part:=f.readline(MAX_LINE)) and not part.endswith(b"\n"):pass
                    continue
                try:
                    e=json.loads(line)
                    if e.get("type")!="assistant":continue
                    m=e.get("message",{})
                    u=m.get("usage")
                    if not isinstance(u,dict):continue
                    ts=datetime.fromisoformat(e["timestamp"].replace("Z","+00:00")).timestamp()
                    ident=m.get("id")
                    if not isinstance(ident,str) or not ident:continue
                    model=m.get("model")
                    if not isinstance(model,str) or len(model)>100: model="unknown"
                    # Subagent ID is local; do not expose transcript name or path.
                    agent="Subagent" if "subagents" in path.parts else "Main session"
                    rows.append((ident,ts,agent,model,*(count(u.get(k)) for k in (
                        "input_tokens","output_tokens","cache_read_input_tokens","cache_creation_input_tokens"))))
                except (ValueError,TypeError,KeyError,AttributeError,OverflowError):continue
        self.cache[path]=(stamp,rows)
        return rows
    def snapshot(self):
        now=time.time(); cut=now-604800; candidates=[]
        try:
            for path in self.path.rglob("*.jsonl"):
                if path.is_symlink() or not path.resolve().is_relative_to(self.path):continue
                try:
                    m=path.stat()
                    if m.st_mtime>=cut:candidates.append((m.st_mtime,path,m))
                except OSError:continue
        except OSError:pass
        chosen=sorted(candidates,key=lambda x:x[0],reverse=True)[:MAX_FILES]
        keep={p for _,p,_ in chosen}
        self.cache={p:v for p,v in self.cache.items() if p in keep}
        distinct={}
        incomplete=len(candidates)>MAX_FILES
        for _,path,meta in chosen:
            incomplete |= meta.st_size>MAX_BYTES
            try:
                for row in self._read(path,meta):
                    if row[1]<cut or row[1]>now+300:continue
                    # Repeated streaming snapshots: keep the one with greatest known total.
                    if row[0] not in distinct or sum(x or 0 for x in row[4:]) > sum(x or 0 for x in distinct[row[0]][4:]):
                        distinct[row[0]]=row
            except OSError:incomplete=True
        windows={}
        for label,seconds in (("5h",18000),("7d",604800)):
            groups={}
            for _,ts,agent,model,*counts in distinct.values():
                if ts<now-seconds:continue
                key=(agent,model)
                row=groups.setdefault(key,dict(agent=agent,model=model,messages=0,input=None,output=None,cache_read=None,cache_write=None))
                row["messages"]+=1
                for field,v in zip(("input","output","cache_read","cache_write"),counts):
                    if v is not None:row[field]=(row[field] or 0)+v
            windows[label]=list(groups.values())
        return dict(windows=windows,partial=incomplete,files=len(chosen))
