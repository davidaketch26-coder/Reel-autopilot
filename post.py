import os,json,subprocess,time,datetime,io,random,requests
import numpy as np, soundfile as sf
from PIL import Image,ImageDraw,ImageFont,ImageEnhance,ImageOps
E=os.environ;NICHE=E.get('NICHE') or 'mystery twist stories'
SR=24000;W,H=1080,1920;FPS=30
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

def script():
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    ask=f'Write a gripping 30-second faceless video story for the niche "{NICHE}". 6 to 8 short lines, about 70 words, simple spoken English. Line 1 is a shocking hook, tension rises every line, the last line is a chilling twist. Fiction with invented characters. Do not repeat these titles: {old}\nEach "photo" is 2-3 words for a stock photo of a concrete dark cinematic scene or object from that line, never abstract. "mood" is one such search that suits the whole story. Reply only JSON: {{"title":"","mood":"","caption":"with 5 hashtags including #fiction","lines":[{{"text":"","photo":""}}]}}'
    r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':ask}],'response_format':{'type':'json_object'}},timeout=180)
    if not r.ok: raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')
    return json.loads(r.json()['choices'][0]['message']['content'])

def narrate(lines):
    from kokoro_onnx import Kokoro
    base='https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/'
    for f in ('kokoro-v1.0.onnx','voices-v1.0.bin'):
        if not os.path.exists(f): subprocess.run(['curl','-sfL','-o',f,base+f],check=True)
    k=Kokoro('kokoro-v1.0.onnx','voices-v1.0.bin');out=[]
    for l in lines:
        a,sr=k.create(l['text'],voice=E.get('VOICE') or 'am_michael',speed=1.0,lang='en-us')
        out.append(np.concatenate([a,np.zeros(int(sr*.25))]))
    return out

def soundtrack(clips):
    n=sum(map(len,clips))+SR;t=np.arange(n)/SR
    pad=sum(np.sin(2*np.pi*f*t)*(.6+.4*np.sin(2*np.pi*.07*i*t+i)) for i,f in enumerate((55,110,130.8,164.8),1))*.022
    beat=t%1.0;pad+=.12*np.sin(2*np.pi*50*t)*(np.exp(-beat*18)+np.exp(-((beat-.28)%1)*18))
    at=0;rng=np.random.default_rng()
    for c in clips:
        m=min(int(SR*.45),n-at)
        noise=np.convolve(rng.standard_normal(m),np.ones(12)/12,'same')
        pad[at:at+m]+=noise*np.sin(np.linspace(0,np.pi,m))**3*.18;at+=len(c)
    v=np.concatenate(clips+[np.zeros(SR)]);v*=.9/max(np.abs(v).max(),.01)
    fade=np.minimum(1,(n-np.arange(n))/SR)
    sf.write('mix.wav',np.clip(v+pad*fade,-1,1),SR)

def picture(query,mood):
    for q in (query,mood,'dark forest night'):
        r=requests.get('https://pixabay.com/api/',params={'key':E['PIXABAY_KEY'],'q':q[:100],'image_type':'photo','orientation':'vertical','safesearch':'true','per_page':5},timeout=60)
        if not r.ok: raise SystemExit(f'Pixabay error {r.status_code}: check PIXABAY_KEY')
        hits=r.json()['hits']
        if hits:
            data=requests.get(random.choice(hits[:3])['largeImageURL'],timeout=60).content
            img=ImageOps.fit(Image.open(io.BytesIO(data)).convert('RGB'),(1188,2112))
            return ImageEnhance.Color(ImageEnhance.Contrast(img).enhance(1.15)).enhance(1.2)
    return Image.new('RGB',(1188,2112),(20,15,45))

def shade():
    y,x=np.mgrid[0:H,0:W]
    a=np.clip(((x/W-.5)**2+(y/H-.5)**2)*1.6,0,.75)+.35*np.exp(-((y-1250)/230)**2)
    s=Image.new('RGBA',(W,H));s.putalpha(Image.fromarray((np.clip(a,0,.8)*255).astype('uint8')));return s

def caption(img,words,active,age):
    f=ImageFont.truetype(FONT,int(96*(.8+.2*min(1,age/.12))));d=ImageDraw.Draw(img)
    rows=[[]]
    for i,w in enumerate(words):
        if rows[-1] and d.textlength(' '.join([words[j] for j in rows[-1]]+[w]),font=f)>940: rows.append([])
        rows[-1].append(i)
    for n,row in enumerate(rows):
        x=(W-d.textlength(' '.join(words[i] for i in row),font=f))/2;y=1250+(n-(len(rows)-1)/2)*125
        for i in row:
            d.text((x,y),words[i],font=f,anchor='lm',fill=(255,214,0) if i==active else 'white',stroke_width=8,stroke_fill='black')
            x+=d.textlength(words[i]+' ',font=f)

def render(lines,clips,pics):
    p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mix.wav','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','reel.mp4'],stdin=subprocess.PIPE)
    over=shade();total=sum(map(len,clips))/SR;done=0;prev=None
    for n,(l,c,img) in enumerate(zip(lines,clips,pics)):
        dur=len(c)/SR;words=l['text'].upper().split();weights=np.cumsum([len(w)+1 for w in words])
        for k in range(round((done+dur)*FPS)-round(done*FPS)):
            t=k/FPS;z=min(1,t/dur);z=z if n%2==0 else 1-z
            cw,ch=1188-108*z,2112-192*z;x,y=(1188-cw)/2,(2112-ch)/2
            fr=img.resize((W,H),Image.BILINEAR,box=(x,y,x+cw,y+ch))
            if prev and t<.25: fr=Image.blend(prev,fr,t/.25)
            clean=fr.copy();fr.paste(over,(0,0),over)
            i=min(len(words)-1,int(np.searchsorted(weights,weights[-1]*t/max(dur-.25,.1),'right')))
            g=i//3*3;start=(weights[g-1] if g else 0)/weights[-1]*(dur-.25)
            caption(fr,words[g:g+3],i-g,max(0,t-start))
            ImageDraw.Draw(fr).rectangle((0,H-14,W*(done+t)/total,H),fill=(255,214,0))
            p.stdin.write(fr.tobytes())
        prev=clean;done+=dur
    p.stdin.close()
    if p.wait(): raise SystemExit('ffmpeg failed')

def buffer(query,variables=None):
    r=requests.post('https://api.buffer.com',headers={'Authorization':'Bearer '+E['BUFFER_KEY'].strip()},json={'query':query,'variables':variables or {}},timeout=120).json()
    if r.get('errors'): raise SystemExit('Buffer: '+json.dumps(r['errors']))
    return r['data']

def publish(s,url):
    channels=[];failed=[]
    for o in buffer('query{account{organizations{id}}}')['account']['organizations']:
        channels+=buffer('query($i:ChannelsInput!){channels(input:$i){id service}}',{'i':{'organizationId':o['id']}})['channels']
    for c in channels:
        if c['service'] not in ('youtube','tiktok','facebook'): continue
        post={'channelId':c['id'],'text':s['caption'],'schedulingType':'automatic','mode':'shareNow','assets':[{'video':{'url':url}}]}
        if c['service']=='youtube': post['metadata']={'youtube':{'title':s['title'][:100],'categoryId':'22'}}
        if c['service']=='facebook': post['metadata']={'facebook':{'type':'reel'}}
        try:
            res=buffer('mutation($i:CreatePostInput!){createPost(input:$i){__typename ... on MutationError{message}}}',{'i':post})['createPost']
            print(c['service'],res)
            if res.get('message'): failed.append(c['service'])
        except SystemExit as e: print(e);failed.append(c['service'])
    if failed or not channels: raise SystemExit('Failed: '+str(failed or 'no channels connected'))

def main():
    s=script();L=s['lines'];clips=narrate(L);soundtrack(clips)
    render(L,clips,[picture(l['photo'],s['mood']) for l in L])
    tag=f"reel-{int(time.time())}";repo=E['GITHUB_REPOSITORY']
    subprocess.run(['gh','release','create',tag,'reel.mp4','--title',tag,'--notes',s['title']],check=True)
    open('log.txt','a').write(s['title']+'\n')
    if E.get('PREVIEW')=='true': print('PREVIEW ONLY: watch it under Releases. Nothing was posted.')
    else: publish(s,f'https://github.com/{repo}/releases/download/{tag}/reel.mp4')

if __name__=='__main__': main()
