"""Build the safe-area outro bumper: the visa card from the original bumper, lengthened through its plain
paper gaps, scaled to the Reels/TikTok safe area and placed on the clips' own wave background.
python3 make_bumper.py <original bumper.mp4> <out.mp4>"""
import sys,subprocess,numpy as np
from PIL import Image,ImageDraw,ImageFilter
SRC,OUT=sys.argv[1],sys.argv[2]
W,H,FPS=1080,1920,24   # the original bumper is 24 fps
CARD=(40,316,1040,1540)            # card box in the original at 1080x1920
# (insert at card-local y, height to add, plain source band) -- bands hold only paper and security lines
INS=[(92,110,(22,92)),(300,230,(222,300))]   # extra paper goes above the headline so the subtitle stays with it
CW=805; CX=477; TOP=300            # placed width, center and top in the clip's safe area
NAVY=(25,35,118)

def bg():
    base=Image.new('RGB',(W,H),NAVY); wav=Image.new('RGBA',(W*2,H*2),(0,0,0,0)); wd=ImageDraw.Draw(wav)
    for k in range(-12,30):
        pts=[(x,(k*190)+120*np.sin(2*np.pi*x/1700)-0.42*x+600) for x in range(0,W*2+20,10)]
        wd.line(pts,fill=(255,255,255,20),width=4)
    return Image.alpha_composite(base.convert('RGBA'),wav.resize((W,H),Image.LANCZOS)).convert('RGB')

PAPER=np.array([247,243,231],np.float32); LINE=(226,223,225); PANEL=1074   # MRZ panel starts at card-local y 1074

def clean(c):
    """Lift the old security lines off the paper; keep text, stamp, rosette and the MRZ panel."""
    c=c.astype(np.float32); d=np.abs(c-PAPER).sum(2); cool=(c[:,:,2]-c[:,:,0])>-8
    strong=Image.fromarray(((d>120)*255).astype(np.uint8)).filter(ImageFilter.MaxFilter(5))
    line=(d<90)&cool&(np.array(strong)==0); line[PANEL:]=False
    c[line]=PAPER; return c

def lines(w,h):
    """One continuous set of security lines for the whole card, drawn at 2x."""
    L=Image.new('RGBA',(w*2,h*2),(0,0,0,0)); d=ImageDraw.Draw(L)
    for fam,(per,amp,ph,sl) in enumerate([(680,44,0,0.10),(520,36,1.7,-0.06)]):
        for k in range(-8,int(h*2/68)+10):
            pts=[(x,k*68+fam*34+amp*np.sin(2*np.pi*x/per+ph+k*0.35)+sl*x) for x in range(0,w*2+12,8)]
            d.line(pts,fill=LINE+(255,),width=3)
    return L.resize((w,h),Image.LANCZOS)

EXTRA=340   # paper added to the card's height
# Blocks of the cleaned card (rows, cols) and how far each moves down, so the wordmark, the headline with its
# subtitle, and the stamp group get even space. The stamp, rosette and passport strip stay at the bottom.
BLOCKS=[((60,250),(0,1000),91),((260,600),(0,1000),181),((605,760),(0,650),186),
        ((700,760),(650,1000),EXTRA),((760,1224),(0,1000),EXTRA)]

def longcard(c):
    c=clean(c); n=np.tile(PAPER,(c.shape[0]+EXTRA,c.shape[1],1))
    for (r0,r1),(c0,c1),dy in BLOCKS: n[r0+dy:r1+dy,c0:c1]=c[r0:r1,c0:c1]
    a=np.clip(np.abs(n-PAPER).sum(2)/45,0,1)[:,:,None]; a[PANEL+EXTRA:]=1
    out=LB*(1-a)+n*a; return out.clip(0,255).astype(np.uint8)

B=bg()
cw,ch=CARD[2]-CARD[0],CARD[3]-CARD[1]+EXTRA; s=CW/cw; nw,nh=CW,int(ch*s); x0=CX-nw//2
lw=Image.new('RGB',(cw,ch),tuple(int(v) for v in PAPER)); lw.paste(lines(cw,ch),(0,0),lines(cw,ch)); LB=np.array(lw).astype(np.float32)
mask=Image.new('L',(nw,nh),0); ImageDraw.Draw(mask).rounded_rectangle((0,0,nw-1,nh-1),14,fill=255)
sh=Image.new('RGBA',(W,H),(0,0,0,0)); ImageDraw.Draw(sh).rounded_rectangle((x0+6,TOP+22,x0+nw+6,TOP+nh+22),18,fill=(5,8,40,150)); sh=sh.filter(ImageFilter.GaussianBlur(18))
B=Image.alpha_composite(B.convert('RGBA'),sh).convert('RGB')
rd=subprocess.Popen(['ffmpeg','-v','error','-i',SRC,'-vf',f'scale={W}:{H}:flags=lanczos','-f','rawvideo','-pix_fmt','rgb24','-'],stdout=subprocess.PIPE)
ff=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i',SRC,'-map','0:v','-map','1:a','-c:v','libx264','-crf','14','-preset','slow','-pix_fmt','yuv420p','-c:a','copy','-shortest',OUT],stdin=subprocess.PIPE)
while True:
    buf=rd.stdout.read(W*H*3)
    if len(buf)<W*H*3: break
    f=np.frombuffer(buf,np.uint8).reshape(H,W,3)
    card=Image.fromarray(longcard(f[CARD[1]:CARD[3],CARD[0]:CARD[2]])).resize((nw,nh),Image.LANCZOS)
    fr=B.copy(); fr.paste(card,(x0,TOP),mask); ff.stdin.write(fr.tobytes())
ff.stdin.close(); ff.wait(); print('wrote',OUT,'card',(x0,TOP,x0+nw,TOP+nh))
