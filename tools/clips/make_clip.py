#!/usr/bin/env python3
"""American Delegation audiogram clips (1080x1920, Reels/TikTok/Shorts).

Usage:
  python3 make_clip.py transcribe EPISODE.wav START END words.json   # word timings for a window
  python3 make_clip.py check clip.json                               # where each cut lands, and how quiet it is
  python3 make_clip.py render clip.json                              # writes OUT.mp4 (clip + morph + outro bumper)

clip.json:
{ "audio": "/path/episode.wav", "art": "/path/episode-art-square.jpg", "kicker": "EPISODE 07  ·  HEROES",
  "words": ["words-a.json","words-b.json"], "bumper": "/path/AD outro bumper - 9x16 2160x3840.mp4",
  "out": "/path/Ep 07 Heroes - Clip - Name 1080x1920", "head": ["Line one","line two"],
  "cuts": [[start,end],...],                 # seconds in the episode; snapped to the nearest pause automatically
  "who": [[from,to,"Stafford"],...],          # speaker ranges in episode seconds
  "fix": {"heard": "Correct", "drop-me": null}, "fadeout": 0.6 }
"""
import json,subprocess,sys,os,re,numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); SITE=os.path.join(HERE,'..','..','site')
W,H,FPS=1080,1920,30

def transcribe(wav,s,e,out):
    from faster_whisper import WhisperModel
    from scipy.io import wavfile
    tmp=out+'.16k.wav'
    subprocess.run(['ffmpeg','-v','error','-y','-ss',str(s),'-t',str(float(e)-float(s)),'-i',wav,'-ac','1','-ar','16000',tmp],check=True)
    sr,a=wavfile.read(tmp); a=a.astype(np.float32)/32768   # pass an array: faster-whisper's own file loader breaks on this av version
    m=WhisperModel('small.en',device='cpu',compute_type='int8')
    segs,_=m.transcribe(a,word_timestamps=True)
    words=[[round(w.start+float(s),2),round(w.end+float(s),2),w.word] for x in segs for w in x.words]
    json.dump(words,open(out,'w')); os.remove(tmp)
    print(' '.join(f'{w[0]}:{w[2]}' for w in words))

def load(cfg_path):
    from scipy.io import wavfile
    C=json.load(open(cfg_path)); sr,a=wavfile.read(C['audio']); a=a.astype(np.float32)
    if a.ndim>1: a=a.mean(1)
    ALLW=sorted(w for f in C['words'] for w in json.load(open(f)))
    REF=np.percentile(np.abs(a[int(100*sr):int(130*sr)]),95)
    def db(x,w=0.03): return 20*np.log10(np.sqrt(np.mean(a[int(x*sr):int((x+w)*sr)]**2)+1e-9)/REF)
    def quietest(lo,hi):
        xs=np.arange(lo,max(hi,lo+0.011),0.01); return min(xs,key=lambda x:db(x))
    def snap(s_,e_):
        first=min(w[0] for w in ALLW if w[0]>=s_-0.03); last=max(w[1] for w in ALLW if w[1]<=e_+0.03)
        prev=max([w[1] for w in ALLW if w[1]<=first-0.005]+[first-0.6]); nxt=min([w[0] for w in ALLW if w[0]>=last-0.005 and w[0]>first]+[last+0.8])
        return quietest(max(first-0.45,prev+0.01),first-0.01), quietest(last+0.01,min(last+0.55,nxt-0.01))
    return C,sr,a,ALLW,db,snap

def check(cfg_path):
    C,sr,a,ALLW,db,snap=load(cfg_path)
    for s_,e_ in C['cuts']:
        S,E=snap(s_,e_); ws=[w[2] for w in ALLW if S-0.02<=w[0] and w[1]<=E+0.03]
        flag='' if db(S)<-20 and db(E)<-20 else '   <- not in a pause'
        print(f'{S:8.2f} ({db(S):4.0f} dB) – {E:8.2f} ({db(E):4.0f} dB)  [{" ".join(ws[:4])} … {" ".join(ws[-4:])}]{flag}')

def render(cfg_path):
    from PIL import Image,ImageDraw,ImageFont,ImageFilter
    from scipy.io import wavfile
    C,sr,a,ALLW,db,snap=load(cfg_path)
    CUTS=[snap(*c) for c in C['cuts']]; WHO=[tuple(w) for w in C['who']]
    xf=int(0.08*sr); clip=np.zeros(0,np.float32); off=[]
    for s_,e_ in CUTS:
        seg=a[int(s_*sr):int(e_*sr)].copy()
        if len(clip)==0: off.append((s_,e_,0.0)); clip=seg; continue
        off.append((s_,e_,(len(clip)-xf)/sr)); r=np.linspace(0,np.pi/2,xf)
        clip=np.concatenate([clip[:-xf],clip[-xf:]*np.cos(r)+seg[:xf]*np.sin(r),seg[xf:]])
    f=int(.04*sr); clip[:f]*=np.linspace(0,1,f); FO=float(C.get('fadeout',0.6)); clip[-int(FO*sr):]*=np.linspace(1,0,int(FO*sr))
    dur=len(clip)/sr; TAIL=0.8 if C.get('bumper') else 0
    st=np.stack([clip,clip],1)
    if C.get('bumper'):
        bump=C['out']+'.bumper.mp4'
        subprocess.run(['ffmpeg','-v','error','-y','-i',C['bumper'],'-vf','scale=1080:1920:flags=lanczos,fps=30,format=yuv420p','-c:v','libx264','-preset','veryfast','-crf','16','-c:a','aac','-b:a','192k','-ar',str(sr),'-ac','2',bump],check=True)
        ba=subprocess.run(['ffmpeg','-v','error','-i',bump,'-vn','-f','s16le','-ac','2','-ar',str(sr),'-'],capture_output=True,check=True).stdout
        ba=np.frombuffer(ba,np.int16).reshape(-1,2).astype(np.float32)*float(C.get('bumper_gain',1.0))
        OV=int(0.4*sr)   # music and morph start under the clip's last 0.4 s, so the sound never drops out
        Tb=len(st)-OV    # sample where the bumper starts
        if C.get('bed'):
            # Music bed: the outro track runs quietly under the clip and rises into the bumper. The bumper's own
            # audio is the last 6 s of this track, from bed_join seconds in, so the join lines up with the animation.
            bd=subprocess.run(['ffmpeg','-v','error','-i',C['bed'],'-f','s16le','-ac','2','-ar',str(sr),'-'],capture_output=True,check=True).stdout
            bd=np.frombuffer(bd,np.int16).reshape(-1,2).astype(np.float32)*10**(float(C.get('bed_level_db',-6.7))/20)   # match the bumper's mix level
            J=int(float(C.get('bed_join',24.91))*sr); total=Tb+len(ba)
            bed=np.zeros((total,2),np.float32); start=J-Tb
            src0=max(start,0); dst0=src0-start; n_=min(len(bd)-src0,total-dst0); bed[dst0:dst0+n_]=bd[src0:src0+n_]
            g=np.full(total,10**(float(C.get('bed_db',-21))/20),np.float32)
            ramp=int(0.6*sr); g[Tb-ramp:Tb]=np.linspace(g[0],1,ramp); g[Tb:]=1
            fi_=int(1.0*sr); g[dst0:dst0+fi_]*=np.linspace(0,1,fi_)
            out_a=np.zeros((total,2),np.float32); out_a[:len(st)]+=st; out_a+=bed*g[:,None]; st=out_a
        else:
            out_a=np.zeros((len(st)-OV+len(ba),2),np.float32); out_a[:len(st)]+=st; out_a[len(st)-OV:]+=ba; st=out_a
    tmpwav=C['out']+'.wav'; wavfile.write(tmpwav,sr,np.clip(st,-32768,32767).astype(np.int16))
    def mapt(x):
        for s,e,o in off:
            if s-0.05<=x<=e+0.05: return o+x-s
    FIX=C.get('fix',{}); words=[]
    for st,en,w in ALLW:
        ci=next((i for i,c in enumerate(CUTS) if c[0]<=st and en<=c[1]+0.05),None)
        if ci is None: continue
        w=w.strip()
        if w in FIX:
            if FIX[w] is None: continue
            w=FIX[w]
        who=next((c[2] for c in WHO if c[0]-0.05<=st<c[1]),WHO[-1][2])
        words.append(dict(ci=ci,s=mapt(st),e=mapt(en) or mapt(st)+.2,w=w,who=who))
    phr=[];cur=[]
    for i,x in enumerate(words):
        cur.append(x); nx=words[i+1] if i+1<len(words) else None
        end=bool(re.search(r'[.,?!]$',x['w'])) and len(cur)>=2
        brk=nx is None or nx['who']!=x['who'] or nx['ci']!=x['ci'] or nx['s']-x['e']>0.35
        if len(cur)>=6 or end or brk: phr.append(cur);cur=[]
    def F(p,size,wg):
        fo=ImageFont.truetype(p,size); fo.set_variation_by_axes([wg]); return fo
    fonts=os.path.join(HERE,'fonts'); os.makedirs(fonts,exist_ok=True)
    for n in ['epilogue-var','public-sans-var']:
        if not os.path.exists(os.path.join(fonts,n+'.ttf')):
            from fontTools.ttLib import TTFont
            t=TTFont(os.path.join(SITE,'img','fonts',n+'.woff2')); t.flavor=None; t.save(os.path.join(fonts,n+'.ttf'))
    EP=os.path.join(fonts,'epilogue-var.ttf'); PS=os.path.join(fonts,'public-sans-var.ttf')
    fH=F(EP,92,800); fC=F(EP,80,750); fC2=F(EP,64,750); fK=F(PS,34,600); fP=F(PS,30,700); fF=F(PS,32,500)
    # Brand tokens from site.css: navy #192376, deep #0E1450, red #F5313C, blue #0397F8, gold #C69731, soft #C9CEF2
    NAVY=(25,35,118); DEEP=(14,20,80); RED=(245,49,60); BLUE=(3,151,248); GOLD=(198,151,49); WHITE=(255,255,255); SOFT=(201,206,242); MUTED=SOFT
    UPCOMING=tuple(int(SOFT[i]*0.55+NAVY[i]*0.45) for i in range(3))
    # Layout fits both Reels and TikTok. Measured on an iPhone TikTok screenshot: tall phones crop ~60 px off each
    # side, the top tabs reach y~215, the button column starts at y~1070 from x~900, and the caption starts at y~1620.
    # So everything sits between x 75 and 880, centered on CX, and stops above the collapsed caption (y~1610).
    CX=477; AS=560; AX=(CX-AS//2,480,CX+AS//2,480+AS)
    art=Image.open(C['art']).convert('RGB').resize((AS,AS),Image.LANCZOS)
    m=Image.new('L',(AS,AS),0); ImageDraw.Draw(m).rounded_rectangle((0,0,AS-1,AS-1),24,fill=255)
    wm=Image.open(os.path.join(HERE,'wordmark.png')).convert('RGBA'); wm=wm.resize((230,int(230*wm.height/wm.width)),Image.LANCZOS)
    base=Image.new('RGB',(W,H),NAVY)
    wav=Image.new('RGBA',(W*2,H*2),(0,0,0,0)); wd=ImageDraw.Draw(wav)   # the bumper's wave pattern, drawn at 2x for smooth lines
    for k in range(-12,30):
        pts=[(x,(k*190)+120*np.sin(2*np.pi*x/1700)-0.42*x+600) for x in range(0,W*2+20,10)]
        wd.line(pts,fill=(255,255,255,20),width=4)
    base=Image.alpha_composite(base.convert('RGBA'),wav.resize((W,H),Image.LANCZOS)).convert('RGB'); d=ImageDraw.Draw(base)
    d.rectangle((0,0,W//3,12),fill=RED); d.rectangle((W//3,0,2*W//3,12),fill=DEEP); d.rectangle((2*W//3,0,W,12),fill=BLUE)
    hs=92
    while hs>60 and max(F(EP,hs,800).getlength(l) for l in C['head'])>790: hs-=4
    fHH=F(EP,hs,800)
    for i,l in enumerate(C['head']): d.text((CX,305+i*int(hs*1.05)),l,font=fHH,fill=WHITE,anchor='mm')
    sh=Image.new('RGBA',(W,H),(0,0,0,0)); ImageDraw.Draw(sh).rounded_rectangle((AX[0],AX[1]+16,AX[2],AX[3]+16),24,fill=(0,0,0,150)); sh=sh.filter(ImageFilter.GaussianBlur(22))
    base=Image.alpha_composite(base.convert('RGBA'),sh).convert('RGB'); base.paste(art,AX[:2],m); d=ImageDraw.Draw(base)
    N=int(dur*FPS)+1; hop=sr//FPS; NV=N-(int(0.4*FPS) if C.get('bumper') else 0)   # video frames before the morph
    rms=np.array([np.sqrt(np.mean(clip[i*hop:(i+1)*hop]**2)+1e-9) if i*hop<len(clip) else 0 for i in range(N)]); rms=np.clip(rms/np.percentile(rms,97),0,1)
    def wrap(ws,font,maxw):
        L=lambda xs: font.getlength(' '.join(y['w'] for y in xs))
        if L(ws)<=maxw*0.62: return [ws]
        best=None
        for k in range(1,len(ws)):
            A,B=ws[:k],ws[k:]
            if L(A)>maxw or L(B)>maxw: continue
            sc=max(L(A),L(B))
            if best is None or sc<best[0]: best=(sc,[A,B])
        if best: return best[1]
        lines=[[]]
        for x in ws:
            if lines[-1] and L(lines[-1]+[x])>maxw: lines.append([])
            lines[-1].append(x)
        return lines
    body=C['out']+'.body.mp4'
    ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',tmpwav,'-c:v','libx264','-preset','veryfast','-crf','18','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest',body],stdin=subprocess.PIPE)
    LAST=base
    for fi in range(NV):
        t=fi/FPS; im=base.copy(); d=ImageDraw.Draw(im); p=None
        for ph in phr:
            if ph[0]['s']-0.15<=t<=ph[-1]['e']+0.35: p=ph
        if p is None:
            prev=[ph for ph in phr if ph[-1]['e']<=t]; p=prev[-1] if prev and t-prev[-1][-1]['e']<0.8 else None
        if p:
            who=p[0]['who']; col=RED if who=='Stafford' else BLUE
            tw=fP.getlength(who.upper()); d.rounded_rectangle((CX-tw/2-26,1112,CX+tw/2+26,1164),26,fill=col); d.text((CX,1139),who.upper(),font=fP,fill=WHITE,anchor='mm')
            FC=fC; lines=wrap(p,fC,780)
            if len(lines)>2: FC=fC2; lines=wrap(p,fC2,790)
            LH=96 if FC is fC else 78; y0=1300-(len(lines)-1)*LH/2
            for li,ln in enumerate(lines):
                x0=CX-FC.getlength(' '.join(x['w'] for x in ln))/2
                for x in ln:
                    on=x['s']-0.05<=t
                    d.text((x0,y0+li*LH),x['w'],font=FC,fill=GOLD if (on and t<=x['e']+0.1) else (WHITE if on else UPCOMING),anchor='lm')
                    x0+=FC.getlength(x['w']+' ')
        nb=36; bw=12; gap=(740-nb*bw)/(nb-1)
        for b in range(nb):
            k=fi-(nb-1-b); v=rms[k] if 0<=k<N else 0; h=max(8,v*100); x=CX-370+b*(bw+gap)
            d.rounded_rectangle((x,1530-h/2,x+bw,1530+h/2),6,fill=GOLD if b>=nb-4 else SOFT)
        ff.stdin.write(im.tobytes()); LAST=im
    if TAIL:
        T=int(TAIL*FPS)
        rd=subprocess.Popen(['ffmpeg','-v','error','-i',bump,'-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
        frame=lambda: Image.frombytes('RGB',(W,H),rd.stdout.read(W*H*3))
        b0=frame(); arr=np.array(b0).astype(int)
        mm=(arr[:,:,0]>225)&(arr[:,:,1]>220)&(arr[:,:,2]>200); ys,xs=np.where(mm); bx=(xs.min(),ys.min(),xs.max(),ys.max())
        fl=np.array(b0).astype(np.float32); colr=np.concatenate([fl[100:bx[1]-20].reshape(-1,3),fl[bx[3]+40:H-100].reshape(-1,3)]).mean(0)
        bgA=fl.copy(); bgA[bx[1]-16:bx[3]+20,max(bx[0]-15,0):min(bx[2]+16,W)]=colr
        bgI=Image.fromarray(bgA.astype(np.uint8)); mk=Image.new('L',(W,H),0); ImageDraw.Draw(mk).rectangle((0,bx[1]-36,W,bx[3]+40),fill=255)
        B0BG=Image.composite(bgI.filter(ImageFilter.GaussianBlur(14)),bgI,mk.filter(ImageFilter.GaussianBlur(10)))
        ax=AX; bf=b0
        for k in range(T):
            if k: bf=frame()
            p=(k+1)/T; e=p*p*(3-2*p); bg=Image.blend(LAST,B0BG,min(1,e*1.6))
            r=[ax[j]+(bx[j]-ax[j])*e for j in range(4)]; w=int(r[2]-r[0]); h=int(r[3]-r[1])
            face=Image.blend(art.resize((w,h),Image.LANCZOS),bf.crop(bx).resize((w,h),Image.LANCZOS),min(1,max(0,(e-0.15)/0.7)))
            mk2=Image.new('L',(w,h),0); ImageDraw.Draw(mk2).rounded_rectangle((0,0,w-1,h-1),int(28-18*e),fill=255)
            fr=bg.copy(); fr.paste(face,(int(r[0]),int(r[1])),mk2); ff.stdin.write(fr.tobytes())
        while True:
            buf=rd.stdout.read(W*H*3)
            if len(buf)<W*H*3: break
            ff.stdin.write(buf)
        rd.wait()
    ff.stdin.close(); ff.wait()
    out=C['out']+'.mp4'
    subprocess.run(['ffmpeg','-v','error','-y','-i',body,'-c','copy','-movflags','+faststart',out],check=True)
    os.remove(body)
    if TAIL: os.remove(bump)
    os.remove(tmpwav); print('wrote',out)

if __name__=='__main__':
    cmd=sys.argv[1]
    if cmd=='transcribe': transcribe(*sys.argv[2:6])
    elif cmd=='check': check(sys.argv[2])
    elif cmd=='render': render(sys.argv[2])
