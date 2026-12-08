import json,sys
sys.path.insert(0,'.')
from core.agent.agent import RecapAgent
from core.agent.evaluation import load_cases,run_cases,summarize
from core.agent.session import AgentSession
from core.ai.native_provider import NativeEditorProvider
from core.editor.model import Timeline
from core.project import load_project
from pathlib import Path
project=load_project('acceptance/pilot_3min.json')
timeline=Timeline.from_project(project)
agent=RecapAgent(NativeEditorProvider(),AgentSession(None,root=r'E:\Anime AI Studio Data\native_eval_session'))
results=run_cases(agent,project,timeline,load_cases('acceptance/agent_eval_cases.json'))
summary=summarize(results)
Path('acceptance/native_eval_report.json').write_text(json.dumps(summary,ensure_ascii=False,indent=2),encoding='utf-8')
print(json.dumps({k:summary[k] for k in ('cases','passed','score')},indent=2))
for row in results: print(row.case.id,row.passed,row.score,row.reasons)
