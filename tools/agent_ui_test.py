import os,sys,json
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from core.project import load_project
from core.agent.agent import RecapAgent
from core.agent.session import AgentSession
from core.ai.native_provider import NativeEditorProvider
from ui.components.timeline_editor import TimelineEditorView
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'):
 QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
project_path=r'E:\Anime AI Studio Data\agent_ui_edit\project.json'
os.makedirs(os.path.dirname(project_path),exist_ok=True)
project=load_project(r'E:\Anime AI Studio 1\acceptance\pilot_3min.json')
view=TimelineEditorView(project=project,project_path=project_path,theme='dark',embedded=True)
view.resize(1280,800); view.show(); app.processEvents()
view.grab().save('docs/screenshots/ui_audit/agent_before_ui.png')
agent=RecapAgent(NativeEditorProvider(),AgentSession(None,root=r'E:\Anime AI Studio Data\agent_ui_edit\session'))
result=agent.run('Add one restrained title at the start.',project,view.timeline,project_path=project_path)
view.timeline = result.timeline
view.canvas.set_timeline(view.timeline)
view.canvas.update()
view.refresh_preview()
app.processEvents()
view.grab().save('docs/screenshots/ui_audit/agent_after_ui.png')
print(json.dumps({'tools':result.tools,'changes':result.changes,'issues':result.issues,'duration_before':round(project.visual_duration if hasattr(project,'visual_duration') else 0,2),'duration_after':round(result.timeline.duration,2)},indent=2))
view.close()
