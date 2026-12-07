import os,sys
from PySide6.QtWidgets import QApplication,QWidget
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from ui.components.timeline_editor import SkillTrainerDialog
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'):
 QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
class V(QWidget):
 project_path=r'E:\Anime AI Studio Data\agent_train_demo\project.json'
v=V(); d=SkillTrainerDialog(v); d.show(); app.processEvents(); d.resize(860,560); app.processEvents(); d.grab().save('docs/screenshots/ui_audit/agent_skills_trainer.png'); print('rows',d.table.rowCount()); d.close()
