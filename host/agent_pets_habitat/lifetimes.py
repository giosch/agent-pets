"""Demand-profile visibility; v1 session/pending-work records remain untouched."""
from collections import Counter
from copy import deepcopy
import math
import sys
import time

SUBSTANTIVE={"open","prompt","fork","tool","done","question","approval","tool_error",
             "ready","failure","compact","helper_join","helper_leave","retry","interrupt"}


def awake_time():
    if sys.platform=="darwin":
        # Cross-process, sleep-excluding uptime. Never substitute wall/continuous time.
        return time.clock_gettime_ns(time.CLOCK_UPTIME_RAW)/1_000_000_000
    if sys.platform=="win32":
        from .native_host import awake_windows
        return awake_windows()
    return time.monotonic()  # Linux CLOCK_MONOTONIC excludes suspended time.


def owner_evidence(pid,start):
    from .presence import process_info, dedicated_owner
    info=process_info(pid)
    if info is False or (info and info[2]!=start):return "gone",False
    if info is None:return "unknown",False
    return "alive",dedicated_owner(pid,start,info)


class Lifetimes:
    def __init__(self,epoch,*,clock=awake_time,probe=owner_evidence,ready=300,working=3600):
        self.epoch,self.clock,self.probe=epoch,clock,probe
        self.ready,self.working=ready,working
        self.owners={}

    def prepare(self,owners,force=False):
        now=self.clock()
        for owner in owners:
            if not owner[0] or not owner[1]:continue
            old=self.owners.get(owner)
            if force or not old or now-old[2]>=1:
                self.owners[owner]=(*self.probe(*owner),now)

    def load(self,data,sessions):
        if not isinstance(data,dict) or data.get("epoch")!=self.epoch:
            data={}
        entries=data.get("sessions",{})
        if not isinstance(entries,dict):entries={}
        result={}
        for sid in sessions:
            item=entries.get(sid,{})
            if not isinstance(item,dict):item={}
            stamp=item.get("awake",0)
            if not isinstance(stamp,(int,float)) or not math.isfinite(stamp) or stamp<0:item={}
            result[sid]={"active":item.get("active") is True,"awake":item.get("awake",0),
                         "pid":item.get("pid",0) if type(item.get("pid")) is int else 0,
                         "start":item.get("start","") if isinstance(item.get("start"),str) else "",
                         "shared":item.get("shared") is True,"dedicated":item.get("dedicated") is True,
                         "seen":item.get("seen") is True}
        return {"epoch":self.epoch,"sessions":result}

    def visible(self,evidence,sid):
        return evidence.get("sessions",{}).get(sid,{}).get("active") is True

    def advance(self,sessions,evidence,signal=None,ingress=None):
        result=self.load(deepcopy(evidence),sessions)
        entries=result["sessions"]
        now=self.clock()
        if signal and ingress and signal.kind in SUBSTANTIVE and ingress.get("epoch")==self.epoch:
            sid=f"{signal.source}:{signal.session}"
            session=sessions.get(sid)
            stamp=ingress.get("awake")
            # Replayed old-turn hooks cannot revive a parked pet or reset its clock.
            valid=session and (not signal.turn or signal.turn not in session.previous_turns)
            if valid and isinstance(stamp,(int,float)) and math.isfinite(stamp) and 0<=stamp<=now:
                previous=entries[sid]
                # Do not let out-of-order delivery move its last evidence backwards.
                if stamp>=previous["awake"]:
                    owner=(signal.owner_pid,signal.owner_start)
                    prior=(previous.get("pid"),previous.get("start"))
                    if not owner[0] and self.owners.get(prior,('unknown',False))[0]=='alive':owner=prior
                    entries[sid]={"active":True,"awake":stamp,"pid":owner[0],"start":owner[1],
                        "shared":previous.get("shared",False) if prior==owner else False,
                        "dedicated":previous.get("dedicated",False) if prior==owner else False,"seen":True}
        counts=Counter((e["pid"],e["start"]) for e in entries.values() if e["pid"] and e["start"])
        statuses={}
        gone=set()
        for sid,entry in entries.items():
            owner=entry["pid"],entry["start"]
            if owner[0] and owner[1]:
                if owner not in statuses:statuses[owner]=self.owners.get(owner,('unknown',False))[:2]
                state,dedicated=statuses[owner]
                entry["shared"]=entry["shared"] or counts[owner]>1
                if entry["shared"]:entry["dedicated"]=False
                elif state=='alive' and dedicated:entry['dedicated']=True
                if state=="gone":
                    if entry['dedicated'] and not entry['shared']:gone.add(sid)
                    else:entry.update(active=False,pid=0,start='',dedicated=False)
                    continue
                if entry["active"] and state=="alive" and dedicated and not entry["shared"]:continue
            session=sessions[sid]
            working=(session.base!="idle" or session.calls or session.background or session.waits or session.helpers)
            limit=self.working if working else self.ready
            if now-entry["awake"]>=limit:entry["active"]=False
        for sid in gone:entries.pop(sid,None)
        return result,gone
