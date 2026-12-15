import sys
from PySide6.QtWidgets import QApplication
import main
app=QApplication.instance() or QApplication(sys.argv)
w=main.MainWindow(); w.show(); app.exec()
