import io,json,base64,requests,numpy as np,soundfile as sf,post
from PIL import Image,ImageOps
SR=post.SR
TONES={'suspense':([[45,52,57,60],[41,48,53,57],[43,50,55,58],[40,47,52,56]],.5,.022,.035,.11),
 'sad':([[45,52,57,60],[41,48,53,57],[48,52,55,60],[43,50,55,59]],.45,.025,.07,0),
 'happy':([[48,52,55,60],[43,50,55,59],[45,52,57,60],[41,48,53,57]],.25,.014,.07,.07),
 'epic':([[38,45,50,53],[34,41,46,50],[41,48,53,57],[36,43,48,52]],.25,.035,.04,.15)}
tone='suspense'
write_story=post.script
stock={};pixabay=post.picture

def script():
    global tone
    s=write_story()
    try:
        ask='For this story reply only JSON {"tone":"suspense, sad, happy or epic","scenes":[one per line]}. Each scene is a vivid picture description showing exactly what that line says. Repeat the same description of each character (age, hair, clothes) and place in every scene. No text, brands, famous people or known characters.\n'+json.dumps([l['text'] for l in s['lines']])
        r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+post.E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':ask}],'response_format':{'type':'json_object'}},timeout=120)
        d=json.loads(r.json()['choices'][0]['message']['content'])
        tone=d['tone'] if d['tone'] in TONES else tone
        for l,scene in zip(s['lines'],d['scenes']): stock[scene]=l['photo'];l['photo']=scene
    except Exception as e: print('Scene planning failed:',e)
    print('Music tone:',tone)
    return s

def picture(query,mood):
    account=post.E.get('CF_ACCOUNT','').strip();token=post.E.get('CF_TOKEN','').strip()
    if account and token:
        try:
            r=requests.post(f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/@cf/black-forest-labs/flux-1-schnell',headers={'Authorization':'Bearer '+token},json={'prompt':(query+'. Cinematic film still, dramatic lighting, subject centered, no text')[:2000],'steps':6},timeout=180)
            if not r.ok: raise RuntimeError(f'{r.status_code} {r.text[:200]}')
            img=Image.open(io.BytesIO(base64.b64decode(r.json()['result']['image']))).convert('RGB')
            print('AI picture made')
            return ImageOps.fit(img,(1188,2112))
        except Exception as e: print('AI picture failed:',e)
    else: print('No Cloudflare keys, using stock photo')
    return pixabay(stock.get(query,query),mood)

def soundtrack(clips):
    chords,step,pl,kl,dl=TONES[tone]
    n=sum(map(len,clips))+SR;t=np.arange(n)/SR
    hz=lambda m:440*2**((m-69)/12)
    music=np.zeros(n);bar=step*8
    for b in range(int(n/SR/bar)+1):
        a=int(b*bar*SR);z=min(n,int((b+1)*bar*SR));c=chords[b%4]
        if a>=z: break
        x=t[a:z]-t[a];env=np.minimum(1,x/.4)*np.minimum(1,(x[-1]-x)/.4+.05)
        music[a:z]+=sum(np.sin(2*np.pi*hz(m+12)*x) for m in c)*env*pl
        for i in range(8):
            s=a+int(i*step*SR);e=min(n,s+int(SR*.9))
            if s>=e: break
            y=np.arange(e-s)/SR;f=hz(c[[0,1,2,3,2,1,2,3][i]]+24)
            music[s:e]+=(np.sin(2*np.pi*f*y)+.3*np.sin(4*np.pi*f*y))*np.exp(-y*5)*np.minimum(1,y/.01)*kl
    beat=t%1.0;music+=dl*np.sin(2*np.pi*50*t)*(np.exp(-beat*18)+np.exp(-((beat-.28)%1)*18))
    at=0;rng=np.random.default_rng()
    for c in clips:
        m=min(int(SR*.45),n-at)
        music[at:at+m]+=np.convolve(rng.standard_normal(m),np.ones(12)/12,'same')*np.sin(np.linspace(0,np.pi,m))**3*.12;at+=len(c)
    v=np.concatenate(clips+[np.zeros(SR)]);v*=.9/max(np.abs(v).max(),.01)
    fade=np.minimum(1,(n-np.arange(n))/SR)
    music*=.06/max(np.sqrt(np.mean(music**2)),.001)
    sf.write('mix.wav',np.clip(v+music*fade,-1,1),SR)

post.script=script;post.picture=picture;post.soundtrack=soundtrack
if __name__=='__main__': post.main()
