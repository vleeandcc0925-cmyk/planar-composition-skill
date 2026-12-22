import subprocess, numpy as np, os, json
from PIL import Image
VID = r'13442240269518547.mp4'
FF = r'ffmpeg'
BASE = r'.'
W,H = 32,24
p = subprocess.run([FF,'-v','error','-i',VID,'-vf','fps=1','-f','rawvideo','-pix_fmt','gray','-s',f'{W}x{H}','-'],capture_output=True)
buf = p.stdout
n = len(buf)//(W*H)
mine = np.frombuffer(buf[:n*W*H],dtype=np.uint8).reshape(n,H,W).astype(np.float32)
print('本片 1fps 帧数:',n)
out = {}
for d in sorted(os.listdir(BASE)):
    dd = os.path.join(BASE,d)
    if not os.path.isdir(dd): continue
    files = sorted(f for f in os.listdir(dd) if f.lower().endswith('.jpg'))
    errs = []
    for i,f in enumerate(files):
        if i>=n: break
        im = Image.open(os.path.join(dd,f)).convert('L').resize((W,H))
        a = np.asarray(im,dtype=np.float32)
        errs.append(float(np.abs(a-mine[i]).mean()))
    if errs:
        out[d] = {'帧数':len(files),'比对帧数':len(errs),'平均绝对差':round(sum(errs)/len(errs),3),'最大':round(max(errs),3)}
print(json.dumps(out,ensure_ascii=False,indent=1))