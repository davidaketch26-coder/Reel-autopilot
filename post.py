import os,json,base64,subprocess,time,wave,datetime,io,requests
from PIL import Image,ImageDraw,ImageFont,ImageEnhance,ImageOps
E=os.environ;NICHE=E.get('NICHE') or 'short twist stories'
k=E.get('GROQ_KEY','').strip();print('gsk:',k.startswith('gsk_'),'length:',len(k))

def script():
    old=open('log.txt').read()[-3000:] if os.path.exists('log.txt') else ''
    prompt=f'Write a 30-second faceless video telling one short original story for the niche "{NICHE}". About 70 words. The first line hooks the viewer at once, tension builds, and the last line is a twist. Clearly fiction: invented characters only, no real people, not presented as true. Do not repeat these titles: {old}\nReply with only JSON: {{"title":"under 80 characters","caption":"post caption with 5 hashtags, including #fiction","lines":[{{"text":"max 9 words","photo":"2-4 word stock photo search matching the line"}}]}}'
    r=requests.post('https://api.groq.com/openai/v1/chat/completions',headers={'Authorization':'Bearer '+E['GROQ_KEY'].strip()},json={'model':'openai/gpt-oss-120b','messages':[{'role':'user','content':prompt}],'response_format':{'type':'json_object'}},timeout=180)
    if not r.ok: raise SystemExit(f'GROQ REFUSED ({r.status_code}): {r.text[:300]}')
    return json.loads(r.json()['choices'][0]['message']['content'])

def voice(text):
    v='en_US-lessac-medium'
    subprocess.run(['python','-m','piper.download_voices',v],check=True)
    subprocess.run(['python','-m','piper','-m',v,'-f','voice.wav','--',text],check=True)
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
