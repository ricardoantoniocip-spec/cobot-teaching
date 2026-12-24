# Spoken test sentences for app.test.cjs, in three languages and two voices: python make_app_sounds.py OUT (needs the voice tools of tools/make_voice.py)
import os, sys, re, json, numpy as np, torch, scipy.io.wavfile as w, librosa
src=open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'../tools/make_voice.py')).read(); exec(re.search(r'def tidy.*?\n\n\n',src,re.S)[0])
from pocket_tts import TTSModel
torch.set_num_threads(4); OUT=sys.argv[1]; os.makedirs(OUT,exist_ok=True); idx=[]
S=dict(en=('english',["Hey Kimmy, can you get me the glass?","Stop!","Can you bring me the banana?","How are you today?","I'm fine, thank you.","What can you see?","Put it back, please.","Turn around.","Tell me a joke.","I feel a bit lonely today.","Yes, please.","Where are my glasses?"]),
nl=('dutch',["Hoi Kimmy, kun je mijn bril pakken?","Stop!","Pak de banaan, alsjeblieft.","Hoe gaat het met je?","Goed, dank je wel.","Wat zie je?","Zet het maar terug.","Draai je om.","Vertel eens een grap.","Ik voel me een beetje alleen.","Ja, graag.","Ik heb dorst."]),
pt=('portuguese',["Olá Kimmy, traga-me a maçã, por favor.","Para!","Podes trazer a banana?","Como estás hoje?","Estou bem, obrigado.","O que é que vês?","Põe no lugar, por favor.","Vira-te para trás.","Conta uma piada.","Sinto-me um pouco sozinho.","Sim, por favor.","Tenho sede."]))
for l,(m,xs) in S.items():
    t=TTSModel.load_model(language=m)
    for v in ('michael','alba'):
        s=t.get_state_for_audio_prompt(v)
        for i,x in enumerate(xs):
            a=tidy(t.generate_audio(s,x).numpy().astype(np.float32),t.sample_rate); a=librosa.resample(a,orig_sr=t.sample_rate,target_sr=16000)
            a=np.concatenate([np.zeros(4000),a,np.zeros(10000)])+np.random.randn(len(a)+14000)*.003
            f=f'{l}_{v}_{i}.wav'; w.write(os.path.join(OUT,f),16000,(np.clip(a,-1,1)*32000).astype('int16')); idx.append([f,l,x])
json.dump(idx,open(os.path.join(OUT,'index.json'),'w'))
