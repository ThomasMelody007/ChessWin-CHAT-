"""Main desktop window; engine jobs run in a queued background thread."""
from __future__ import annotations
import chess
from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QSpinBox, QFileDialog, QMessageBox, QGroupBox,
    QFormLayout, QDialog, QDialogButtonBox, QCheckBox, QComboBox, QProgressBar, QInputDialog)
from .board import BoardWidget
from ..engine.service import AnalysisWorker, find_stockfish
from ..utils.explain import explain_move
from ..config.settings import Settings
from ..vision.recognition import detect_board, square_images
from PIL import Image

STYLE = '''
QWidget {background: #121b1b; color: #ecf3ed; font: 12pt "Segoe UI";}
QGroupBox {border:1px solid #334644;border-radius:9px;margin-top:15px;padding:14px;font-weight:bold;}
QGroupBox::title {subcontrol-origin:margin;left:12px;padding:0 5px;}
QPushButton {background:#293d3a;border:1px solid #435b55;border-radius:7px;padding:9px;}
QPushButton:hover {background:#35604a;}
QPushButton:disabled {color:#748481;}
QLineEdit,QSpinBox,QTextEdit {background:#1d2b2b;border:1px solid #425751;border-radius:6px;padding:7px;}
'''


class MainWindow(QMainWindow):
    request_analysis = Signal(int, str, str, int, int, int)

    def __init__(self):
        super().__init__()
        self.setWindowTitle('ChessWin — Stockfish Analysis')
        self.resize(1200, 800)
        self.setStyleSheet(STYLE)
        self.settings = Settings.load()
        self.current_id = 0
        self.working = False
        self.pending = False
        self.running = False
        self.paused = False
        self.cache_key = None
        self.last_fen = ''
        self.thread = QThread(self)
        self.worker = AnalysisWorker()
        self.worker.moveToThread(self.thread)
        self.request_analysis.connect(self.worker.analyse)
        self.worker.result.connect(self.on_analysis)
        self.worker.error.connect(self.on_error)
        self.worker.completed.connect(self.on_complete)
        self.thread.start()
        self.build_ui()
        self.board.changed.connect(self.position_changed)
        self.position_changed(self.board.board.fen())

    def build_ui(self):
        root = QWidget(); self.setCentralWidget(root)
        whole = QVBoxLayout(root); whole.setContentsMargins(22, 22, 22, 15); whole.setSpacing(14)
        head = QLabel('CHESSWIN   /   ANALYSIS STUDIO')
        head.setStyleSheet('font-size:20pt;font-weight:700;color:#91e1ac;')
        whole.addWidget(head)
        modes=QHBoxLayout(); whole.addLayout(modes)
        self.mode=QComboBox(); self.mode.addItems(['Analysis Studio','Play vs Stockfish','External Analysis (screenshots)']); modes.addWidget(self.mode)
        self.color=QComboBox(); self.color.addItems(['Play White','Play Black']); modes.addWidget(self.color)
        self.level=QSpinBox(); self.level.setRange(1,20); self.level.setValue(8); self.level.setPrefix('Opponent depth: '); modes.addWidget(self.level)
        self.auto=QCheckBox('Auto analysis'); self.auto.setChecked(False); modes.addWidget(self.auto)
        self.mode.currentIndexChanged.connect(self.change_mode); self.color.currentIndexChanged.connect(self.change_mode)
        self.auto.toggled.connect(self.toggle_auto); self.level.valueChanged.connect(self.change_level)
        center = QHBoxLayout(); center.setSpacing(22); whole.addLayout(center, 1)
        left = QVBoxLayout(); center.addLayout(left, 3)
        self.board = BoardWidget()
        boardrow=QHBoxLayout(); left.addLayout(boardrow,1)
        self.bar=QProgressBar(); self.bar.setOrientation(Qt.Orientation.Vertical); self.bar.setRange(0,100); self.bar.setValue(50); self.bar.setTextVisible(False); self.bar.setFixedWidth(15)
        self.bar.setStyleSheet('QProgressBar {background:#242b28;border:0;} QProgressBar::chunk {background:#e6ebdf;}')
        boardrow.addWidget(self.bar); boardrow.addWidget(self.board,1)
        self.position_label = QLabel(); left.addWidget(self.position_label)
        fen_row = QHBoxLayout(); left.addLayout(fen_row)
        self.fen = QLineEdit(); self.fen.setPlaceholderText('Paste FEN'); fen_row.addWidget(self.fen)
        for title, callback in [('Load FEN', self.load_fen), ('Copy FEN', self.copy_fen)]:
            b=QPushButton(title); b.clicked.connect(callback); fen_row.addWidget(b)
        right = QVBoxLayout(); center.addLayout(right, 2)
        best = QGroupBox('RECOMMENDED MOVE'); best_l = QVBoxLayout(best)
        self.best = QLabel('—'); self.best.setStyleSheet('font-size:35pt;font-weight:bold;color:#86e0a1;'); best_l.addWidget(self.best)
        self.eval = QLabel('Evaluation: —'); best_l.addWidget(self.eval)
        self.after = QLabel('After move: —'); best_l.addWidget(self.after)
        right.addWidget(best)
        alt = QGroupBox('CANDIDATES & CONTINUATION'); alt_l = QVBoxLayout(alt)
        self.moves = QTextEdit(); self.moves.setReadOnly(True); alt_l.addWidget(self.moves)
        right.addWidget(alt, 1)
        desc = QGroupBox('MOVE EXPLANATION'); desc_l = QVBoxLayout(desc)
        self.explanation = QLabel('Start analysis to see engine recommendations.'); self.explanation.setWordWrap(True)
        desc_l.addWidget(self.explanation); right.addWidget(desc)
        info=QGroupBox('ENGINE INFORMATION'); infol=QVBoxLayout(info)
        self.info=QLabel('Depth: —  •  Nodes: —  •  NPS: —'); self.info.setWordWrap(True); infol.addWidget(self.info)
        right.addWidget(info)
        self.history=QTextEdit(); self.history.setReadOnly(True); self.history.setMaximumHeight(90); self.history.setPlaceholderText('Move history'); right.addWidget(self.history)
        undo=QPushButton('Undo move'); undo.clicked.connect(self.undo); right.addWidget(undo)
        controls=QHBoxLayout(); whole.addLayout(controls)
        for title, cb in [('Start analysis',self.start_analysis), ('Pause',self.pause_analysis),
                          ('Stop',self.stop_analysis), ('Reset board',self.reset_board),
                          ('Import screenshot',self.import_screenshot), ('Flip board',self.flip_board),
                          ('Settings',self.open_settings)]:
            button=QPushButton(title); button.clicked.connect(cb); controls.addWidget(button)
        self.status=QLabel('Ready'); whole.addWidget(self.status)

    def position_changed(self, fen):
        self.last_fen=fen
        replay=self.board.board.root(); moves=[]
        for m in self.board.board.move_stack:
            moves.append((str(replay.fullmove_number)+'. ' if replay.turn else '')+replay.san(m)); replay.push(m)
        self.history.setPlainText(' '.join(moves))
        self.fen.setText(fen)
        self.position_label.setText('White to move' if self.board.board.turn else 'Black to move')
        self.clear_results()
        if self.running and not self.paused:
            self.schedule()

    def change_mode(self,*args):
        self.stop_analysis()
        play=self.mode.currentIndex()==1
        self.board.human_color=(self.color.currentIndex()==0) if play else None
        self.board.flipped=play and not self.board.human_color
        self.board.refresh()
        if play or self.auto.isChecked(): self.start_analysis()
        else: self.status.setText('External analysis: import a permitted screenshot' if self.mode.currentIndex()==2 else 'Analysis Studio ready')

    def toggle_auto(self,enabled):
        if enabled: self.start_analysis()
        elif self.mode.currentIndex()!=1: self.stop_analysis()

    def change_level(self,*args):
        if self.mode.currentIndex()==1 and self.running:
            self.cache_key=None; self.schedule()

    def undo(self):
        self.stop_analysis()
        b=self.board.board
        if b.move_stack: b.pop()
        if self.mode.currentIndex()==1 and b.turn!=self.board.human_color and b.move_stack: b.pop()
        self.board.selected=None; self.board.refresh(); self.position_changed(b.fen())
        if self.mode.currentIndex()==1 or self.auto.isChecked(): self.start_analysis()

    def clear_results(self):
        self.best.setText('—'); self.eval.setText('Evaluation: —'); self.after.setText('After move: —')
        self.moves.clear(); self.info.setText('Depth: —  •  Nodes: —  •  NPS: —')
        self.explanation.setText('Awaiting engine analysis.'); self.board.best_move=None; self.board.refresh()

    def engine_settings(self):
        path=find_stockfish(self.settings.engine_path)
        if not path:
            self.status.setText('Stockfish missing — choose its executable under Settings.')
            return None
        return path

    def start_analysis(self):
        if not self.engine_settings():
            QMessageBox.warning(self, 'Stockfish not found', 'Download Stockfish and select stockfish.exe in Settings.')
            return
        self.running=True; self.paused=False; self.cache_key=None; self.schedule()

    def pause_analysis(self):
        self.paused=True; self.current_id+=1; self.cache_key=None; self.status.setText('Paused — current engine job may finish')

    def stop_analysis(self):
        self.running=False; self.paused=False; self.pending=False; self.cache_key=None
        self.current_id+=1
        self.status.setText('Stopped — finishing any active engine job')

    def schedule(self):
        path=self.engine_settings()
        if not path:
            return
        if self.board.board.is_game_over():
            self.status.setText('Game over: '+self.board.board.result()); return
        opponent=self.mode.currentIndex()==1 and self.board.board.turn!=self.board.human_color
        depth=self.level.value() if opponent else self.settings.depth
        key=(self.board.board.fen(), path, depth, 1 if opponent else self.settings.multipv, self.settings.threads)
        if key == self.cache_key:
            return
        if self.working:
            self.pending=True
            self.current_id+=1
            self.status.setText('Position updated — waiting for current calculation')
            return
        self.cache_key=key; self.job_key=key; self.current_id+=1; self.working=True
        self.status.setText(f'Calculating… depth {self.settings.depth}')
        self.request_analysis.emit(self.current_id, key[0], key[1], key[2], key[3], key[4])

    def on_analysis(self, task_id, rows):
        if task_id != self.current_id or not self.running or self.paused:
            return
        if not rows:
            self.status.setText('No legal continuation — game over')
            return
        board=self.board.board
        top=rows[0]
        self.best.setText(top['san'])
        def fmt(row):
            if row['mate'] is not None: return f"Mate {row['mate']:+d}"
            return f"{(row['cp'] or 0)/100:+.2f}"
        self.eval.setText('Evaluation (White): '+fmt(top))
        import math
        self.bar.setValue((100 if top['mate']>0 else 0) if top['mate'] is not None else round(100/(1+math.exp(-max(-2000,min(2000,top['cp'] or 0))/250))))
        self.moves.setPlainText('\n\n'.join(f"{i}. {r['san']}  ({fmt(r)})\n{r['pv']}" for i,r in enumerate(rows,1)))
        self.info.setText(f"Depth: {top['depth']}  •  Nodes: {top['nodes']:,}  •  NPS: {top['nps']:,}")
        move=chess.Move.from_uci(top['uci'])
        self.board.best_move=move; self.board.refresh()
        self.explanation.setText(explain_move(board,move))
        self.after.setText('After move (White): '+fmt({'cp': top['after_cp'], 'mate': top['after_mate']}))
        self.status.setText('Analysis complete')
        if self.mode.currentIndex()==1 and board.turn!=self.board.human_color:
            self.board.push_move(move)

    def on_error(self, task_id, message):
        if task_id == self.current_id:
            self.status.setText('Engine error: '+message)

    def on_complete(self, task_id):
        self.working=False
        if self.pending and self.running and not self.paused:
            self.pending=False
            self.cache_key=None
            QTimer.singleShot(0, self.schedule)

    def load_fen(self):
        try:
            self.board.set_fen(self.fen.text().strip())
        except (ValueError, chess.InvalidMoveError) as exc:
            QMessageBox.warning(self,'Invalid FEN',str(exc))

    def copy_fen(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.board.board.fen())
        self.status.setText('FEN copied')

    def reset_board(self):
        self.board.set_fen(chess.STARTING_FEN)

    def flip_board(self):
        self.board.flipped=not self.board.flipped; self.board.refresh()

    def import_screenshot(self):
        filename,_=QFileDialog.getOpenFileName(self,'Import board screenshot','','Images (*.png *.jpg *.jpeg *.bmp)')
        if not filename: return
        try:
            with Image.open(filename) as img:
                crop=detect_board(img)
                tiles=square_images(crop,self.board.flipped)
                self.status.setText(f'Detected board at {crop.rectangle}; {len(tiles)} squares. Piece reading requires manual FEN.')
            QMessageBox.information(self,'Board detection',
                'Board region and 64 square coordinates detected. Automatic piece classification is not implemented yet. '
                'Enter the position manually using the chessboard or FEN field. Turn and castling rights must be verified.')
        except (OSError,ValueError) as exc:
            QMessageBox.warning(self,'Image error',str(exc))

    def open_settings(self):
        dialog=QDialog(self); dialog.setWindowTitle('Engine settings'); form=QFormLayout(dialog)
        path=QLineEdit(self.settings.engine_path); browse=QPushButton('Browse…')
        def choose():
            name,_=QFileDialog.getOpenFileName(dialog,'Select Stockfish executable')
            if name:path.setText(name)
        browse.clicked.connect(choose)
        pathrow=QHBoxLayout();pathrow.addWidget(path);pathrow.addWidget(browse);form.addRow('Stockfish executable',pathrow)
        depth=QSpinBox();depth.setRange(1,35);depth.setValue(self.settings.depth);form.addRow('Depth',depth)
        mpv=QSpinBox();mpv.setRange(1,5);mpv.setValue(self.settings.multipv);form.addRow('Candidates',mpv)
        threads=QSpinBox();threads.setRange(1,16);threads.setValue(self.settings.threads);form.addRow('CPU threads',threads)
        buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept);buttons.rejected.connect(dialog.reject);form.addRow(buttons)
        if dialog.exec():
            self.settings.engine_path=path.text().strip();self.settings.depth=depth.value()
            self.settings.multipv=mpv.value();self.settings.threads=threads.value();self.settings.save()
            self.cache_key=None
            if self.running and not self.paused:self.schedule()

    def closeEvent(self, event):
        # A running search may need to complete; keep app responsive on shutdown.
        self.running=False; self.thread.quit()
        if not self.thread.wait(1000):
            self.status.setText('Waiting for Stockfish to finish…')
            event.ignore()
            QTimer.singleShot(1000,self.close)
            return
        event.accept()
