import os,sys
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from core.project import load_project
from ui.components.timeline_editor import TimelineEditorView
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'): QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
v=TimelineEditorView(project=load_project('acceptance/full_chapter_clean.json'),project_path=r'E:\Anime AI Studio Data\ui_assets_tab\project.json',theme='dark',embedded=True)
v.resize(1280,800); v.show(); app.processEvents(); v.left_tabs.setCurrentIndex(1); app.processEvents(); v.asset_workspace.list.setCurrentRow(8); app.processEvents(); v.grab().save('docs/screenshots/ui_audit/ui_assets_tab_v172.png'); print('assets',v.asset_workspace.list.count()); v.close()
