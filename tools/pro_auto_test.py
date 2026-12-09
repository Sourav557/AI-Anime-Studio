import os,sys,time,json
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QFont,QFontDatabase
sys.path.insert(0,'.')
from core.project import load_project
from core.editor.render import render_timeline
from core.agent.qc import inspect_export
from core.agent.autopilot import quality_score
from ui.components.timeline_editor import TimelineEditorView
app=QApplication([])
for f in ('segoeui.ttf','segoeuib.ttf'): QFontDatabase.addApplicationFont(os.path.join(os.environ['WINDIR'],'Fonts',f))
app.setFont(QFont('Segoe UI',10))
p=load_project('acceptance/full_chapter_clean.json')
v=TimelineEditorView(project=p,project_path=r'E:\Anime AI Studio Data\pro_auto\project.json',theme='dark',embedded=True)
v.resize(1280,800); v.show(); app.processEvents(); v.run_auto_edit()
for _ in range(600):
 app.processEvents(); time.sleep(.1)
 if getattr(v,'_auto_edit_worker',None) is None: break
t=v.timeline; roles={r:sum(1 for c in t.clips if c.name==r or c.audio_bus==r) for r in ('B-roll','music','effects')}
aud=sorted([c for c in t.clips if c.role=='audio'],key=lambda c:c.start); gaps=[b.start-a.end for a,b in zip(aud,aud[1:]) if b.start-a.end>0.05]
out=r'E:\Anime AI Studio Data\pro_auto\pro.mp4'; s=dict(p.settings); s.update({'width':540,'height':960,'fps':25,'quality_preset':'Draft','encoder':'libx264','video_bitrate':'','audio_codec':'aac','audio_bitrate':'128k'})
render_timeline(t.slice_range(0,45),out,s,work_dir=r'E:\Anime AI Studio Data\pro_auto\work'); q=inspect_export(out,expected_width=540,expected_height=960)
print(json.dumps({'clips':len(t.clips),'duration':round(t.duration,2),'quality':quality_score(t),'broll':roles['B-roll'],'music':roles['music'],'sfx':roles['effects'],'audio_gaps':len(gaps),'qc':q.ok,'qc_duration':q.duration,'issues':[i.code for i in q.issues],'status':v.lbl_status_msg.text()},indent=2))
v.grab().save('docs/screenshots/ui_audit/pro_auto.png'); v.close()
