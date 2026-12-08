import json,os,shutil,sys,time
from pathlib import Path
sys.path.insert(0,'.')
from core.agent.agent import RecapAgent
from core.agent.session import AgentSession
from core.ai.native_provider import NativeEditorProvider
from core.editor.model import Timeline
from core.project import load_project
base=Path(r'E:\Anime AI Studio Data\native_director_test')
if base.exists(): shutil.rmtree(base)
base.mkdir(parents=True)
project=load_project(r'E:\Anime AI Studio 1\acceptance\pilot_3min.json')
prompts=[
 'Add cinematic wipe transitions between every shot.',
 'Hold every shot longer and slow the pacing down.',
 'Tighten the opening 15 seconds and make the hook faster.',
 'Add high-contrast captions to the first three beats.',
 'Remove dead air and filler words while keeping emotional pauses.',
 'Make the recap under 90 seconds without losing the confrontation.',
 'Add one restrained title at the start.',
 'Cut on the music beats with hard cuts only.',
 'Add a speed ramp to every shot for energy.',
 'Make the ending land on a reaction shot.',
]
rows=[]
for i,prompt in enumerate(prompts,1):
 timeline=Timeline.from_project(project)
 agent=RecapAgent(NativeEditorProvider(),AgentSession(None,root=str(base/f'session_{i}')))
 t0=time.time(); result=agent.run(prompt,project,timeline,project_path=str(base/'native.json'),max_rounds=1)
 rows.append({'prompt':prompt,'tools':result.tools,'changes':len(result.changes),'issues':result.issues,'elapsed':round(time.time()-t0,2),'summary':result.summary})
report={'provider':'native','model':'native','runs':len(rows),'errors':sum(1 for r in rows if any(x.get('severity')=='error' for x in r['issues'])),'changed':sum(1 for r in rows if r['changes']),'rows':rows}
Path('acceptance/native_director_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:report[k] for k in ('provider','runs','errors','changed')},indent=2))
for r in rows: print(r['changes'],r['tools'][:5],'|',r['prompt'][:55])
