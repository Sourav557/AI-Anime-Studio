import asyncio, os, sys
from core.project import Project, save_project, Segment, Visual, Dialogue, Audio
from core.ingest_comic import ingest_comic_folder
from core.ai.script import get_provider, generate_story_outline, generate_segment_narration
from core.ai.story_bible import generate_story_bible
from core.ai.story_plan import generate_story_plan
from core.ai.vision import analyze_comic_panel
from core.audio.mixer import process_segment_audio_and_timing
from core.editor.project_sync import ensure_timeline
from core.editor.model import Timeline, TimelineClip
from core.agent.autopilot import auto_edit
from core.editor.render import render_timeline
folder=r'E:\datasets\qa_webtoon_full'
p=Project(name='full_chapter_demo',source_type='comic',source_files=[folder])
p.settings.update({'width':1080,'height':1920,'fps':30,'frame_fill':'blur','caption_mode':'burn_in','voice':'am_michael','voice_profile':{'provider':'kokoro','voice':'am_michael','rate':'0%','pitch':'+0Hz','style':'conversational','master':True}})
for s in ingest_comic_folder(folder):
    p.add_segment(Segment(id=s['id'],visual=Visual(**s['visual']),dialogue=[Dialogue(**d) for d in s['dialogue']],analysis=s['analysis'],narration=s['narration'],word_budget=s['word_budget'],audio=Audio(**s['audio']),characters=s['characters'],hook_score=s['hook_score'],user_edited=s['user_edited']))
print('segments',len(p.segments),flush=True)
provider=get_provider('gemini',model='gemini-3.5-flash')
for i,seg in enumerate(p.segments,1):
    a,c=analyze_comic_panel(seg,p,provider); seg.analysis=a or seg.analysis; seg.characters=c
    print('vision',i,flush=True)
generate_story_bible(p,provider); generate_story_outline(p,provider); generate_story_plan(p,provider)
print('story plan ready',flush=True)
generate_segment_narration(p,provider)
print('narration ready',flush=True)
asyncio.run(process_segment_audio_and_timing(p,provider))
from core.ai.script import _clean_narration
for seg in p.segments:
    seg.narration=_clean_narration(seg.narration)
    if seg.audio.duration: seg.visual.end=seg.visual.start+max(0.5,float(seg.audio.duration)+0.12)
save_project(p,'acceptance/full_chapter.json')
ensure_timeline(p); t=auto_edit(Timeline.from_project(p),p)
bed=TimelineClip(source_path=os.path.abspath('samples/audio/pro_ambient.wav'),start=0.0,duration=min(t.duration,180.0),track=2,media_type='audio',role='audio',name='Original ambient bed',audio_bus='music',volume=0.08,duck=True,duck_level=0.25)
t.add(bed)
active=str(p.settings.get('active_sequence','seq1')); p.settings['sequences'][active]['timeline']=t.to_dict(); save_project(p,'acceptance/full_chapter.json')
render_timeline(t,'acceptance/full_chapter.mp4',p.settings)
print('done',len(t.clips),round(t.duration,1),flush=True)
