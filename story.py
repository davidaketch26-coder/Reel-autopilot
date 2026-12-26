import os,json,random,requests,numpy as np,soundfile as sf,post,music
SR=post.SR
FACES=['curious, one eyebrow raised','confused, deep frown, squinting','worried, biting lower lip','scared, wide eyes, tense open lips','shocked, jaw dropped, eyebrows high','terrified, screaming, mouth wide open','crying, tears running down the cheeks','frozen in horror, staring straight into the camera']
count=len(open('log.txt').readlines()) if os.path.exists('log.txt') else 0

def script():
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    who=random.choice(['woman','man'])
    ask=f'Write a 30-second suspense story for a faceless reel. Niche: "{post.NICHE}". The only person is one adult {who}; always use matching pronouns, third person. One place, one mystery, each line caused by the one before. Exactly 8 lines, at most 11 words each: hook, two clues, danger grows, a reveal explaining the clues, then line 8 is a cliffhanger question to the viewer. Check the logic. Do not repeat: {old}\nReply only JSON: {{"title":"","look":"age, hair, eye colour, clothes","caption":"ends with a question, then 5 hashtags including #fiction","lines":[{{"text":"","background":"setting in under 10 words","photo":"2-3 word stock search"}}]}}'
    r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+post.E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':ask}],'response_format':{'type':'json_object'}},timeout=180)
    if not r.ok: raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')
    s=json.loads(r.json()['choices'][0]['message']['content'])
    s['mood']=s['lines'][0]['photo']
    for l,face in zip(s['lines'],FACES):
        scene=f"Extreme close-up of the face of an adult {who}, {face}. Same {who}: {s['look']}. Background: {l['background']}"
        music.stock[scene]=l['photo'];l['photo']=scene
    print('STORY V2:',who,'| music track',count%24+1)
    return s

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
    cues=[boom]+random.sample([whoosh,swell,glitch,chime,creak,knock,heartbeat,thunder],len(clips)-2)+[sting]
    at=0
    for f,c in zip(cues,clips):
        start=max(0,at-int(SR*.2));x=f()[:n-start];a[start:start+len(x)]+=x;at+=len(c)
    sf.write('mix.wav',np.clip(a,-1,1),SR)

post.script=script;post.soundtrack=soundtrack;post.picture=music.picture
# SCENES V3: each line shows the scene first, then the reaction
face_story=post.script;draw=post.render;second={}

def scene_script():
    s=face_story()
    for l in s['lines']:
        face=l['photo'];word=music.stock[face];who=face.split(' adult ')[1].split(',')[0]
        scene=f"Wide shot, full body and surroundings, showing this moment: {l['text']} Setting: {l['background']}. The only person is an adult {who}, {s['look']}"
        close=face.replace('Extreme close-up of the face of','Head and shoulders shot, setting visible, of')
        music.stock[scene]=music.stock[close]=word;second[scene]=close;l['photo']=scene
    print('SCENES V3 running')
    return s

def two_pictures(query,mood):
    return music.picture(query,mood),music.picture(second[query],mood)

def two_shots(lines,clips,pics):
    ls=[];cs=[];ps=[]
    for l,c,p in zip(lines,clips,pics):
        w=l['text'].split();h=max(1,len(w)//2)
        cut=int((len(c)-6000)*len(' '.join(w[:h]))/len(' '.join(w)))
        ls+=[{'text':' '.join(w[:h])},{'text':' '.join(w[h:]) or w[-1]}];cs+=[c[:cut],c[cut:]];ps+=p
    draw(ls,cs,ps)

post.script=scene_script;post.picture=two_pictures;post.render=two_shots
if __name__=='__main__': post.main()
