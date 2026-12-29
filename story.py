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
        a,sr=k.create(l['text'],voice=state.get('voice','am_michael'),speed=0.92,lang='en-us')
        out.append(np.concatenate([a,np.zeros(int(sr*.45))]))
    return out

def shade():
    y,x=np.mgrid[0:H,0:W]
    a=np.clip(((x/W-.5)**2+(y/H-.5)**2)*1.6,0,.75)+.35*np.exp(-((y-1430)/230)**2)
    s=Image.new('RGBA',(W,H));s.putalpha(Image.fromarray((np.clip(a,0,.8)*255).astype('uint8')));return s

def caption(img,words,active,age):
    f=ImageFont.truetype(FONT,int(96*(.8+.2*min(1,age/.12))));d=ImageDraw.Draw(img)
    rows=[[]]
    for i,w in enumerate(words):
        if rows[-1] and d.textlength(' '.join([words[j] for j in rows[-1]]+[w]),font=f)>940: rows.append([])
        rows[-1].append(i)
    for n,row in enumerate(rows):
        x=(W-d.textlength(' '.join(words[i] for i in row),font=f))/2;y=1430+(n-(len(rows)-1)/2)*125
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
        if c['service'] not in s.get('services',('tiktok','facebook')): continue
        post={'channelId':c['id'],'text':s['caption'],'schedulingType':'automatic','mode':'addToQueue','assets':[{'video':{'url':url}}]}
        if c['service']=='youtube': post['metadata']={'youtube':{'title':s['title'][:100],'categoryId':'1','madeForKids':False,'isAiGenerated':True}}
        if c['service']=='tiktok': post['metadata']={'tiktok':{'isAiGenerated':True}}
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

STYLE='High-quality cinematic 3D animation, creatures are eerie menacing monsters with real anatomy, limbs, claws and teeth, never round blobs or cute mascots, no gore, clearly animated not photographic, original characters not from any franchise, expressive faces, moody cinematic light, stylish teen adventure look, mature not babyish, atmospheric mystery'
CREATURES={'The Thorn Beast':'a huge gaunt beast with grey owl feathers over its shoulders, pale birch-branch antlers, long black talons, a fanged muzzle, sad silver eyes, brambles coiled around its arms, a ragged dark blue cloak',
 'The Wide Smile':'a very tall thin figure with ash-grey skin, an oversized bald head, a far too wide grin of small crowded teeth, tiny white pupils, long fingers, a torn dark green raincoat',
 'The Crawler':'a bony sand-coloured creature that moves on all fours with backwards-bending elbows, huge round amber eyes, a long jaw of uneven teeth, patchy wiry hair',
 'The Hollow Woman':'a pale woman-shaped spirit with deep empty black eye sockets, long dripping black hair, cracked porcelain-like skin, a faded grey nightgown, bare feet above the ground',
 'The Night Goblin':'a small hunched blue-grey creature with enormous bloodshot yellow eyes, pointed needle teeth, thin stick limbs, clawed toes, wisps of black hair',
 'The Tall Mask':'a towering stilt-legged stranger with a smooth cracked wooden mask, a painted crooked smile, a moth-eaten black coat and a crooked tall hat'}
HUMANS={'Mimi':('a 6-year-old girl, short dark wavy hair, big brown eyes, brown plaid shirt, shorts','af_sky'),
 'Nia':('an 8-year-old Black girl, big puffy curly hair, round gold glasses, yellow shirt, denim dungarees','af_sky'),
 'Theo':('a 10-year-old boy, brown skin, curly black hair, beige cap, brown dungarees','am_puck'),
 'Ellie':('a 9-year-old girl, wavy blonde hair, freckles, rust red pinafore','af_sky'),
 'Jay':('an 18-year-old Black man, long locs with shaved sides, gold earring, yellow hoodie, dark jacket','am_puck'),
 'Tariq':('a 20-year-old man, warm brown skin, curly dark hair, amber eyes, white collared shirt','am_michael'),
 'Amara':('a 23-year-old Black woman, large curly afro, gold hoop earrings, mustard yellow sweater','af_bella'),
 'Isabel':('a 26-year-old Latina woman, long wavy brown hair, olive embroidered jacket, black skirt','af_heart'),
 'Leo':('a 28-year-old man, swept-back dark hair, grey-blue eyes, long black hooded coat over a white shirt','am_michael'),
 'Mr Otieno':('a 48-year-old Black man, greying short hair, moustache, checked brown jacket','am_michael'),
 'Grandma Rose':('a 74-year-old woman, silver bun, small spectacles, pink cardigan','bf_emma'),
 'Grandpa Musa':('a 78-year-old Black man, white beard, flat cap, green knitted cardigan, walking stick','am_michael')}
TITLES=['The Forbidden Love','Beauty and the Beast','The Naughty Child Who Never Listened','The House by the Hill','The Haunted Forest','Something Appeared','The Face Behind the Bedroom Window','Something Was Standing at the End of My Bed','The Stranger Who Appeared in Every Family Photo','I Saw Someone Watching Me From the Ceiling','There Was a Little Girl Standing in the Empty Road','Something Was Hiding Behind the Shower Curtain','The Man Who Appeared in My Mirror Wasn\'t Me','I Woke Up to Find Someone Standing Beside Me','My Security Camera Captured Someone Who Wasn\'t There','Something Followed Me Home From the Forest','The Elevator Opened to a Floor That Didn\'t Exist','I Heard My Mother Calling, But She Wasn\'t Home','A Stranger Was Sitting in My Back Seat','The Shadow That Moved When I Didn\'t','Someone Kept Knocking From Inside My Wardrobe','The Child in the Photograph Wasn\'t Human','Every Night, The Same Woman Stood Outside','My Neighbour\'s House Had Been Empty for 20 Years','I Checked the Baby Monitor and Saw Something Terrifying','The Figure at the Window Disappeared When I Blinked']
current=''

def script():
    global state,current
    try: state=json.load(open(SERIES))
    except Exception: state={}
    try: past=json.load(open('universe.json'))[-12:]
    except Exception: past=[]
    if state.get('v')!=22:
        state={'v':22,'part':1,'parts':random.choice([3,4,5]) if random.random()<.35 else 1,'creature':random.choice(list(CREATURES)),'humans':random.sample(list(HUMANS),random.choice([1,2])),'story':'','outline':[],'setting':''}
    state.setdefault('track',count)
    if state['part']==1 and not state.get('name'):
        used={p.get('name') for p in past};state['name']=next((x for x in ('The Forbidden Love','Beauty and the Beast','The Naughty Child Who Never Listened') if x not in used),None) or random.choice([x for x in TITLES if x not in used] or TITLES)
        h=random.choice(list(HUMANS));state['humans']=[h]+random.sample([x for x in HUMANS if x!=h],random.choice([0,0,1]));state['voice']=HUMANS[h][1]
        if state['name']=='The Forbidden Love':
            state['humans']=[random.choice(['Amara','Isabel']),random.choice(['Tariq','Leo'])];state['voice']=HUMANS[state['humans'][0]][1];state['parts']=3
    if state.get('name')=='Beauty and the Beast' and state['part']==1:
        state.update(creature='The Thorn Beast',humans=['Amara'],voice=HUMANS['Amara'][1],parts=4)
    if state.get('name')=='The Naughty Child Who Never Listened' and state['part']==1:
        state.update(humans=['Theo','Grandma Rose'],voice=HUMANS['Theo'][1],parts=3)
    k=state['part'];n=state['parts'];current=state['creature']
    people=state.get('people') or {current:CREATURES.get(current,current),**{h:HUMANS[h][0] for h in state['humans'] if h in HUMANS}}
    end='a memorable happy or surprising ending' if k==n else 'a cliffhanger the next part continues exactly'
    tone=random.choice(['spooky mystery','clever mystery','treasure adventure','survival adventure without injury','strange discovery'])
    brief=f'The story is titled "{state["name"]}" and must deliver exactly that moment. Narrate in first person as the first listed human ("I"), in words suiting that age. Children are never hurt, grabbed or in graphic danger, and end up safe or the story stops on a mystery. The creature is what appears; build dread, reveal it slowly. Choose the setting the title needs, such as a house, forest, road, car or old building, not necessarily a city. ' if state.get('name') else ''
    if state.get('name')=='The Forbidden Love': brief+='This is a tasteful, mysterious romance between the two adult humans: something forbids them to meet, and the creature guards that secret. Longing and suspense, nothing sexual. '
    if state.get('name')=='Beauty and the Beast': brief+='Write an original retelling of the old French fairy tale with these characters and new events, borrowing nothing from any film version: a mysterious cursed house, fear turning to trust, a tasteful romance between adults. The Thorn Beast is the Beast. '
    if state.get('name')=='The Naughty Child Who Never Listened': brief+='A spooky but safe cautionary tale: Theo keeps ignoring Grandma Rose, breaks one clear warning, meets the creature, learns why it mattered and gets home safe. No punishment or harm. '
    draft=ask_groq(brief+f'You are an animated film director and screenwriter making part {k} of {n} of an original story family-friendly mystery and adventure with strong teen and general audience appeal, never preschool style: smart clues, real stakes, natural dialogue, no baby talk, moral lectures or nursery humour. Tone: {tone}. Let the story decide the setting and vary it: city rooftops, coast, forest, school, station, desert, space or anywhere it needs. No gore, injury, death, weapons or cruelty; nobody is taken or harmed; never suggest the creature is real. Characters, never change them: {people}. Story so far: {state["story"]}\nPlan: {state["outline"]}\nSetting: {state["setting"]}\nPast episodes, do not repeat their plots: {past}\nExactly 9 scenes, 11 to 12 words each, each following from the one before. Scene 1 is a visually surprising hook, then introduce, build the mystery, twist, and {end}. A scene may be a short quote spoken by one character: then set speaker to that name, else narrator. "expression" is the exact facial expression of each visible character (warm smile, wide eyes, frown), and "gesture" is the exact hand action named in the line (adjusting spectacles with fingers on the frame), never a neutral pose. If a line or moment calls for a silhouette or unseen creature, list it in "hidden", not fully shown. Each "who" lists only characters physically present in that shot; someone heard by voice, phone, radio or memory is never listed or drawn, and there are no holograms or floating portraits unless the story truly needs one. Each "image" names each character, has at most two characters, shows only the exact narrated moment: who, where they stand, action, facial expression, background, time, weather, lighting, objects. "cta" is one playful, not frightening, line asking viewers to like and subscribe{" to see what happens next" if k<n else ""}.\nReply only JSON: {{"title":"max 6 words","setting":"","outline":["per part"],"summary":"","cta":"","caption":"a question and 5 hashtags","lines":[{{"text":"","speaker":"","who":["Name"],"image":"","expression":"","gesture":"","hidden":["Name"],"shot":"","move":"push_in, pull_out, pan_left or pan_right","weather":"rain, fog, fireflies, leaves, snow or none","sfx":"footsteps, creak, knock, engine, creature, wind, crickets, heartbeat, magic, silence or none"}}]}}')
    d=ask_groq('Quality control: fix any scene where the image does not match its line, something happens too early, place, time, weather or positions change without reason, a sound has no visible cause, content feels babyish or is too disturbing for a family, or the ending fails. Keep the same JSON keys and 9 scenes. Reply only corrected JSON.\n'+json.dumps(draft))
    if len(d.get('lines',[]))<6: d=draft
    d={**draft,**d}
    state['people']=people
    state['setting']=state['setting'] or d.get('setting','')
    state['outline']=state['outline'] or d.get('outline',[])
    state['story']+=f" Part {k}: {d.get('summary','')}"
    d['title']=(state.get('name') or d.get('title') or 'Something Appeared')[:60]+(f' - Part {k} of {n}' if n>1 else '')
    call=d.get('cta') or 'Like and subscribe for another creature story!'
    d['caption']=call+' '+(d.get('caption') or '#cartoon #animation #story #shorts #fiction')
    for i,l in enumerate(d['lines']):
        l.update(photo=i,head=d['title'],who=l.get('who') or [],image=l.get('image') or l['text'])
    last=dict(d['lines'][-1],text=call,sfx='none');last.pop('voice',None);d['lines'].append(last)
    d['mood']='';shots.clear();shots.extend(d['lines']);made.clear();cues.clear()
    cues.extend(l.get('sfx','none') for l in d['lines'])
    record.update(name=state.get('name'),title=d['title'],creature=current,summary=d.get('summary',''))
    json.dump({'id':int(time.time()),'part':k,'parts':n,'bible':people,**d},open('story.json','w'),indent=1)
    print('CREEPY V30: part',k,'of',n,'|',current,'|',d['title'])
    return d

made={};cues=[];record={}
SERIES='preview_series.json' if os.environ.get('PREVIEW')=='true' else 'series.json'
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
    try: saved=json.load(open('refs19.json'))
    except Exception: saved={}
    if name not in saved:
        img=draw_picture(f"{STYLE}. Character design reference, full body, front view, plain grey background: {state['people'][name]}.",size=(512,512))
        img.thumbnail((448,448));b=io.BytesIO();img.save(b,'JPEG',quality=88)
        saved[name]=base64.b64encode(b.getvalue()).decode()
        json.dump(saved,open('refs19.json','w'));subprocess.run(['git','add','refs19.json'])
    return base64.b64decode(saved[name])

shots=[]
def picture(i,mood):
    if shots[i]['text'].startswith('Follow and') and i-1 in made: return made[i-1]
    l=shots[i];said=l['image']
    names=[x for x in state['people'] if x in l['who'] or x in said][:4]
    hidden=[x for x in (l.get('hidden') or []) if x in CREATURES]
    if 'silhouette' in (l['text']+' '+said).lower(): hidden+=[x for x in names if x in CREATURES]
    names=[x for x in names if x not in hidden]
    who=' '.join(f"{x} is the character in image {j}: {state['people'][x]}." for j,x in enumerate(names))
    act=f"Most important: {l.get('gesture','')}. Facial expression: {l.get('expression','')}, clearly visible. Change the face and hands from the neutral reference. " if names else ''
    if hidden:
        for x in set(hidden): l['image']=l['image'].replace(x,'a dark shape')
        act+=f"{', '.join(sorted(set(hidden)))} appears ONLY as a solid black backlit monster silhouette, no face, no colours, no skin detail. "
    prompt=f"{act}{STYLE}. Vertical, full frame with no borders. {l.get('shot','')} shot: {l['image']}. {state.get('setting','')}. {who} {f'Exactly {len(names)} character(s) in the whole picture, each once.' if names else 'An empty scene showing only the place and objects, completely deserted.'} Keep identity, colours and clothing as in the reference images, but use the new pose and expression. Candid moment, eyes on the action, never looking at the camera. Natural hands. No text, logos, brand names, trademarks or watermarks."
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

def weather(img,kind,f):
    d=ImageDraw.Draw(img,'RGBA');r=np.random.default_rng(7)
    for i in range(160 if kind in ('rain','snow') else 30):
        x,y,v=r.random()*W,r.random()*H,r.random()+.5
        if kind=='rain': y=(y+f*55*v)%H;d.line((x,y,x-8,y+45),fill=(200,220,255,110),width=3)
        elif kind=='snow': y=(y+f*6*v)%H;x+=np.sin(f/15+i)*20;d.ellipse((x,y,x+7*v,y+7*v),fill=(255,255,255,190))
        elif kind=='fireflies': x+=np.sin(f/20+i)*60;y+=np.cos(f/27+i)*60;a=int(90+90*np.sin(f/6+i));d.ellipse((x-10,y-10,x+10,y+10),fill=(255,230,90,a//3));d.ellipse((x-4,y-4,x+4,y+4),fill=(255,250,170,a))
        elif kind=='leaves': x=(x+f*7*v)%W;y=(y+f*5*v)%H;d.ellipse((x,y,x+22,y+11+6*np.sin(f/5+i)),fill=(190,110,40,200))
        elif kind=='fog': x=(x+f*3*v)%(W+600)-300;y=H*.62+y*.38;d.ellipse((x-200,y-45,x+200,y+45),fill=(210,220,235,12))

def render(lines,clips,pics):
    p=subprocess.Popen(['ffmpeg','-v','error','-y','-f','rawvideo','-pix_fmt','rgb24','-s',f'{W}x{H}','-r',str(FPS),'-i','-','-i','mix.wav','-c:v','libx264','-preset','veryfast','-crf','21','-pix_fmt','yuv420p','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart','reel.mp4'],stdin=subprocess.PIPE)
    over=shade();total=sum(map(len,clips))/SR;done=0
    for l,c,img in zip(lines,clips,pics):
        dur=len(c)/SR;words=l['text'].upper().split();weights=np.cumsum([len(w)+1 for w in words]);move=l.get('move','push_in')
        for k in range(round((done+dur)*FPS)-round(done*FPS)):
            t=k/FPS;m=t/dur
            z=.96-.1*m if move=='push_in' else .86+.1*m if move=='pull_out' else .88
            if dur>4 and m>.5: z-=.14
            fx=m if move=='pan_right' else 1-m if move=='pan_left' else .5
            cw,ch=1188*z,2112*z;x,y=(1188-cw)*fx,(2112-ch)*.45
            fr=img.resize((W,H),Image.BICUBIC,box=(x,y,x+cw,y+ch))
            weather(fr,l.get('weather'),round(done*FPS)+k);fr.paste(over,(0,0),over);heading(fr,l['head'])
            i=min(len(words)-1,int(np.searchsorted(weights,weights[-1]*t/max(dur-.45,.1),'right')))
            g=i//3*3;start=(weights[g-1] if g else 0)/weights[-1]*(dur-.45)
            caption(fr,words[g:g+3],i-g,max(0,t-start))
            p.stdin.write(fr.tobytes())
        done+=dur
    p.stdin.close()
    if p.wait(): raise SystemExit('ffmpeg failed')

def save():
    nxt=dict(state,part=state['part']+1) if state['part']<state['parts'] else {}
    json.dump(nxt,open(SERIES,'w'))
    try: past=json.load(open('universe.json'))
    except Exception: past=[]
    json.dump((past+[record])[-200:],open('universe.json','w'));subprocess.run(['git','add','universe.json'])
    subprocess.run(['git','add',SERIES])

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
    i=state.get('track',count)%24;style=i%4;key=(i*5)%7-3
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

def engine(): x=t(2.5);return (np.sign(sine(48,x))*.12+noise(len(x),60)*.5)*np.sin(np.pi*x/2.5)
def wind(): x=t(3);return noise(len(x),90)*np.sin(np.pi*x/3)**2*1.6
def crickets(): x=t(2.5);return sine(4300,x)*(sine(28,x)>0)*(sine(1.6,x)>0)*.05
def magic(): x=t(1.2);return sum(sine(f,x)*np.exp(-((x-i*.12)%9)*7) for i,f in enumerate((784,988,1175,1568)))*.07
def creature():
    pitch={'The Wide Smile':140,'The Crawler':260,'The Hollow Woman':520,'The Night Goblin':380,'The Tall Mask':75,'The Thorn Beast':90}.get(current,200);x=t(.9)
    return np.sin(2*np.pi*np.cumsum(pitch*(1+.35*sine(5,x)+.3*x))/SR)*np.sin(np.pi*x/.9)*.3

def soundtrack(clips):
    n=sum(map(len,clips))+SR
    v=np.concatenate(clips+[np.zeros(SR)]);v*=.9/max(np.abs(v).max(),.01)
    files=sorted(f for f in os.listdir('.') if f.lower().startswith('music') and f.lower().endswith(('.mp3','.m4a','.wav','.ogg')))
    if files:
        pick=state.get('file') if state.get('file') in files else files[state.get('track',count)%len(files)];state['file']=pick;print('Music file:',pick)
        raw=subprocess.run(['ffmpeg','-v','error','-i',pick,'-f','f32le','-ac','1','-ar',str(SR),'-'],capture_output=True,check=True).stdout
        bed=np.resize(np.frombuffer(raw,np.float32).astype(float),n)
        bed*=.07/max(np.sqrt(np.mean(bed**2)),.001)
    else: bed=track(n)
    music=bed*np.linspace(.7,1.2,n)*np.minimum(1,(n-np.arange(n))/SR)
    music+=noise(n,200)*.12
    kit={'footsteps':footsteps,'creak':creak,'knock':knock,'breathing':breathing,'thunder':thunder,'whisper':whisper,'glass':glass,'heartbeat':heartbeat,'engine':engine,'wind':wind,'crickets':crickets,'magic':magic,'creature':creature}
    at=0;a=np.zeros(n)
    for cue,c in zip(cues,clips):
        if cue=='silence': music[max(0,at-SR):at+SR//2]*=.05
        elif cue in kit:
            x=kit[cue]()[:n-at];a[at:at+len(x)]+=x*.6
        at+=len(c)
    sf.write('mix.wav',np.clip(v+music+a,-1,1),SR)

def youtube_run():
    try: y=json.load(open('youtube.json'))
    except Exception: print('No new reel for YouTube yet.');return
    if y.get('sent'): print('Already sent to YouTube.');return
    real_publish(dict(y,services=('youtube',)),y['url'])
    json.dump(dict(y,sent=True),open('youtube.json','w'));subprocess.run(['git','add','youtube.json'])

def mark(name,data):
    json.dump(data,open(name,'w'));subprocess.run(['git','add',name])

def load(name):
    try: return json.load(open(name))
    except Exception: return {}

def main():
    live=E.get('PREVIEW')!='true';launch=live and load('launch.json').get('v')!=22;early=time.gmtime().tm_hour<14
    if E.get('YOUTUBE')=='true' and not launch: return youtube_run()
    held=load('pending.json')
    if live and not launch and held and not held.get('sent'):
        real_publish(held,held['url']);mark('pending.json',dict(held,sent=True));return
    s=script();L=s['lines'];clips=narrate(L);soundtrack(clips)
    render(L,clips,[picture(l['photo'],s['mood']) for l in L])
    tag=f"reel-{int(time.time())}";repo=E['GITHUB_REPOSITORY']
    subprocess.run(['gh','release','create',tag,'reel.mp4','story.json','--title',tag,'--notes',s['title']],check=True)
    open('log.txt','a').write(s['title']+'\n')
    if E.get('PREVIEW')=='true': save();print('PREVIEW ONLY: watch it under Releases. Nothing was posted.')
    else:
        url=f'https://github.com/{repo}/releases/download/{tag}/reel.mp4'
        json.dump({'url':url,'title':s['title'],'caption':s['caption']},open('youtube.json','w'));subprocess.run(['git','add','youtube.json'])
        if launch and early:
            real_publish(dict(s,services=('youtube',)),url);save()
            mark('youtube.json',{'url':url,'title':s['title'],'caption':s['caption'],'sent':True})
            mark('pending.json',{'url':url,'title':s['title'],'caption':s['caption']})
        else:
            if launch: s['services']=('youtube','tiktok','facebook')
            publish_and_save(s,url)
        if launch: mark('launch.json',{'v':22})

if __name__=='__main__': main()
