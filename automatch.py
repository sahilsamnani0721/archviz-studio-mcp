"""Local photo measurements and bounded render feedback for front-facing TV walls."""
import json,math,os,shutil,subprocess,sys,time,uuid
from pathlib import Path
from PIL import Image,ImageOps,ImageStat,ImageChops
ROOT=Path(__file__).resolve().parent

def image(path):
    with Image.open(path) as im:
        if im.width*im.height>40000000:raise ValueError("Reference too large")
        im=ImageOps.exif_transpose(im).convert('RGB')
        im.thumbnail((1400,1400))
        return im

def screen(im):
    # Locate a sustained rectangular dark region; reject doorways and black frames.
    w=240;h=round(w*im.height/im.width)
    if not 100<=h<=520:return None
    buf=im.resize((w,h)).convert('L')
    px=buf.load()
    best=0;box=None
    for cutoff in (44,72,99):
        heights=[0]*w
        for y in range(h):
            stack=[]
            for x in range(w+1):
                v=0
                if x<w:
                    v=heights[x]=heights[x]+1 if px[x,y]<cutoff else 0
                start=x
                while stack and stack[-1][1]>v:
                    i,a=stack.pop();start=i;b=x-i
                    cx=(i+x)/2/w;cy=(y+1-a/2)/h
                    if .17*w<b<.78*w and 1.28<b/a<2.23 and .24<cx<.76 and .18<cy<.66:
                        score=a*b/(1+abs(b/a-1.68)+abs(cx-.5)+cutoff*.002)
                        if score>best:best=score;box=[i/w,(y+1-a)/h,x/w,(y+1)/h]
                if v and (not stack or stack[-1][1]<v):stack.append((start,v))
    if not box:return None
    x,y,X,Y=box
    if any(a<.035 for a in (x,y,1-X,1-Y)):return None
    center=sample(im,box)
    around=[sample(im,r) for r in [(x,y-.032,X,y-.007),(x,Y+.007,X,Y+.032),(x-.032,y,x-.007,Y),(X+.007,y,X+.032,Y)]]
    if sum(sum(c)-sum(center)>165 for c in around)<3:return None
    return box

def sample(im,box):
    xy=[round(v*n) for v,n in zip(box,im.size*2)]
    return ImageStat.Stat(im.crop(tuple(xy))).median

def analyze(im):
    box=screen(im)
    return dict(width=im.width,height=im.height,screen_fraction=box,
                palette={k:sample(im,v) for k,v in zones.items()},mean=ImageStat.Stat(im.convert('L')).mean[0])
zones={'Plaster':(.36,.226,.68,.27),'Oak':(.27,.09,.68,.14),'Linen':(.02,.763,.148,.802),'Stone':(.34,.842,.385,.88),'Rug':(.16,.876,.25,.95)}
def prepare(im,info,screen_width):
    if not info['screen_fraction']:raise ValueError('No clear front-facing TV. Use reference_image and a custom reference_scene plan.')
    p=json.loads((ROOT/'living.json').read_text())
    x,y,X,Y=info['screen_fraction'];cx=(x+X)/2;cy=(y+Y)/2
    lens=min(72,max(33,50.87*(X-x)/.372))
    p['camera'][2]=lens
    p['camera'][3]=max(-.26,min(.26,(cy-.5)*im.height/im.width+(.454/4.982)*lens/36))
    offset=.045-(cx-.5)*36*4.982/lens
    for v in p['camera'][:2]:v[0]=offset
    width=(X-x)*36*4.982/lens
    height=(Y-y)*im.height/im.width*36*4.982/lens
    for o in p['objects']:
        if o[0] in ('Screen','TV bezel'):
            o[3][0]=width+(.022 if o[0]=='TV bezel' else 0)
            o[3][2]=height+(.022 if o[0]=='TV bezel' else 0)
    for m,rgb in info['palette'].items():
        if min(rgb)<55:continue
        for i,c in enumerate(rgb):
            base=p['materials'][m][0][i]
            p['materials'][m][0][i]=.65*base+.35*(c/255)**2.2
    if screen_width:
        f=screen_width/100/width
        for o in p['objects']:
            o[2]=[x*f for x in o[2]]
            o[3]=[[x*f for x in v] for v in o[3]] if o[1]=='line' else [x*f for x in o[3]]
            o[5]*=f
        for l in p['lights']:
            for i in [1,2,3]:l[i]=[x*f for x in l[i]]
            l[4]*=f*f
        for i in [0,1]:p['camera'][i]=[x*f for x in p['camera'][i]]
    return p

def error(target,render):
    a,b=[im.resize((96,96)) for im in (target,render)]
    return round(sum(ImageStat.Stat(ImageChops.difference(a,b)).mean)/3,3)

def refine(p,ref,cur):
    import copy
    q=copy.deepcopy(p)
    ratio=max(.55,min(1.55,(ref['mean']+1)/(cur['mean']+1)))
    q['exposure']=max(-1.8,min(1.8,q.get('exposure',0)+2*math.log2(ratio)))
    for key,c in ref['palette'].items():
        v=cur['palette'][key]
        if min(c+v)<48:continue
        col=q['materials'][key][0]
        for i in range(3):col[i]=min(.96,col[i]*max(.73,min(1.3,(c[i]/v[i])**1.45/ratio)))
    if cur['screen_fraction']:
        a,b=ref['screen_fraction'],cur['screen_fraction']
        cam=q['camera']
        cam[2]*=max(.94,min(1.06,(a[2]-a[0])/(b[2]-b[0])))
        cam[3]+=((a[1]+a[3])-(b[1]+b[3]))*.5*ref['height']/ref['width']
        for xyz in cam[:2]:xyz[0]-=((a[0]+a[2])-(b[0]+b[2]))*.5*36*abs(cam[0][1])/cam[2]
    return q

def run(src,dest,passes=3,edge=960,screen_width=None,resume=False):
    root=Path(dest).resolve();root.mkdir(parents=True,exist_ok=True)
    exe=os.environ.get('ARCHVIZ_BLENDER') or shutil.which('blender') or 'blender'
    ref=image(src);info=analyze(ref)
    state=root/'progress.json'
    import hashlib
    identity=[hashlib.sha256(ref.tobytes()).hexdigest(),ref.size[0],ref.size[1],screen_width,passes,edge]
    history=[]
    if resume and state.exists():
        saved=json.loads(state.read_text())
        if saved['identity']==identity:history=saved['history']
    plan=prepare(ref,info,screen_width)
    def render(plan,label,length,samples):
        size=[round(v*length/max(ref.size)) for v in ref.size]
        data=dict(plan,samples=samples,resolution=size,png=str(root/(label+'.png')),blend=str(root/(label+'.blend')))
        job=root/(label+'.json');job.write_text(json.dumps(data))
        with (root/(label+'.log')).open('w') as log:
            subprocess.run([exe,'-b','--factory-startup','--python-exit-code','1','--python',str(ROOT/'auto_worker.py'),'--',str(job)],stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,check=True,timeout=300)
        return image(data['png'])
    best=float('inf')
    for i in range(passes):
        label='trial'+str(i)
        if i<len(history) and (root/(label+'.png')).exists():im=image(root/(label+'.png'))
        else:im=render(plan,label,384,5)
        score=error(ref,im);cur=analyze(im)
        if score<best:best=score;winner=plan;selected=i
        history=history[:i]+[dict(step=i,error=score,lens=plan['camera'][2],exposure=plan.get('exposure',0))]
        print(history[-1],flush=True,file=sys.stderr)
        tmp=state.with_suffix('.tmp');tmp.write_text(json.dumps(dict(identity=identity,history=history,reference=info,selected=selected),indent=2));tmp.replace(state)
        plan=refine(plan,info,cur)
    final=render(winner,'Matched',edge,24)
    board=Image.new('RGB',(final.width*2,final.height));board.paste(ref.resize(final.size));board.paste(final,(final.width,0));board.save(root/'Comparison.png')
    report=dict(history=history,selected=selected,final_error=error(ref,final),blend=str(root/'Matched.blend'),measurement='RGB mean absolute difference at 96x96, lower is better. Not geometric accuracy.')
    (root/'report.json').write_text(json.dumps(report,indent=2))
    return report
if __name__=='__main__':
    print(run(sys.argv[1],sys.argv[2],resume=True))


