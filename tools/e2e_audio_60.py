import os,sys,time
sys.path.insert(0,'.')
from core.project import load_project
from core.editor.model import Timeline
from core.editor.render import render_timeline
project=load_project(r'E:\Anime AI Studio 1\acceptance\pilot_3min.json')
timeline=Timeline.from_project(project)
limit=60.0
trimmed=[]
for clip in timeline.clips:
    if clip.start >= limit: continue
    clip.duration=max(0.05,min(clip.duration,limit-clip.start))
    trimmed.append(clip)
timeline.clips=trimmed; timeline._sort()
out=r'E:\Anime AI Studio Data\acceptance_audio_60s.mp4'; work=r'E:\Anime AI Studio Data\acceptance_audio_60s_work'
print('clips',len(timeline.clips),'duration',timeline.duration,flush=True)
t0=time.time(); render_timeline(timeline,out,dict(project.settings),on_progress=lambda p: print('progress',round(p,1),flush=True),work_dir=work)
print('done',round(time.time()-t0,1),os.path.getsize(out),flush=True)
