import os,json,base64,subprocess,time,wave,datetime,io,requests
from PIL import Image,ImageDraw,ImageFont,ImageEnhance,ImageOps
E=os.environ;NICHE=E.get('NICHE') or 'short twist stories'

def gemini(model,body):
    for i in range(4):
        r=requests.post(f'https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent',headers={'x-goog-api-key':E['GEMINI_KEY'].strip()},json=body,timeout=300)
        if r.ok: return r.json()['candidates'][0]['content']['parts']
        if r.status_code in (400,401,403,404):
            try: m=r.json()['error']['message']
            except Exception: m=r.text[:300]
            raise RuntimeError(f'GEMINI REFUSED ({r.status_code}): {m}')
        time.sleep(30*(i+1))
    raise SystemExit('Gemini: '+r.text)

def script():
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    body={'contents':[{'parts':[{'text':f'Date {datetime.date.today()}. Write a 30-second faceless video that tells one short original story for the niche "{NICHE}". About 70 words. The first line must hook the viewer at once, tension builds, and the last line is a twist or payoff. Make it clearly fiction: invented characters only, no real people, not presented as news or a true event. End the caption with #fiction. Do not repeat these topics: {old}\nReply with only JSON: {{"title":"under 80 characters","caption":"post caption with 5 hashtags","lines":[{{"text":"max 9 words","photo":"2-4 word stock photo search matching the line"}}]}}'}]}],'tools':[{'google_search':{}}]}
    try: parts=gemini('gemini-3.8-flash',body)
    except (SystemExit, RuntimeError): del body['tools'];parts=gemini('gemini-3.8-flash',body)
    t=''.join(p.get('text','') for p in parts)
    return json.loads(t[t.index('{'):t.rindex('}')+1])

def voice(text):
    parts=gemini('gemini-3.8-flash-tts',{'contents':[{'parts':[{'text':text}]}],'generationConfig':{'responseModalities':['AUDIO'],'speechConfig':{'voiceConfig':{'prebuiltVoiceConfig':{'voiceName':E.get('VOICE') or 'Kore'}}}}})
    a=next(p['inlineData'] for p in parts if 'inlineData' in p);data=base64.b64decode(a['data'])
    if data[:4]==b'RIFF': open('voice.wav','wb').write(data)
    else:
        with wave.open('voice.wav','wb') as w: w.setnchannels(1);w.setsampwidth(2);w.setframerate(24000);w.writeframes(data)
    with wave.open('voice.wav') as w: return w.getnframes()/w.getframerate()

def frame(i,line):
    r=requests.get('https://pixabay.com/api/',params={'key':E['PIXABAY_KEY'],'q':line['photo'][:100],'image_type':'photo','orientation':'vertical','safesearch':'true','per_page':3},timeout=60)
    if not r.ok: raise SystemExit(f'Pixabay error {r.status_code}: check PIXABAY_KEY')
    p=r.json()['hits']
    img=Image.new('RGB',(1080,1920),(35,25,90))
    if p: img=ImageOps.fit(Image.open(io.BytesIO(requests.get(p[0]['largeImageURL'],timeout=60).content)).convert('RGB'),(1080,1920))
    img=ImageEnhance.Brightness(img).enhance(.55);d=ImageDraw.Draw(img)
    f=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf',76);rows=['']
    for w in line['text'].split():
        t=(rows[-1]+' '+w).strip()
        if d.textlength(t,font=f)>920 and rows[-1]: rows.append(w)
        else: rows[-1]=t
    for n,row in enumerate(rows): d.text((540,960+(n-(len(rows)-1)/2)*105),row,font=f,fill='white',anchor='mm',stroke_width=4,stroke_fill='black')
    img.save(f'{i}.jpg')

def buffer(query,variables=None):
    r=requests.post('https://api.buffer.com',headers={'Authorization':'Bearer '+E['BUFFER_KEY']},json={'query':query,'variables':variables or {}},timeout=120).json()
    if r.get('errors'): raise SystemExit('Buffer: '+json.dumps(r['errors']))
    return r['data']

s=script();L=s['lines'];dur=voice(' '.join(l['text'] for l in L));words=sum(len(l['text'].split()) for l in L)
with open('list.txt','w') as out:
    for i,l in enumerate(L):
        frame(i,l);out.write(f"file '{i}.jpg'\nduration {dur*len(l['text'].split())/words:.3f}\n")
    out.write(f"file '{len(L)-1}.jpg'\n")
subprocess.run('ffmpeg -y -f concat -i list.txt -i voice.wav -vf fps=30,format=yuv420p -c:v libx264 -c:a aac -shortest -movflags +faststart reel.mp4',shell=True,check=True)

tag=f"reel-{int(time.time())}";repo=E['GITHUB_REPOSITORY']
subprocess.run(['gh','release','create',tag,'reel.mp4','--title',tag,'--notes',s['title']],check=True)
url=f'https://github.com/{repo}/releases/download/{tag}/reel.mp4'

channels=[]
for o in buffer('query{account{organizations{id}}}')['account']['organizations']:
    channels+=buffer('query($i:ChannelsInput!){channels(input:$i){id service}}',{'i':{'organizationId':o['id']}})['channels']
failed=[]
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
open('log.txt','a').write(s['title']+'\n')
if failed or not channels: raise SystemExit('Failed: '+str(failed or 'no channels connected'))
