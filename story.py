import os,io,json,time,base64,random,subprocess,requests,numpy as np,soundfile as sf
from PIL import Image,ImageDraw,ImageFont,ImageOps
E=os.environ;NICHE=E.get('NICHE') or 'mystery twist stories'
SR=24000;W,H=1080,1920;FPS=30
FONT='/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf'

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
        post={'channelId':c['id'],'text':s['caption'],'schedulingType':'automatic','mode':'addToQueue','assets':[{'video':{'url':url}}]}
        if c['service']=='youtube': post['metadata']={'youtube':{'title':s['title'][:100],'categoryId':'22'}}
        if c['service']=='facebook': post['metadata']={'facebook':{'type':'reel'}}
        try:
            res=buffer('mutation($i:CreatePostInput!){createPost(input:$i){__typename ... on MutationError{message}}}',{'i':post})['createPost']
            print(c['service'],res)
            if res.get('message'): failed.append(c['service'])
        except SystemExit as e: print(e);failed.append(c['service'])
    if failed or not channels: raise SystemExit('Failed: '+str(failed or 'no channels connected'))

state={}
count=len(open('log.txt').readlines()) if os.path.exists('log.txt') else 0
AGES=['a young adult aged 20','an adult aged 35','a middle-aged person aged 50','an elderly person aged 75']
PEOPLES=['Black African','Black East African','South Asian','East Asian','white','Latino','Middle Eastern','mixed-race']

def ask_groq(text):
    for attempt in range(4):
        r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':text}],'response_format':{'type':'json_object'}},timeout=180)
        if r.ok: return json.loads(r.json()['choices'][0]['message']['content'])
        if r.status_code in (401,403): break
        time.sleep(65)
    raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')

def script():
    global state
    old=open('log.txt').read()[-2000:] if os.path.exists('log.txt') else ''
    try: state=json.load(open('series.json'))
    except Exception: state={}
    if not state:
        cast=', '.join(f"{random.choice(['male','female'])}, {random.choice(AGES)}, {random.choice(PEOPLES)}" for _ in range(random.choice([1,1,2,2,3])))
        parts=random.choice([3,4,5]) if random.random()<.4 else 1
        state={'part':1,'parts':parts,'cast':cast,'people':{},'story':'','outline':[]}
    k=state['part'];n=state['parts']
    end='a clear ending that explains every clue' if k==n else 'a cliffhanger the next part continues'
    draft=ask_groq(f'Write part {k} of {n} of a suspense story for a faceless reel. Niche: "{NICHE}". Characters (all adults): {state["cast"]}. Give each a first name. Exactly 12 lines of 9 to 12 words, simple English, one visible moment per line, each caused by the one before. Line 1 is a hook. End with {end}. Story so far: {state["story"]}\nPlan: {state["outline"]}\nFixed looks: {state["people"]}\nDo not repeat these titles: {old}\n"image" describes one photograph showing exactly that line: who (by name), body pose, what the hands hold, where the eyes look, the object in clear view, the place. "who" lists the names in the picture, empty if it shows only an object. Nobody looks at the camera.\nReply only JSON: {{"title":"","outline":["one sentence per part"],"people":{{"Name":"sex, age, ethnicity, skin tone, hair, facial hair, glasses or none, clothes"}},"summary":"","caption":"a question, then 5 hashtags including #fiction","lines":[{{"text":"","who":["Name"],"image":""}}]}}')
    d=ask_groq('You are a strict story editor. Fix any gap in logic, any line that does not follow from the one before, and any "image" that does not show exactly what its line says. Keep names, looks, 12 lines and the same JSON keys. Reply only with the corrected JSON.\n'+json.dumps(draft))
    if len(d.get('lines',[]))<10: d=draft
    d={**draft,**d}
    d['title']=d.get('title') or 'A mystery story'
    d['caption']=d.get('caption') or 'What would you do? #story #mystery #suspense #shorts #fiction'
    d['people']=d.get('people') or draft.get('people') or {}
    for l in d['lines']: l['who']=l.get('who') or [];l['image']=l.get('image') or l['text']
    state['people']=state['people'] or d['people']
    state['outline']=state['outline'] or d.get('outline',[])
    state['story']+=f" Part {k}: {d.get('summary','')}"
    if k<n: call=f'Follow and subscribe to watch part {k+1}.';d['title']=f"{d['title'][:80]} (Part {k} of {n})"
    else: call='Follow and subscribe for more stories.'
    d['caption']=call+' '+d['caption']
    d['lines'].append(dict(d['lines'][-1],text=call))
    for i,l in enumerate(d['lines']): l['photo']=i
    d['mood']=''
    shots.clear();shots.extend(d['lines'])
    print('STUDIO V8: part',k,'of',n,'|',state['cast'],'| music track',count%24+1)
    return d

def cloud(model,**kw):
    account=E.get('CF_ACCOUNT','').strip();token=E.get('CF_TOKEN','').strip()
    r=requests.post(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/{model}',headers={'Authorization':'Bearer '+token},timeout=240,**kw)
    if not r.ok: raise RuntimeError(f'{r.status_code} {r.text[:200]}')
    return Image.open(io.BytesIO(base64.b64decode(r.json()['result']['image']))).convert('RGB')

def draw_picture(prompt,refs=(),size=(768,1344)):
    form={'prompt':(None,prompt[:2000]),'width':(None,str(size[0])),'height':(None,str(size[1]))}
    for i,b in enumerate(refs[:4]): form[f'input_image_{i}']=(f'{i}.jpg',b,'image/jpeg')
    for attempt in range(3):
        try: return cloud('flux-2-klein-4b',files=form)
        except Exception as e: print('Picture failed:',e);time.sleep(10)
    try: return cloud('flux-1-schnell',json={'prompt':prompt[:2000],'steps':4})
    except Exception as e: raise SystemExit(f'No pictures, so nothing was posted: {e}')

def trim(img):
    rows=np.where(np.asarray(img.convert('L')).mean(1)>12)[0]
    cols=np.where(np.asarray(img.convert('L')).mean(0)>12)[0]
    if len(rows)>img.height//2 and len(cols)>img.width//2: img=img.crop((cols[0],rows[0],cols[-1]+1,rows[-1]+1))
    return ImageOps.fit(img,(1188,2112),Image.LANCZOS)

def portrait(name):
    saved=state.setdefault('portraits',{})
    if name not in saved:
        img=draw_picture(f"Head and shoulders reference photograph of {state['people'][name]}. Plain grey background, soft light.",size=(512,512))
        img.thumbnail((448,448));b=io.BytesIO();img.save(b,'JPEG',quality=88)
        saved[name]=base64.b64encode(b.getvalue()).decode()
    return base64.b64decode(saved[name])

shots=[]
def picture(i,mood):
    l=shots[i];names=[x for x in l['who'] if x in state['people']][:3]
    who=' '.join(f"{x} is the person in image {j}: {state['people'][x]}." for j,x in enumerate(names))
    prompt=f"Photorealistic cinematic film still, vertical, full frame with no borders. {l['image']}. {who} Keep each face, hair and clothing exactly as in the reference images, but use the new pose described. Candid moment, eyes on the action, never looking at the camera. Natural hands. No text."
    return trim(draw_picture(prompt,[portrait(x) for x in names]))

def render(lines,clips,pics):
    p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mix.wav','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','reel.mp4'],stdin=subprocess.PIPE)
    over=shade();total=sum(map(len,clips))/SR;done=0
    for n,(l,c,img) in enumerate(zip(lines,clips,pics)):
        dur=len(c)/SR;words=l['text'].upper().split();weights=np.cumsum([len(w)+1 for w in words])
        for k in range(round((done+dur)*FPS)-round(done*FPS)):
            t=k/FPS;second=t>dur/2;move=(t%(dur/2))/(dur/2)
            scale=(.82-.05*move if second else 1-.07*move if n%2 else .93+.07*move)-.04*max(0,1-t/.15)
            cw,ch=1188*scale,2112*scale;x,y=(1188-cw)/2,(2112-ch)*(.4 if second else .5)
            fr=img.resize((W,H),Image.BICUBIC,box=(x,y,x+cw,y+ch))
            fr.paste(over,(0,0),over)
            i=min(len(words)-1,int(np.searchsorted(weights,weights[-1]*t/max(dur-.25,.1),'right')))
            g=i//3*3;start=(weights[g-1] if g else 0)/weights[-1]*(dur-.25)
            caption(fr,words[g:g+3],i-g,max(0,t-start))
            ImageDraw.Draw(fr).rectangle((0,H-14,W*(done+t)/total,H),fill=(255,214,0))
            p.stdin.write(fr.tobytes())
        done+=dur
    p.stdin.close()
    if p.wait(): raise SystemExit('ffmpeg failed')

def save():
    nxt=dict(state,part=state['part']+1) if state['part']<state['parts'] else {}
    json.dump(nxt,open('series.json','w'))
    subprocess.run(['git','add','series.json'])

real_publish=publish
def publish_and_save(s,url):
    try: real_publish(s,url)
    except SystemExit as e:
        if 'no channels' not in str(e): save()
        raise
    save()

def t(sec): return np.arange(int(SR*sec))/SR
def noise(n,k): return np.convolve(np.random.standard_normal(n),np.ones(k)/k,'same')
def sine(f,x): return np.sin(2*np.pi*f*x)

def track(n):
    i=count%24;style=i%4;key=(i*5)%7-3
    roots=[[0,-4,3,-2],[0,5,-4,-5],[0,-2,-4,-5],[0,3,-2,5],[0,1,0,-2],[0,-5,-4,1]][i//4]
    step=[.5,.3,.42,.25][style]+(i//8)*.03
    pattern=[[0,1,2,3,2,1,2,3],[0,2,1,3,0,2,1,3],[3,2,1,0,1,2,3,2],[0,0,2,0,3,0,2,1]][(i//2)%4]
    m=np.zeros(n);bar=int(step*8*SR)
    for b in range(n//bar+1):
        a=b*bar;size=min(bar,n-a)
        if size<=0: break
        notes=[57+key+roots[b%4]+x for x in (0,3,7,12)];x=np.arange(size)/SR
        env=np.minimum(1,x/.3)*np.minimum(1,(x[-1]-x)/.3+.05)
        m[a:a+size]+=sum(sine(440*2**((q-69)/12),x) for q in notes)*env*[.02,.012,.008,.018][style]
        for j,p in enumerate(pattern):
            s=a+int(j*step*SR);y=t(1.0)[:max(0,n-s)]
            if not len(y): break
            f=440*2**((notes[p]+[12,0,24,-12][style]-69)/12)
            tone=[sine(f,y)+.3*sine(2*f,y),sine(f,y)+.5*sine(2*f,y)+.25*sine(3*f,y),sine(f,y)+.2*sine(4.2*f,y),sine(f,y)+.6*sine(2*f,y)][style]
            m[s:s+len(y)]+=tone*np.exp(-y*[4,6,3,8][style])*np.minimum(1,y/.01)*.06
            if style==3 and j%2==0: k=y[:int(SR*.3)];m[s:s+len(k)]+=sine(52,k)*np.exp(-k*16)*.2
    return m*.06/max(np.sqrt(np.mean(m**2)),.001)

def whoosh(): x=t(.45);return noise(len(x),6)*np.sin(np.pi*x/.45)**3*.35
def swell(): x=t(.6);return noise(len(x),20)*(x/.6)**4*.9
def boom(): x=t(.9);return np.sin(2*np.pi*(90*x-30*x*x))*np.exp(-x*4)*.6
def glitch(): x=t(.3);return np.sign(sine(180,x))*(sine(23,x)>0)*.12
def chime(): x=t(.9);return (sine(880,x)+sine(1318,x))*np.exp(-x*5)*.1
def creak(): x=t(.7);return np.sin(2*np.pi*np.cumsum(300+120*sine(4,x))/SR)**9*np.sin(np.pi*x/.7)*.18
def knock(): x=t(.7);return sum(sine(140,x)*np.exp(-((x-d)%9)*30) for d in (0,.22,.44))*.35
def heartbeat(): x=t(.8);return sine(65,x)*(np.exp(-x*14)+np.exp(-((x-.28)%9)*14))*.6
def thunder(): x=t(1.2);return noise(len(x),120)*np.exp(-x*2.5)*3
def sting(): x=t(.7);return sum(sine(f,x) for f in (622,659,932))*np.exp(-x*5)*.09

def soundtrack(clips):
    n=sum(map(len,clips))+SR
    v=np.concatenate(clips+[np.zeros(SR)]);v*=.9/max(np.abs(v).max(),.01)
    a=v+track(n)*np.minimum(1,(n-np.arange(n))/SR)
    fx=[whoosh,swell,glitch,chime,creak,knock,heartbeat,thunder]
    cues=[boom]+(random.sample(fx,8)+random.sample(fx,8))[:len(clips)-2]+[sting]
    at=0
    for f,c in zip(cues,clips):
        start=max(0,at-int(SR*.2));x=f()[:n-start];a[start:start+len(x)]+=x;at+=len(c)
    sf.write('mix.wav',np.clip(a,-1,1),SR)

def main():
    s=script();L=s['lines'];clips=narrate(L);soundtrack(clips)
    render(L,clips,[picture(l['photo'],s['mood']) for l in L])
    tag=f"reel-{int(time.time())}";repo=E['GITHUB_REPOSITORY']
    subprocess.run(['gh','release','create',tag,'reel.mp4','--title',tag,'--notes',s['title']],check=True)
    open('log.txt','a').write(s['title']+'\n')
    if E.get('PREVIEW')=='true': print('PREVIEW ONLY: watch it under Releases. Nothing was posted.')
    else: publish_and_save(s,f'https://github.com/{repo}/releases/download/{tag}/reel.mp4')

if __name__=='__main__': main()
