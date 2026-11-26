"""Independent full-strength post-game review with cancellable background search."""
import math
import chess
import chess.engine
from PySide6.QtCore import QThread, Signal, Qt
from PySide6.QtGui import QPainter, QColor, QPen
from PySide6.QtWidgets import QDialog, QVBoxLayout, QLabel, QPushButton, QTextEdit, QWidget

class ReviewWorker(QThread):
    progress=Signal(int,int)
    result=Signal(object)
    error=Signal(str)
    def __init__(self, board, path, depth, threads, parent=None):
        super().__init__(parent); self.board=board.copy(); self.path=path; self.depth=depth; self.threads=threads
    def run(self):
        try:
            with chess.engine.SimpleEngine.popen_uci(self.path,timeout=15) as engine:
                engine.configure({'Threads':self.threads,'Skill Level':20})
                b=self.board.root(); rows=[]; total=len(self.board.move_stack)
                for i,m in enumerate(self.board.move_stack):
                    if self.isInterruptionRequested(): return
                    limit=chess.engine.Limit(depth=self.depth)
                    best=engine.analyse(b,limit); played=best if best['pv'][0]==m else engine.analyse(b,limit,root_moves=[m])
                    a=best['score'].pov(b.turn).score(mate_score=10000); c=played['score'].pov(b.turn).score(mate_score=10000)
                    loss=max(0,a-c); rating='Best' if best['pv'][0]==m else 'Excellent' if loss<=20 else 'Good' if loss<=60 else 'Inaccuracy' if loss<=120 else 'Mistake' if loss<=250 else 'Blunder'
                    rows.append((b.turn,b.san(m),b.san(best['pv'][0]),loss,rating,played['score'].white().score(mate_score=10000),100*math.exp(-loss/300)))
                    b.push(m); self.progress.emit(i+1,total)
                self.result.emit(rows)
        except Exception as e: self.error.emit(str(e))

class Graph(QWidget):
    def __init__(self): super().__init__(); self.values=[]; self.setMinimumHeight(160)
    def paintEvent(self,event):
        p=QPainter(self); p.fillRect(self.rect(),QColor('#1d2b2b')); w=self.width(); h=self.height(); p.setPen(QColor('#65766e')); p.drawLine(0,h//2,w,h//2)
        p.setPen(QPen(QColor('#91e1ac'),2)); points=[(int(i*w/max(1,len(self.values)-1)),int(h/2-max(-1000,min(1000,v))*h/2200)) for i,v in enumerate(self.values)]
        for a,b in zip(points,points[1:]): p.drawLine(*a,*b)
        p.end()

class ReviewDialog(QDialog):
    def __init__(self,board,path,depth,threads,parent=None):
        super().__init__(parent); self.setWindowTitle('Game review'); self.resize(720,600); layout=QVBoxLayout(self)
        self.label=QLabel('Analysing moves…'); layout.addWidget(self.label); self.graph=Graph(); layout.addWidget(self.graph)
        self.details=QTextEdit(); self.details.setReadOnly(True); layout.addWidget(self.details)
        cancel=QPushButton('Cancel / close'); cancel.clicked.connect(self.close); layout.addWidget(cancel)
        self.worker=ReviewWorker(board,path,depth,threads,self); self.worker.progress.connect(lambda i,n:self.label.setText(f'Reviewing {i}/{n} moves')); self.worker.result.connect(self.show_results); self.worker.error.connect(self.label.setText); self.worker.start()
    def show_results(self,rows):
        def accuracy(side):
            scores=[r[6] for r in rows if r[0]==side]; return f'{sum(scores)/len(scores):.1f}%' if scores else '—'
        self.label.setText(f'White accuracy: {accuracy(True)}   |   Black accuracy: {accuracy(False)} (ChessWin estimate)')
        self.graph.values=[r[5] for r in rows]; self.graph.update()
        self.details.setPlainText('\n'.join(f'{i//2+1}{"." if r[0] else "..."} {r[1]} — {r[4]} | best: {r[2]} | loss: {r[3]/100:.2f}' for i,r in enumerate(rows)))
    def closeEvent(self,event):
        if self.worker.isRunning(): self.worker.requestInterruption(); self.label.setText('Cancelling after current search…'); event.ignore(); self.worker.finished.connect(self.close); return
        event.accept()
