import os,time,json,shutil,urllib.request,urllib.error,pipeline,houseinfo,aititle
log=lambda m:print(m,flush=True)
real=urllib.request.urlopen; got={}
def fake(req,timeout=0):
    if getattr(req,"data",None): got["r"]=req; raise RuntimeError("giu lai")
    return real(req,timeout=timeout)
LUAT=open("luat.txt").read() if os.path.exists("luat.txt") else ""
for n,url in enumerate(os.environ["DRIVE_URL"].split()):
    try:
        shutil.rmtree("work",ignore_errors=True)
        r=pipeline.download_drive(url,"work/src",lambda m:None)
        files,vh,fh=r[:3]; info=r[3] if len(r)>3 else []
        voice,vi,fil=pipeline.classify([f for f in files if f not in info],lambda m:None,vh,fh)
        T=houseinfo.read_texts(info,log); F=houseinfo.parse_facts(T); H=houseinfo.merge([],F)
        log(f"### CAN {n} | "+aititle._specs(H))
        os.environ["JOB_ID"]=os.environ["JOB"]+f"-{n}"
        for m in json.loads(os.environ["MODELS"]):
            urllib.request.urlopen=fake
            aititle.make({"base":voice,"new_dur":vi["duration"],"fillers":fil,"facts":F,"listing":T,"new_words":[]},{"title":{}},H,lambda m:None)
            urllib.request.urlopen=real
            q=got["r"]; b=json.loads(q.data); b["thu"]=m
            if LUAT: b["luat"]=LUAT
            q.data=json.dumps(b).encode(); t=time.time()
            try: o=json.load(real(q,timeout=125))
            except urllib.error.HTTPError as e: o=json.loads(e.read())
            log(f"[{m} {time.time()-t:.0f}s] "+(json.dumps({k:o[k] for k in ("dat_nhat","ung_vien","bai_dang")},ensure_ascii=False) if "ung_vien" in o else str(o)))
            if m.startswith("groq"): time.sleep(45)
    except Exception as e: log(f"### CAN {n} loi {type(e).__name__} {str(e)[:80]}")
