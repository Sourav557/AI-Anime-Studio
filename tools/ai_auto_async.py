import os,sys,json,time
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from core.project import load_project
from ui.components.timeline_editor import TimelineEditorView
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'):
 QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
project=load_project('acceptance/full_chapter_clean.json')
view=TimelineEditorView(project=project,project_path=r'E:\Anime AI Studio Data\ai_auto_async\project.json',theme='dark',embedded=True)
view.resize(1280,800); view.show(); app.processEvents()
before=(len(view.timeline.clips),round(view.timeline.duration,2))
view.run_auto_edit()
for _ in range(120):
 app.processEvents(); time.sleep(0.1)
 if getattr(view,'_auto_edit_worker',None) is None: break
after=(len(view.timeline.clips),round(view.timeline.duration,2))
print(json.dumps({'before':before,'after':after,'status':view.lbl_status_msg.text()},indent=2))
view.grab().save('docs/screenshots/ui_audit/ai_auto_async.png')
view.close()
