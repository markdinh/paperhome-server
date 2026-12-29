"""Read-only view of locally recorded Tizen telemetry, in local time."""
from runtime import BASE, TZ
from runtime import DIAGNOSTIC_LOG as LOG
from collections import deque
from datetime import datetime, timedelta
import gzip
import json
import math
from pathlib import Path
import re
from zoneinfo import ZoneInfo

LINE = re.compile(r"^(\S+Z) (v[\d.]+) (.+)$")
POWER = {"NO_CHARGER":"On battery", "AC_CHARGER":"AC connected",
         "USB_CHARGER":"USB connected", "WIRELESS_CHARGER":"Wireless power"}
# Keep diagnostic details narrow. Never return app controls, request URLs or payloads.
SAFE = ("CYCLE OUTCOME ", "CACHE PAINT", "Cached dashboard restored", "SLEEP FALLBACK", "EXPLICIT SLEEP ERROR", "APPLICATION START", "BATTERY CHECK ", "UPDATE CYCLE START", "REFRESH PATH ",
        "Dashboard updated successfully", "Dashboard server unreachable", "DASHBOARD PAINT",
        "EXPLICIT SLEEP REQUEST", "CLOCK WRITE ", "DRIFT ", "CYCLE {", "DISPLAY layout=",
        "Verified future wake pairs:", "NEXT UPDATE:", "CLOCK POLICY", "WARNING: Image cache failed",
        "Dashboard cached locally", "Dashboard cache unchanged", "WAKE PLAN accepted")


def records(path, since):
    remaining = 8 * 1024 * 1024
    lines = []
    for suffix in ["", ".1"] + [f".{n}.gz" for n in range(1, 15)]:
        file = path.with_name(path.name + suffix)
        try:
            with (gzip.open if suffix.endswith(".gz") else open)(file, "rb") as stream:
                if not suffix.endswith(".gz"):
                    stream.seek(max(0, file.stat().st_size - remaining))
                raw = stream.read(remaining)
        except FileNotFoundError:
            continue
        except (gzip.BadGzipFile, EOFError):
            continue
        remaining -= len(raw)
        prior=len(lines)
        for row in raw.decode(errors="replace").splitlines():
            if len(row)>4096:
                continue
            m = LINE.match(row)
            if not m or not m[3].startswith(SAFE):
                continue
            try:
                at = datetime.fromisoformat(m[1].replace("Z","+00:00")).astimezone(TZ)
            except ValueError:
                continue
            if at >= since:
                lines.append((at, m[2], m[3]))
        # Earlier rotations precede current entries even at identical timestamps.
        lines=lines[prior:]+lines[:prior]
        if not remaining:
            break
    return sorted(lines, key=lambda r:r[0])


def number(v):
    return type(v) in (int,float) and abs(v)<10**14 and math.isfinite(v)


def offset(ms):
    if not number(ms):
        return "—"
    sec = round(abs(ms)/1000, 1)
    duration = f"{int(sec//60)}m {sec%60:.1f}s" if sec>=60 else f"{sec:.1f}s"
    return duration + (" fast" if ms>0 else " slow" if ms<0 else "")


def snapshot(path=LOG, now=None, grace=10):
    now = now or datetime.now(TZ)
    since = (now-timedelta(days=13)).replace(hour=0,minute=0,second=0,microsecond=0)
    samples, cycles, events = [], [], deque(maxlen=80)
    plan, planned_at, verified, last_write = [], None, False, None
    cache_issue = False
    current = None
    for at, version, msg in records(path,since):
        if at>now+timedelta(minutes=2):
            continue
        if current is None or msg.startswith("APPLICATION START") or (
                msg.startswith("UPDATE CYCLE START") and current.get("began")):
            current = dict(start=at,version=version,paint=None,success=False,
                           sleep=None,scheduled=None,drift=None,error=None,source=None)
            cycles.append(current)
        try:
            obj=json.loads(msg[msg.index("{"):]) if "{" in msg else {}
        except (ValueError,RecursionError):
            continue
        if not isinstance(obj,dict):
            continue
        if msg.startswith("BATTERY CHECK"):
            pct=obj.get("percent")
            if not number(pct) or not 0<=pct<=100:
                continue
            source=POWER.get(str(obj.get("powerSource")),"Power unknown")
            samples.append(dict(at=at,pct=pct,source=source))
            current["pct"]=pct
            msg=f"Battery {pct}% · {source}"
        elif msg.startswith("UPDATE CYCLE START"):
            current["began"]=True
        elif msg.startswith("CYCLE OUTCOME "):
            current["result"]=obj.get("result")
            current["image"]=obj.get("image")
            current["timing"]={k:obj[k] for k in ("initMs","prepareMs","downloadMs","decodeMs","settleMs","awakeMs") if number(obj.get(k))}
        elif msg.startswith("CACHE PAINT"):
            current["cached"]=True
        elif msg.startswith(("EXPLICIT SLEEP ERROR","SLEEP FALLBACK")):
            current["fallback"]=True
        elif msg.startswith("DRIFT "):
            if number(obj.get("errorMs")):
                current["prediction_error"]=abs(obj["errorMs"])/1000
            if obj.get("learned") and number(obj.get("gainMs")) and number(obj.get("elapsedSeconds")) and obj["elapsedSeconds"]>0:
                current["gain"]=obj["gainMs"]*3.6/obj["elapsedSeconds"]
            current["drift"]=offset(obj.get("offsetMs"))
            if number(obj.get("offsetMs")):
                current["seconds"]=obj["offsetMs"]/1000
            if number(obj.get("errorMs")):
                current["error"]=f'{abs(obj["errorMs"])/1000:.2f}s'
            current["scheduled"]=obj.get("scheduled") is True
        elif msg.startswith("CLOCK WRITE") and obj.get("verified") is True:
            last_write=at
        elif msg.startswith("Dashboard updated successfully"):
            current["success"]=True
        elif msg.startswith("DASHBOARD PAINT"):
            current["paint"]=at
        elif msg.startswith("EXPLICIT SLEEP"):
            current["sleep"]=at
        elif msg.startswith("WARNING: Image cache failed"):
            cache_issue=True
            msg="Offline image cache write failed"
        elif msg.startswith(("Dashboard cached locally","Dashboard cache unchanged")):
            cache_issue=False
        elif msg.startswith("Verified future wake pairs:"):
            current["verified"]=msg.rsplit(" ",1)[-1]
        elif msg.startswith("CYCLE {"):
            current["scheduled"]=obj.get("scheduled") is True
            targets=obj.get("next")
            if isinstance(targets,list) and all(number(t) and 0<t<10**13 for t in targets):
                plan=sorted(set(datetime.fromtimestamp(t/1000,TZ) for t in targets))
                current["targets"]=plan
                planned_at=at
                verified=str(len(plan))==current.get("verified")
        events.append((at,msg[:450]))
    painted=[c for c in cycles if c["success"] and c["paint"]]
    last=painted[-1] if painted else None
    latest=cycles[-1] if cycles else None
    overdue=bool(plan and plan[0]<now-timedelta(minutes=grace) and
                 (not last or last["paint"]<plan[0]-timedelta(minutes=3)))
    history=[]
    for i in range(14):
        day=now.date()-timedelta(days=i)
        rows=[c for c in cycles if c["start"].date()==day]
        if rows:
            history.append((day,rows[::-1]))
    if cycles:
        since=max(since,min(now-timedelta(days=1),cycles[0]["start"].replace(hour=0,minute=0,second=0,microsecond=0)))
    baseline=None
    charges=[]
    previous=None
    for sample in samples:
        if sample["source"]!="On battery":
            if previous is None or previous["source"]!=sample["source"]:
                charges.append((sample["at"],sample["source"]))
            baseline=None
        elif previous and sample["pct"]>previous["pct"]:
            charges.append((sample["at"],"Charge increase observed"))
            baseline=sample
        elif not baseline or sample["at"]-previous["at"]>timedelta(hours=26):
            baseline=sample
        previous=sample
        sample["x"]=round(10+300*(sample["at"]-since).total_seconds()/(now-since).total_seconds(),2)
        sample["y"]=110-sample["pct"]
    rate=None
    if baseline:
        hours=(samples[-1]["at"]-baseline["at"]).total_seconds()/3600
        loss=baseline["pct"]-samples[-1]["pct"]
        if hours>=24 and loss>0:
            rate=round(loss*24/hours,1)
    drift=[c for c in cycles if "seconds" in c]
    scale=max([60]+[math.ceil(abs(c["seconds"])/60)*60 for c in drift])
    for c in drift:
        c["x"]=round(10+300*(c["start"]-since).total_seconds()/(now-since).total_seconds(),2)
        c["y"]=round(110-100*abs(c["seconds"])/scale,2)
    from efficiency import source_warnings
    from reliability import freshness
    return dict(cycles=cycles,freshness=freshness(BASE,now), source_warnings=source_warnings(BASE,now), drift=drift,scale=scale//60,now=now,since=since,last=last,latest=latest,history=history,
                samples=samples,charges=charges[::-1],rate=rate,baseline=baseline,
                events=list(reversed(events)),cache_issue=cache_issue,overdue=overdue,
                wake_deadline=plan[0]+timedelta(minutes=grace) if plan else None,
                plan=[t for t in plan if t>now],planned_at=planned_at,
                verified=verified,last_write=last_write)
