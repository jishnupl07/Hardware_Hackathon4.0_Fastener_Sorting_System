from __future__ import annotations
import json, re, os, tempfile, time, time
from pathlib import Path
from datetime import datetime
from threading import RLock
from fastapi import FastAPI, Request, HTTPException, BackgroundTasks
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import uvicorn
from classifier import classify_image
from sender import send_result

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "nut_sorter_data.json"
IMAGES, LOGS, QR_DIR = ROOT/"captured_images", ROOT/"logs", ROOT/"static"/"qr"
for d in (IMAGES, LOGS, QR_DIR): d.mkdir(parents=True, exist_ok=True)
lock = RLock()
DEFAULT_CFG = {"feed_bin":0,"M3":1,"M4":2,"reject":3,"overflow":4}
store = {"products": [], "bin_config": DEFAULT_CFG.copy(), "active_mode":"AUTO",
         "automatic": {"status":"IDLE","sorted":{"M3":0,"M4":0,"REJECT":0,"OVERFLOW":0,"NONE":0}},
         "sequential": None, "batch": None, "history":[]}
machine_cycle_busy = False

def persist():
    fd, tmp = tempfile.mkstemp(prefix="nut_sorter_", suffix=".json", dir=ROOT)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f: json.dump(store,f,indent=2)
        os.replace(tmp, DATA)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

def load():
    global store
    if DATA.exists():
        try:
            saved=json.loads(DATA.read_text(encoding="utf-8"))
            for k in store:
                if k in saved: store[k]=saved[k]
        except Exception as exc:
            print(f"WARNING: data file could not be loaded: {exc}",flush=True)
    if not valid_bins(store["bin_config"]): store["bin_config"]=DEFAULT_CFG.copy()
    if store["active_mode"] not in ("AUTO","SEQUENTIAL","MULTI"): store["active_mode"]="AUTO"
    if store["automatic"].get("status")=="RUNNING": store["automatic"]["status"]="STOPPED"
    if store.get("sequential") and store["sequential"].get("status")=="RUNNING":
        store["sequential"]["status"]="INTERRUPTED"
    if store.get("batch") and store["batch"].get("status")=="RUNNING":
        store["batch"]["status"]="INTERRUPTED"
    persist()

def valid_bins(cfg):
    try:
        vals=[int(cfg[k]) for k in ("feed_bin","M3","M4","reject","overflow")]
        return all(0<=x<=4 for x in vals) and len(set(vals))==5
    except Exception: return False

def now(): return datetime.now().isoformat(timespec="seconds")
def product(pid): return next((p for p in store["products"] if p["id"]==pid),None)
def req_counts(obj): return all(obj["counts"][k]>=obj["requirements"][k] for k in ("M3","M4"))
def totals_batch(batch):
    req={k:sum(x["requirements"][k] for x in batch["kits"]) for k in ("M3","M4")}
    got={k:sum(x["counts"][k] for x in batch["kits"]) for k in ("M3","M4")}
    return {"required":req,"sorted":got,"remaining":{k:max(0,req[k]-got[k]) for k in req}}

def complete_kit(kit, batch_id):
    if kit["status"]=="COMPLETE": return
    kit["status"]="COMPLETE"; kit["completed_at"]=now()
    try:
        import qrcode
        payload={"batch_id":batch_id,"kit_id":kit["kit_id"],"product_id":kit["product_id"],
                 "product_name":kit["product_name"],"requirements":kit["requirements"],
                 "completed_counts":kit["counts"],"completed_at":kit["completed_at"]}
        qrcode.make(json.dumps(payload,separators=(",",":"))).save(QR_DIR/f'{kit["kit_id"]}.png')
        kit["qr_url"]=f'/static/qr/{kit["kit_id"]}.png'
    except Exception as exc: kit["qr_error"]=str(exc)

def all_kits_complete(batch):
    if all(k["status"]=="COMPLETE" for k in batch["kits"]):
        batch["status"]="COMPLETE"; batch["completed_at"]=now(); return True
    return False

def allocate_batch(batch, cls):
    for kit in batch["kits"]:
        if kit["counts"][cls] < kit["requirements"][cls]:
            kit["counts"][cls]+=1; kit["last_updated"]=now()
            if req_counts(kit): complete_kit(kit,batch["batch_id"])
            return kit
    return None

def route_result(cls, cycle_id, image_name):
    cfg=store["bin_config"]; mode=store["active_mode"]
    target=None; outcome=""; stop=False
    if mode=="AUTO":
        auto=store["automatic"]
        if auto["status"]!="RUNNING":
            return cfg["reject"],"NO_ACTIVE_OPERATION",False,None
        if cls in ("M3","M4"):
            auto["sorted"][cls]+=1; binidx=cfg[cls]; outcome="SORTED"
        elif cls=="UNKNOWN":
            auto["sorted"]["REJECT"]+=1; binidx=cfg["reject"]; outcome="REJECT"
        else:
            auto["sorted"]["NONE"]+=1; binidx=cfg["reject"]; outcome="NONE"
        auto["last_cycle"]=cycle_id; auto["last_class"]=cls; auto["last_image"]=image_name
        return binidx,outcome,False,None

    if mode=="SEQUENTIAL":
        sess=store.get("sequential")
        if not sess or sess["status"]!="RUNNING":
            return cfg["reject"],"NO_ACTIVE_KIT",False,None
        if cls in ("M3","M4"):
            if sess["counts"][cls] < sess["requirements"][cls]:
                sess["counts"][cls]+=1; binidx=cfg[cls]; outcome="ALLOCATED"
            else:
                sess["counts"]["OVERFLOW"]+=1; binidx=cfg["overflow"]; outcome="OVER_TARGET"
            if req_counts(sess):
                sess["status"]="COMPLETE"; sess["completed_at"]=now(); stop=True
        elif cls=="UNKNOWN":
            sess["counts"]["UNCERTAIN"]+=1; binidx=cfg["reject"]; outcome="REJECT"
        else:
            sess["counts"]["NONE"]+=1; binidx=cfg["reject"]; outcome="NONE"
        sess["last_cycle"]=cycle_id; sess["last_class"]=cls; sess["last_image"]=image_name
        return binidx,outcome,stop,None

    batch=store.get("batch")
    if not batch or batch["status"]!="RUNNING":
        return cfg["reject"],"NO_ACTIVE_BATCH",False,None
    if cls in ("M3","M4"):
        target=allocate_batch(batch,cls)
        if target:
            batch["physical_counts"][cls]+=1; binidx=cfg[cls]; outcome="ALLOCATED"
        else:
            batch["physical_counts"]["OVERFLOW"]+=1; binidx=cfg["overflow"]; outcome="OVER_TARGET"
    elif cls=="UNKNOWN":
        batch["physical_counts"]["REJECT"]+=1; binidx=cfg["reject"]; outcome="REJECT"
    else:
        batch["physical_counts"]["NONE"]+=1; binidx=cfg["reject"]; outcome="NONE"
    stop=all_kits_complete(batch)
    batch["last_cycle"]=cycle_id; batch["last_class"]=cls; batch["last_image"]=image_name
    batch["last_kit"]=target["kit_id"] if target else None
    return binidx,outcome,stop,target

load()
app=FastAPI(title="NutSorter Unified Backend")
app.mount("/static",StaticFiles(directory=str(ROOT/"static")),name="static")

@app.get("/")
def home():
    p=ROOT/"dashboard.html"
    if not p.exists(): raise HTTPException(404,"Dashboard not installed yet; Stage 3 supplies dashboard.html.")
    return FileResponse(p)

@app.get("/api/health")
def health(): return {"status":"running","active_mode":store["active_mode"],"machine_cycle_busy":machine_cycle_busy}

@app.post("/api/machine/state")
async def report_machine_state(req:Request):
    body=await req.json()
    state=str(body.get("state","")).upper()
    if state not in ("IDLE","CLOSE_SHUTTER","DISPENSE","STOP_MOTOR","CAPTURE","WAIT_CLASS","ALIGN","OPEN_SHUTTER","RELEASE","CLOSE_AFTER_RELEASE","CONFIRM","FAULT"):
        raise HTTPException(400,"Unknown ESP32 machine state.")
    app.state.machine_state=state
    app.state.machine_state_seen=time.monotonic()
    app.state.machine_cycle=body.get("cycle")
    return {"ok":True,"state":state}

@app.get("/api/state")
def state():
    return {"active_mode":store["active_mode"],"products":store["products"],"bin_config":store["bin_config"],
            "automatic":store["automatic"],"sequential":store["sequential"],"batch":store["batch"],
            "history":store["history"][-100:]}

@app.get("/api/config")
def get_config(): return {"products":store["products"],"bin_config":store["bin_config"],"active_mode":store["active_mode"]}

@app.put("/api/config")
async def update_config(req:Request):
    body=await req.json(); cfg=body.get("bin_config",{})
    try: cfg={k:int(cfg[k]) for k in DEFAULT_CFG}
    except Exception: raise HTTPException(400,"All five bin roles are required.")
    if not valid_bins(cfg): raise HTTPException(400,"Assign all five different physical bins.")
    with lock: store["bin_config"]=cfg; persist()
    return {"ok":True,"bin_config":cfg}

@app.post("/api/mode")
async def set_mode(req:Request):
    body=await req.json(); mode=str(body.get("mode","")).upper()
    if mode not in ("AUTO","SEQUENTIAL","MULTI"): raise HTTPException(400,"Mode must be AUTO, SEQUENTIAL or MULTI.")
    reported_state=getattr(app.state,"machine_state",None)
    reported_at=getattr(app.state,"machine_state_seen",0)
    if reported_state != "IDLE" or time.monotonic()-reported_at > 3.0:
        raise HTTPException(409,"A fresh ESP32 IDLE status report is required before switching modes.")
    with lock:
        if machine_cycle_busy: raise HTTPException(409,"A physical cycle is active; finish it before switching modes.")
        for key in ("automatic","sequential","batch"):
            obj=store.get(key)
            if obj and obj.get("status")=="RUNNING":
                raise HTTPException(409,"Stop or complete the active operation before switching modes.")
        store["active_mode"]=mode; persist()
    return {"ok":True,"active_mode":mode}

@app.post("/api/products")
async def add_product(req:Request):
    b=await req.json(); name=str(b.get("name","")).strip(); code=str(b.get("code","")).strip()
    try: m3,m4=int(b.get("m3",0)),int(b.get("m4",0))
    except Exception: raise HTTPException(400,"M3/M4 requirements must be whole numbers.")
    if not name or min(m3,m4)<0 or m3+m4<1: raise HTTPException(400,"Enter a name and at least one positive M3/M4 quantity.")
    if any(p["name"].casefold()==name.casefold() for p in store["products"]): raise HTTPException(409,"Product name already exists.")
    p={"id":datetime.now().strftime("%Y%m%d%H%M%S%f"),"name":name,"code":code,"requirements":{"M3":m3,"M4":m4}}
    with lock: store["products"].append(p); persist()
    return p

@app.delete("/api/products/{pid}")
def delete_product(pid:str):
    for key in ("sequential","batch"):
        obj=store.get(key)
        if obj and obj.get("status")=="RUNNING":
            used=(obj.get("product_id")==pid) or any(k.get("product_id")==pid for k in obj.get("kits",[]))
            if used: raise HTTPException(409,"Product belongs to an active operation.")
    store["products"]=[p for p in store["products"] if p["id"]!=pid]; persist(); return {"ok":True}

@app.post("/api/automatic/start")
def automatic_start():
    if store["active_mode"]!="AUTO": raise HTTPException(409,"Switch to Automatic Sorting mode first.")
    if not valid_bins(store["bin_config"]): raise HTTPException(400,"Configure all five bins.")
    if machine_cycle_busy: raise HTTPException(409,"Machine cycle is busy.")
    store["automatic"]={"status":"RUNNING","sorted":{"M3":0,"M4":0,"REJECT":0,"OVERFLOW":0,"NONE":0},"started_at":now()}
    persist(); return {"ok":True,"automatic":store["automatic"]}

@app.post("/api/automatic/stop")
def automatic_stop():
    if store["automatic"]["status"]=="RUNNING": store["automatic"]["status"]="STOPPED"; store["automatic"]["stopped_at"]=now(); persist()
    return {"ok":True,"automatic":store["automatic"]}

@app.post("/api/sequential/start")
async def sequential_start(req:Request):
    if store["active_mode"]!="SEQUENTIAL": raise HTTPException(409,"Switch to Sequential Kitting mode first.")
    if machine_cycle_busy: raise HTTPException(409,"Machine cycle is busy.")
    b=await req.json(); p=product(str(b.get("product_id","")))
    if not p: raise HTTPException(404,"Select a valid product.")
    store["sequential"]={"session_id":datetime.now().strftime("S%Y%m%d%H%M%S"),
       "product_id":p["id"],"product_name":p["name"],"requirements":dict(p["requirements"]),
       "counts":{"M3":0,"M4":0,"UNCERTAIN":0,"NONE":0,"OVERFLOW":0},"status":"RUNNING","started_at":now()}
    persist(); return {"ok":True,"sequential":store["sequential"]}

@app.post("/api/sequential/stop")
def sequential_stop():
    s=store.get("sequential")
    if s and s["status"]=="RUNNING": s["status"]="STOPPED"; s["stopped_at"]=now(); persist()
    return {"ok":True,"sequential":s}

@app.post("/api/batch/start")
async def batch_start(req:Request):
    if store["active_mode"]!="MULTI": raise HTTPException(409,"Switch to Multi-Kitting mode first.")
    if machine_cycle_busy: raise HTTPException(409,"Machine cycle is busy.")
    b=await req.json(); items=b.get("items",[])
    if not isinstance(items,list) or not items: raise HTTPException(400,"Add at least one product selection.")
    kits=[]; serial=0
    for item in items:
        p=product(str(item.get("product_id","")))
        try: qty=int(item.get("kits",0))
        except Exception: qty=0
        if not p or not 1<=qty<=100: raise HTTPException(400,"Each selection must be a valid product and 1–100 kits.")
        slug=re.sub(r"[^A-Za-z0-9_-]+","-",p["code"] or p["name"]).strip("-") or "KIT"
        for n in range(1,qty+1):
            serial+=1; kits.append({"kit_id":f"{slug}-{serial:03d}","product_id":p["id"],"product_name":p["name"],
                "product_code":p["code"],"kit_number_for_product":n,"requirements":dict(p["requirements"]),
                "counts":{"M3":0,"M4":0},"status":"PENDING","created_at":now()})
    if len(kits)>200: raise HTTPException(400,"Batch maximum is 200 kits.")
    total={k:sum(x["requirements"][k] for x in kits) for k in ("M3","M4")}
    if total["M3"]+total["M4"]<1: raise HTTPException(400,"Batch has no fastener requirement.")
    store["batch"]={"batch_id":datetime.now().strftime("B%Y%m%d%H%M%S"),"status":"RUNNING","started_at":now(),
       "kits":kits,"physical_counts":{"M3":0,"M4":0,"REJECT":0,"OVERFLOW":0,"NONE":0}}
    persist(); return {"ok":True,"batch":store["batch"],"totals":totals_batch(store["batch"])}

@app.post("/api/batch/stop")
def batch_stop():
    b=store.get("batch")
    if b and b["status"]=="RUNNING": b["status"]="STOPPED"; b["stopped_at"]=now(); persist()
    return {"ok":True,"batch":b}

@app.get("/api/session")
def session(): return {"active_mode":store["active_mode"],"automatic":store["automatic"],"sequential":store["sequential"],
                       "batch":store["batch"],"totals":totals_batch(store["batch"]) if store["batch"] else None}

def deliver_result_and_release(packet:dict, esp32_ip:str) -> None:
    """Run after the HTTP response is sent, so the ESP32 can leave HTTPClient.POST
    and return to loop() to receive the UDP packet and acknowledge it."""
    global machine_cycle_busy
    try:
        send_result(packet, esp32_ip=esp32_ip)
    except Exception as exc:
        print(f"[UDP DELIVERY FAILED] cycle={packet.get('cycle_id')} target={esp32_ip}: {exc}", flush=True)
    finally:
        with lock:
            machine_cycle_busy = False

@app.post("/capture")
async def receive_image(request:Request, background_tasks:BackgroundTasks):
    global machine_cycle_busy
    cycle=request.headers.get("X-Cycle-ID","")
    if not cycle.isdigit(): raise HTTPException(400,"Missing/invalid X-Cycle-ID.")
    data=await request.body()
    if len(data)<4 or not data.startswith(b"\xff\xd8") or not data.endswith(b"\xff\xd9"): raise HTTPException(400,"Invalid/incomplete JPEG.")
    with lock:
        if machine_cycle_busy: raise HTTPException(409,"Another capture is being processed.")
        machine_cycle_busy=True
    try:
        image=f"capture_{int(cycle):08d}_{datetime.now():%Y%m%d_%H%M%S_%f}.jpg"; path=IMAGES/image; path.write_bytes(data)
        try: result=classify_image(path)
        except Exception as exc: raise HTTPException(500,f"Classifier failed: {exc}")
        c=result.get("counts",{})
        cls=("M3" if c.get("M3")==1 and c.get("M4")==0 and c.get("UNCERTAIN")==0 else
             "M4" if c.get("M4")==1 and c.get("M3")==0 and c.get("UNCERTAIN")==0 else
             "NONE" if result.get("status")=="NO_NUT_DETECTED" else "UNKNOWN")
        with lock:
            binidx,outcome,stop,target=route_result(cls,int(cycle),image)
            packet={"protocol_version":1,"mode":store["active_mode"],"cycle_id":int(cycle),"class":cls,
                    "bin":int(binidx),"stop_after_cycle":bool(stop),"kit_complete":bool(stop),"outcome":outcome}
            store["history"].append({"cycle_id":int(cycle),"mode":store["active_mode"],"class":cls,"bin":binidx+1,
                 "outcome":outcome,"kit_id":target["kit_id"] if target else None,"image":image,"time":now()})
            store["history"]=store["history"][-500:]
            persist()
        # Do not wait for the UDP ACK inside this HTTP request. The ESP32 is still
        # blocked in HTTPClient.POST until it receives this response; it cannot
        # service UDP until POST returns. FastAPI runs this task after sending 200.
        background_tasks.add_task(deliver_result_and_release, packet, request.client.host)
        scheduled_delivery = True
        return {"status":"success","delivery":"queued","cycle_id":int(cycle),"mode":packet["mode"],
                "class":cls,"bin":binidx+1,"outcome":outcome,"stop_after_cycle":stop,
                "kit_id":target["kit_id"] if target else None,"classifier":result}
    finally:
        # Once scheduled, the background task owns releasing this lock.
        if not locals().get("scheduled_delivery", False):
            with lock:
                machine_cycle_busy=False

if __name__=="__main__": uvicorn.run(app,host="0.0.0.0",port=8000)
