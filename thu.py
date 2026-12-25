import os,time,json,urllib.request,urllib.error,houseinfo,aititle
log=lambda m:print(m,flush=True)
LUAT=open("luat.txt").read() if os.path.exists("luat.txt") else ""
for n,i in enumerate(os.environ["DRIVE_URL"].split()):
    f=f"/tmp/t{n}.png"; urllib.request.urlretrieve(f"https://drive.usercontent.google.com/download?id={i}&export=download&confirm=t",f)
    T=houseinfo.read_texts([f],log); F=houseinfo.parse_facts(T); H=houseinfo.merge([],F); g=lambda k:aititle._last(H,k)
    F=houseinfo.parse_facts(T,log); log(f"### CAN {n} gia={F.get('price')}")
    for m in json.loads(os.environ["MODELS"]):
        b={"thu":m,"job_id":os.environ["JOB"],"hinh":[],"thong_so":aititle._specs(H),"tin_dang":houseinfo.public_text(T),"loi_noi":"","loai":(g("strong") or {}).get("text",""),"quan":F.get("district",""),"cam":[str(F[k]) for k in ("street","ward") if F.get(k)]}
        if LUAT: b["luat"]=LUAT
        q=urllib.request.Request(aititle.URL,data=json.dumps(b).encode(),method="POST",headers={"Content-Type":"application/json","Authorization":"Bearer "+aititle._oidc()}); t=time.time()
        try: o=json.load(urllib.request.urlopen(q,timeout=125))
        except urllib.error.HTTPError as e: o=json.loads(e.read())
        log(f"[{m} {time.time()-t:.0f}s] "+(json.dumps({k:o[k] for k in ("dat_nhat","ung_vien","bai_dang")},ensure_ascii=False) if "ung_vien" in o else str(o)))
        if m.startswith("groq"): time.sleep(50)
