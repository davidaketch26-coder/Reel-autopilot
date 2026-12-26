import os,json,wave,requests,numpy as np,soundfile as sf,post,music
SR=post.SR
def script():
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    ask=f'Write a 30-second suspense story for a faceless reel. Niche: "{post.NICHE}". One adult main character, one place, one mystery. Every line must follow logically from the line before, in plain English a child could follow. 8 lines, at most 11 words each: 1 hook, 2-3 a clear clue, 4-6 danger grows, 7 a reveal that explains the clue, 8 a cliffhanger question to the viewer about what happens next. Check the logic before answering. Do not repeat these titles: {old}\nReply only JSON: {{"title":"","hero":"fixed look: age, face, hair, clothes","tone":"suspense, sad or epic","caption":"ends with a question, then 5 hashtags including #fiction","lines":[{{"text":"","emotion":"facial expression, changing: curious, confused, uneasy, scared, terrified, shocked","scene":"what we see in that line: setting, action, camera angle","photo":"2-3 word stock search"}}]}}'
    r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+post.E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':ask}],'response_format':{'type':'json_object'}},timeout=180)
    if not r.ok: raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')
    s=json.loads(r.json()['choices'][0]['message']['content'])
    music.tone=s['tone'] if s['tone'] in music.TONES else 'suspense'
    s['mood']=s['lines'][0]['photo']
    for l in s['lines']:
        scene=f"Close shot of {s['hero']}, face clearly {l['emotion']}, strong {l['emotion']} expression. {l['scene']}"
        music.stock[scene]=l['photo'];l['photo']=scene
    return s

def t(sec): return np.arange(int(SR*sec))/SR
def noise(n,smooth): return np.convolve(np.random.standard_normal(n),np.ones(smooth)/smooth,'same')
def whoosh(): x=t(.45);return noise(len(x),6)*np.sin(np.pi*x/.45)**3*.35
def swell(): x=t(.6);return noise(len(x),20)*(x/.6)**4*.9
def boom(): x=t(.8);return np.sin(2*np.pi*(70*x-25*x*x))*np.exp(-x*5)*.5
def glitch(): x=t(.3);return np.sign(np.sin(2*np.pi*180*x))*(np.sin(2*np.pi*23*x)>0)*.1
def chime(): x=t(.9);return (np.sin(2*np.pi*880*x)+np.sin(2*np.pi*1318*x))*np.exp(-x*5)*.09
def creak(): x=t(.7);return np.sin(2*np.pi*np.cumsum(300+120*np.sin(2*np.pi*4*x))/SR*1)**9*np.sin(np.pi*x/.7)*.15

def soundtrack(clips):
    music.soundtrack([np.concatenate(clips)])
    with wave.open('mix.wav') as w: a=np.frombuffer(w.readframes(w.getnframes()),'int16')/32767
    fx=[swell,creak,chime,glitch,whoosh];np.random.shuffle(fx)
    cues=[boom]+[fx[i%5] for i in range(len(clips)-1)];cues[-1]=boom
    at=0
    for f,c in zip(cues,clips):
        x=f();start=max(0,at-int(SR*.25));x=x[:len(a)-start]
        a[start:start+len(x)]+=x;at+=len(c)
    sf.write('mix.wav',np.clip(a,-1,1),SR)

post.script=script;post.soundtrack=soundtrack;post.picture=music.picture
if __name__=='__main__': post.main()
