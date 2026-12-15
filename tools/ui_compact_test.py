import os,sys,time,json
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from core.project import load_project
from ui.components.timeline_editor import TimelineEditorView, LEFT_GUTTER, TRACK_H
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'): QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
p=load_project('acceptance/full_chapter_clean.json')
v=TimelineEditorView(project=p,project_path=r'E:\Anime AI Studio Data\ui_compact_test\project.json',theme='dark',embedded=True)
v.resize(1280,800); v.show(); app.processEvents()
print(json.dumps({'left_tabs':v.left_tabs.count(),'assets':v.asset_workspace.list.count(),'left_gutter':LEFT_GUTTER,'track_h':TRACK_H,'center_min':v.monitor_panel.minimumWidth(),'inspector_min':v.inspector_tabs.minimumHeight(),'timeline_min':v.canvas.minimumHeight()},indent=2))
v.grab().save('docs/screenshots/ui_audit/ui_compact_v172.png'); v.close()
