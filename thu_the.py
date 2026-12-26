import sys,time;sys.path.insert(0,'.')
import motion,pipeline,os
os.makedirs('out',exist_ok=True)
cfg=pipeline.deep_merge(pipeline.DEFAULTS,{"mograph":{"enabled":True}})
H=[{"kind":"price","t":1,"text":"7,8 tỷ","value":7.8},{"kind":"floors","t":2,"text":"4 TẦNG","structure":"1 Trệt • Lửng • 2 Lầu"},{"kind":"rooms","t":2,"text":"4 phòng ngủ"},{"kind":"area","t":3,"text":"63 m²"},{"kind":"street","t":3,"text":"Đường Lê Văn Sỹ"}]
F={"dims":[4,15.8],"dims_back":5}
t=time.time()
r=motion.the_dong([dict(kind=k,n=25,what="mặt tiền",t0=i*3,t1=i*3+2.8) for i,k in enumerate(["mg_price","mg_floors","mg_dims","mg_route"])],H,F,cfg,'out',['./fonts'],print)
print(r,time.time()-t)
