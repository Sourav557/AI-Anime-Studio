import sys,os
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from ui.dialogs.new_project import NewProjectDialog
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'):
 QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
d=NewProjectDialog(theme='dark',default_type='video'); d.show(); app.processEvents(); d.resize(640,560); app.processEvents(); d.grab().save('docs/screenshots/ui_audit/new_project_dialog.png'); print(d.size().width(),d.size().height()); d.close()
