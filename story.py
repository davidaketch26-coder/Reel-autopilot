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
        a,sr=k.create(l['text'],voice=E.get('VOICE') or 'am_michael',speed=0.92,lang='en-us')
        out.append(np.concatenate([a,np.zeros(int(sr*.45))]))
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
        cast=', '.join(f"{random.choice(['male','female'])}, {random.choice(AGES)}, {random.choice(PEOPLES)}" for _ in range(random.choice([1,1,2,2])))
        state={'part':1,'parts':random.choice([3,4,5]) if random.random()<.4 else 1,'cast':cast,'people':{},'story':'','outline':[],'setting':''}
    k=state['part'];n=state['parts']
    end='a satisfying, chilling final twist' if k==n else 'a cliffhanger that the next part continues from exactly'
    draft=ask_groq(f'You are a horror film director, screenwriter and continuity supervisor. Write part {k} of {n} of an original psychological or supernatural horror film, no gore. Theme: "{NICHE}". Adult characters: {state["cast"]}. Exactly 9 scenes, 13 to 15 words of natural spoken narration each. Scene 1 hooks within 3 seconds, suspense rises every scene, end with {end}. Positions, clothes, weather, time, objects and injuries carry over unless the narration explains a change. Story so far: {state["story"]}\nPlan: {state["outline"]}\nCharacter bible: {state["people"]}\nSetting bible: {state["setting"]}\nDo not repeat these titles: {old}\nEach "image" shows only the exact narrated moment: who is there, action, body pose, facial expression, place, time, lighting, background and objects. "shot" is close-up, wide, over-the-shoulder, low angle or detail. "sfx" must match a visible action, else none; use silence just before the big reveal. Nobody looks at the camera.\nReply only JSON: {{"title":"short heading, max 6 words","setting":"","outline":["per part"],"people":{{"Name":"age, sex, skin tone, face, hair, body, clothing, distinguishing feature"}},"summary":"","caption":"a question and 5 hashtags including #fiction","lines":[{{"text":"","who":["Name"],"image":"","shot":"","move":"push_in, pull_out, pan_left or pan_right","sfx":"footsteps, creak, knock, breathing, thunder, whisper, glass, heartbeat, silence or none"}}]}}')
    d=ask_groq('You are doing quality control before rendering. Fix any scene where the image does not match the narration, an action happens too early, a location, character, time or object changes without reason, a sound has no visible cause, or the ending fails. Keep the same JSON keys and 9 scenes. Reply only with the corrected JSON.\n'+json.dumps(draft))
    if len(d.get('lines',[]))<6: d=draft
    d={**draft,**d}
    d['title']=d.get('title') or 'The Night Visitor'
    state['people']=state['people'] or d.get('people',{})
    state['setting']=state['setting'] or d.get('setting','')
    state['outline']=state['outline'] or d.get('outline',[])
    state['story']+=f" Part {k}: {d.get('summary','')}"
    d['head']=d['title'][:50]+(f' - Part {k}' if n>1 else '')
    d['title']=d['head']
    call=f'Follow and subscribe to watch part {k+1}.' if k<n else 'Follow and subscribe for more stories.'
    d['caption']=call+' '+(d.get('caption') or '#horror #scary #story #shorts #fiction')
    for i,l in enumerate(d['lines']): l.update(photo=i,head=d['head'],who=l.get('who') or [],image=l.get('image') or l['text'])
    d['lines'].append(dict(d['lines'][-1],text=call,sfx='none'))
    d['mood']='';shots.clear();shots.extend(d['lines']);made.clear();cues.clear()
    cues.extend(l.get('sfx','none') for l in d['lines'])
    json.dump({'id':int(time.time()),'part':k,'parts':n,'bible':state['people'],**d},open('story.json','w'),indent=1)
    print('HORROR V10: part',k,'of',n,'|',d['head'])
    return d

made={};cues=[]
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
    if shots[i]['text'].startswith('Follow and') and i-1 in made: return made[i-1]
    l=shots[i];names=[x for x in l['who'] if x in state['people']][:3]
    who=' '.join(f"{x} is the person in image {j}: {state['people'][x]}." for j,x in enumerate(names))
    prompt=f"Photorealistic cinematic film still, vertical, full frame with no borders. {l.get('shot','')} shot: {l['image']}. {state.get('setting','')}. {who} Keep each face, hair and clothing exactly as in the reference images, but use the new pose described. Candid moment, eyes on the action, never looking at the camera. Natural hands. No text, logos, brand names, trademarks or watermarks."
    made[i]=trim(draw_picture(prompt,[portrait(x) for x in names]));return made[i]

def heading(img,text):
    d=ImageDraw.Draw(img);f=ImageFont.truetype(FONT,58);rows=['']
    for w in text.upper().split():
        t=(rows[-1]+' '+w).strip()
        if d.textlength(t,font=f)>920 and rows[-1]: rows.append(w)
        else: rows[-1]=t
    for n,r in enumerate(rows):
        y=200+n*92;half=d.textlength(r,font=f)/2+28
        d.rounded_rectangle((W/2-half,y-42,W/2+half,y+42),18,fill=(150,0,0))
        d.text((W/2,y),r,font=f,fill='white',anchor='mm')

def render(lines,clips,pics):
    p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mix.wav','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','reel.mp4'],stdin=subprocess.PIPE)
    over=shade();total=sum(map(len,clips))/SR;done=0
    for l,c,img in zip(lines,clips,pics):
        dur=len(c)/SR;words=l['text'].upper().split();weights=np.cumsum([len(w)+1 for w in words]);move=l.get('move','push_in')
        for k in range(round((done+dur)*FPS)-round(done*FPS)):
            t=k/FPS;m=t/dur
            z=.96-.1*m if move=='push_in' else .86+.1*m if move=='pull_out' else .88
            if dur>5 and m>.55: z-=.1
            fx=m if move=='pan_right' else 1-m if move=='pan_left' else .5
            cw,ch=1188*z,2112*z;x,y=(1188-cw)*fx,(2112-ch)*.45
            fr=img.resize((W,H),Image.BICUBIC,box=(x,y,x+cw,y+ch))
            fr.paste(over,(0,0),over);heading(fr,l['head'])
            i=min(len(words)-1,int(np.searchsorted(weights,weights[-1]*t/max(dur-.45,.1),'right')))
            g=i//3*3;start=(weights[g-1] if g else 0)/weights[-1]*(dur-.45)
            caption(fr,words[g:g+3],i-g,max(0,t-start))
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

def footsteps(): x=t(1.6);return noise(len(x),30)*sum(np.exp(-((x-d)%9)*35) for d in (0,.45,.9,1.35))*.9
def breathing(): x=t(2.2);return noise(len(x),14)*np.sin(np.pi*x*1.8)**4*.5
def whisper(): x=t(1.5);return np.diff(noise(len(x)+1,2))*(np.sin(2*np.pi*3.5*x)**2)*np.sin(np.pi*x/1.5)*.25
def glass(): x=t(.9);return (noise(len(x),1)*.12+sine(2800,x)*.05+sine(4300,x)*.04)*np.exp(-x*6)

def soundtrack(clips):
    n=sum(map(len,clips))+SR
    v=np.concatenate(clips+[np.zeros(SR)]);v*=.9/max(np.abs(v).max(),.01)
    music=track(n)*np.linspace(.5,1.25,n)*np.minimum(1,(n-np.arange(n))/SR)
    music+=noise(n,200)*.12
    kit={'footsteps':footsteps,'creak':creak,'knock':knock,'breathing':breathing,'thunder':thunder,'whisper':whisper,'glass':glass,'heartbeat':heartbeat}
    at=0;a=np.zeros(n)
    for cue,c in zip(cues,clips):
        if cue=='silence': music[max(0,at-SR):at+SR//2]*=.05
        elif cue in kit:
            x=kit[cue]()[:n-at];a[at:at+len(x)]+=x*.6
        at+=len(c)
    sf.write('mix.wav',np.clip(v+music+a,-1,1),SR)

def main():
    s=script();L=s['lines'];clips=narrate(L);soundtrack(clips)
    render(L,clips,[picture(l['photo'],s['mood']) for l in L])
    tag=f"reel-{int(time.time())}";repo=E['GITHUB_REPOSITORY']
    subprocess.run(['gh','release','create',tag,'reel.mp4','story.json','--title',tag,'--notes',s['title']],check=True)
    open('log.txt','a').write(s['title']+'\n')
    if E.get('PREVIEW')=='true': print('PREVIEW ONLY: watch it under Releases. Nothing was posted.')
    else: publish_and_save(s,f'https://github.com/{repo}/releases/download/{tag}/reel.mp4')

if __name__=='__main__': main()
