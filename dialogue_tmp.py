import asyncio, os
from core.project import load_project, save_project
from core.ai.script import get_provider, _clean_narration
from core.ai.dialogue_extract import extract_panel_dialogues
from core.ai.episode_rewrite import rewrite_episode
from core.audio.mixer import process_segment_audio_and_timing
from core.editor.project_sync import ensure_timeline
from core.editor.model import Timeline, TimelineClip
from core.agent.autopilot import auto_edit
from core.editor.render import render_timeline
p=load_project('acceptance/full_chapter_clean.json')
p.cast=[{'name':'Ji-u','description':'A mocked noob player who upgrades a wooden stick to +99.'},{'name':'The witch','description':'A dismissive veteran player.'}]
p.settings['description']="+99 Reinforced Wooden Stick: Ji-u enters Chrono Life, is ridiculed as a noob, and turns a wooden stick into a +99 weapon."
provider=get_provider('deepseek', model='deepseek-chat')
n=extract_panel_dialogues(p,provider)
print('dialogue panels',n,flush=True)
save_project(p,'acceptance/full_chapter_dialogue.json')
n=rewrite_episode(p,provider)
print('rewritten',n,flush=True)
for seg in p.segments:
    seg.audio.file=None; seg.audio.duration=None; seg.narration=_clean_narration(seg.narration)
p.settings['voice']='am_michael'; p.settings['voice_profile']={'provider':'kokoro','voice':'am_michael','rate':'0%','pitch':'+0Hz','style':'conversational','master':True}
asyncio.run(process_segment_audio_and_timing(p,provider))
for seg in p.segments:
    seg.narration=_clean_narration(seg.narration)
    if seg.audio.duration: seg.visual.end=seg.visual.start+max(0.5,float(seg.audio.duration)+0.12)
p.settings.pop('sequences',None); p.settings.pop('active_sequence',None); ensure_timeline(p)
t=auto_edit(Timeline.from_project(p),p)
amb=os.path.abspath('samples/audio/pro_ambient.wav')
t.add(TimelineClip(source_path=amb,start=0.0,duration=min(t.duration,180.0),track=2,media_type='audio',role='audio',name='Original ambient bed',audio_bus='music',volume=0.08,duck=True,duck_level=0.25))
save_project(p,'acceptance/full_chapter_dialogue.json')
render_timeline(t,'acceptance/full_chapter_dialogue.mp4',p.settings)
print('done',len(t.clips),round(t.duration,1),flush=True)
