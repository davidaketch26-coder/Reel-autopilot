import os,io,json,base64,random,subprocess,requests,numpy as np,soundfile as sf,post,music
from PIL import Image,ImageOps
SR=post.SR;draw=post.render;shots={}
count=len(open('log.txt').readlines()) if os.path.exists('log.txt') else 0

def ask_groq(text):
    r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+post.E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':text}],'response_format':{'type':'json_object'}},timeout=180)
    if not r.ok: raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')
    return json.loads(r.json()['choices'][0]['message']['content'])

def load():
    try: return json.load(open('series.json'))
    except Exception: return {}
state={}
AGES=['a young adult aged 20','an adult aged 35','a middle-aged person aged 50','an elderly person aged 75']

PEOPLES=['Black African','Black East African','South Asian','East Asian','white','Latino','Middle Eastern','mixed-race']

def script():
    global state
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    state=load()
    if not state:
        size=random.choice([1,1,1,2,2,3])
        cast=', '.join(f"{random.choice(['male','female'])}, {random.choice(AGES)}, {random.choice(PEOPLES)}" for _ in range(size))
        parts=random.choice([3,4,5]) if random.random()<.4 else 1
        state={'part':1,'parts':parts,'cast':cast,'people':{},'story':'','outline':[]}
    k=state['part'];n=state['parts']
    end='a clear, surprising ending that answers the mystery' if k==n else 'a cliffhanger that the next part continues'
    ask=f'Write part {k} of {n} of a suspense story for a faceless reel. Niche: "{post.NICHE}". Characters (all adults): {state["cast"]}. Use every character, give each a first name, and never change their names, sex, age, ethnicity or looks. Exactly 12 lines of 9 to 12 words, simple English, each following logically from the one before. Line 1 is a hook. End with {end}. Story so far: {state["story"]}\nPlan for all parts: {state["outline"]}\nFixed looks: {state["people"]}\nDo not repeat these titles: {old}\nFor each line "action" must match the line exactly: who is doing what, body pose, hands, where the eyes look, and the object, clearly visible. Use descriptions like "the old man", not names. "who" lists the names visible. Never looking at the camera.\nReply only JSON: {{"title":"","outline":["one sentence per part"],"people":{{"Name":"sex, age, ethnicity and skin tone, hair, clothes"}},"summary":"what happened in this part","caption":"a question, then 5 hashtags including #fiction","lines":[{{"text":"","who":["Name"],"action":"","place":"","photo":"2-3 word stock search"}}]}}'
    for attempt in range(3):
        s=ask_groq(ask)
        if sum(len(l['text'].split()) for l in s['lines'])>=95: break
    state['people']=state['people'] or s['people']
    state['outline']=state['outline'] or s['outline']
    state['story']+=f" Part {k}: {s['summary']}"
    if k<n:
        call=f'Follow and subscribe to watch part {k+1}.';s['title']=f"{s['title'][:80]} (Part {k} of {n})"
    else:
        call='Follow and subscribe for more stories.'
        if n>1: s['title']=f"{s['title'][:80]} (Final part)"
    s['caption']=call+' '+s['caption']
    s['lines'].append(dict(s['lines'][-1],text=call))
    s['mood']=s['lines'][0]['photo']
    for l in s['lines']:
        looks='; '.join(f"{state['people'][x]}" for x in l['who'] if x in state['people'])
        who_is=f"People shown: {looks or 'none'}. Setting: {l['place']}. Candid cinematic film still, dramatic light, not looking at the camera, no text"
        wide=f"Side view, full body: {l['action']}. {who_is}"
        close=f"Over-the-shoulder close shot: {l['action']}. Large in frame: the object, hands and head turned toward it. {who_is}"
        shots[wide]=(close,l['photo']);l['photo']=wide
    print('DIVERSE V7: part',k,'of',n,'|',state['cast'],'| music track',count%24+1)
    return s

def save():
    nxt=dict(state,part=state['part']+1) if state['part']<state['parts'] else {}
    json.dump(nxt,open('series.json','w'))
    subprocess.run(['git','add','series.json'])

real_publish=post.publish
def publish(s,url):
    try: real_publish(s,url)
    except SystemExit as e:
        if 'no channels' not in str(e): save()
        raise
    save()

def make(prompt,word,mood):
    account=post.E.get('CF_ACCOUNT','').strip();token=post.E.get('CF_TOKEN','').strip()
    if account and token:
        try:
            r=requests.post(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell',headers={'Authorization':'Bearer '+token},json={'prompt':prompt[:2000],'steps':4},timeout=180)
            if not r.ok: raise RuntimeError(f'{r.status_code} {r.text[:200]}')
            img=Image.open(io.BytesIO(base64.b64decode(r.json()['result']['image']))).convert('RGB')
            return ImageOps.fit(img,(1188,2112))
        except Exception as e: print('AI picture failed:',e)
    return music.pixabay(word,mood)

def picture(prompt,mood):
    close,word=shots[prompt]
    return make(prompt,word,mood),make(close,word,mood)

def two_shots(lines,clips,pics):
    ls=[];cs=[];ps=[]
    for l,c,p in zip(lines,clips,pics):
        w=l['text'].split();h=max(1,len(w)//2)
        cut=int((len(c)-6000)*len(' '.join(w[:h]))/len(' '.join(w)))
        ls+=[{'text':' '.join(w[:h])},{'text':' '.join(w[h:]) or w[-1]}];cs+=[c[:cut],c[cut:]];ps+=p
    draw(ls,cs,ps)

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

post.script=script;post.soundtrack=soundtrack;post.picture=picture;post.render=two_shots;post.publish=publish
if __name__=='__main__': post.main()
