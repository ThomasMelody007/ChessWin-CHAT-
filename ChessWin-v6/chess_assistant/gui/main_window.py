"""Main desktop window; engine jobs run in a queued background thread."""
from __future__ import annotations
import chess
import chess.pgn
import time
from pathlib import Path
from PySide6.QtCore import QThread, Signal, QTimer, Qt
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QTextEdit, QLineEdit, QSpinBox, QFileDialog, QMessageBox, QGroupBox,
    QFormLayout, QDialog, QDialogButtonBox, QCheckBox, QComboBox, QProgressBar, QInputDialog, QListWidget, QFrame)
from .board import BoardWidget
from .review import ReviewDialog
from ..engine.service import AnalysisWorker, find_stockfish
from ..utils.explain import explain_move
from ..config.settings import Settings
from ..vision.recognition import detect_board, square_images
from PIL import Image

STYLE = '''
QWidget {background: #15181d; color: #ecf3ed; font: 10pt "Segoe UI";}
QGroupBox {border:1px solid #353e48;border-radius:9px;margin-top:15px;padding:14px;font-weight:bold;}
QGroupBox::title {subcontrol-origin:margin;left:12px;padding:0 5px;}
QPushButton {background:#272e36;border:1px solid #435b55;border-radius:7px;padding:9px;}
QPushButton:hover {background:#35604a;}
QComboBox,QListWidget {background:#20262d;border:1px solid #39434d;border-radius:5px;padding:5px;}
QListWidget::item:selected {background:#36583e;}
QPushButton:disabled {color:#748481;}
QLineEdit,QSpinBox,QTextEdit {background:#1d2229;border:1px solid #425751;border-radius:6px;padding:7px;}
'''


class MainWindow(QMainWindow):
    request_analysis = Signal(int, str, str, int, int, int, int)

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
        self.clock_remaining=[600.,600.]; self.clock_last=time.monotonic(); self.clock_side=True; self.clock_flag=False
        self.build_ui()
        self.clock_timer=QTimer(self); self.clock_timer.timeout.connect(self.tick_clock); self.clock_timer.start(100)
        self.board.changed.connect(self.position_changed)
        self.position_changed(self.board.board.fen())

    def build_ui(self):
        root = QWidget(); self.setCentralWidget(root)
        shell=QHBoxLayout(root); shell.setContentsMargins(12,12,12,12)
        nav=QFrame(); nav.setFixedWidth(155); nav.setStyleSheet('QFrame {background:#20252c;border-radius:8px;}'); sidebar=QVBoxLayout(nav); shell.addWidget(nav)
        brand=QLabel('♞  CHESSWIN'); brand.setStyleSheet('font-size:15pt;font-weight:bold;color:#a4d88b;'); sidebar.addWidget(brand)
        for title,index in [('Analysis Studio',0),('Play Stockfish',1),('AI Arena',3),('External Analysis',2)]:
            button=QPushButton(title); button.clicked.connect(lambda checked=False,i=index:self.mode.setCurrentIndex(i)); sidebar.addWidget(button)
        for title,action in [('Game review',self.review_game),('Saved games',self.load_pgn),('Settings',self.open_settings),('Full screen',self.toggle_fullscreen)]:
            button=QPushButton(title); button.clicked.connect(action); sidebar.addWidget(button)
        sidebar.addStretch(); sidebar.addWidget(QLabel('LOCAL ENGINE  /  V6'))
        whole = QVBoxLayout(); shell.addLayout(whole,1); whole.setContentsMargins(10, 4, 10, 4); whole.setSpacing(8)
        self.head = head = QLabel('ANALYSIS STUDIO')
        head.setStyleSheet('font-size:20pt;font-weight:700;color:#91e1ac;')
        whole.addWidget(head)
        modes=QHBoxLayout(); whole.addLayout(modes)
        self.mode=QComboBox(); self.mode.addItems(['Analysis Studio','Play vs Stockfish','External Analysis (screenshots)','Stockfish vs Stockfish']); modes.addWidget(self.mode)
        self.color=QComboBox(); self.color.addItems(['Play White','Play Black']); modes.addWidget(self.color)
        self.level=QSpinBox(); self.level.setRange(1,20); self.level.setValue(8); self.level.setPrefix('Opponent depth: '); modes.addWidget(self.level)
        self.white_skill=QSpinBox(); self.white_skill.setRange(0,20); self.white_skill.setValue(20); self.white_skill.setPrefix("White skill: "); modes.addWidget(self.white_skill)
        self.black_skill=QSpinBox(); self.black_skill.setRange(0,20); self.black_skill.setValue(20); self.black_skill.setPrefix("Black skill: "); modes.addWidget(self.black_skill)
        self.white_skill.valueChanged.connect(self.change_level); self.black_skill.valueChanged.connect(self.change_level)
        self.elo_enabled=QCheckBox('Elo limit'); modes.addWidget(self.elo_enabled)
        self.elo_enabled.toggled.connect(self.change_level)
        self.white_elo=QSpinBox(); self.white_elo.setRange(1320,3190); self.white_elo.setValue(1800); self.white_elo.setPrefix('W Elo: ')
        self.black_elo=QSpinBox(); self.black_elo.setRange(1320,3190); self.black_elo.setValue(2500); self.black_elo.setPrefix('B Elo: ')
        self.auto=QCheckBox('Auto analysis'); self.auto.setChecked(False); modes.addWidget(self.auto)
        self.mode.currentIndexChanged.connect(self.change_mode); self.color.currentIndexChanged.connect(self.change_mode)
        self.auto.toggled.connect(self.toggle_auto); self.level.valueChanged.connect(self.change_level)
        extras=QHBoxLayout(); whole.addLayout(extras); extras.addWidget(self.white_elo); extras.addWidget(self.black_elo)
        self.white_elo.valueChanged.connect(self.change_level); self.black_elo.valueChanged.connect(self.change_level)
        self.sound=QCheckBox('Move sounds'); extras.addWidget(self.sound)
        review=QPushButton('Game review'); review.clicked.connect(self.review_game); extras.addWidget(review)
        center = QHBoxLayout(); center.setSpacing(22); whole.addLayout(center, 1)
        left = QVBoxLayout(); center.addLayout(left, 3)
        self.board = BoardWidget()
        self.theme=QComboBox(); self.theme.addItems(list(self.board.themes)); self.theme.setCurrentText(self.settings.board_theme if self.settings.board_theme in self.board.themes else 'Tournament'); self.board.theme=self.theme.currentText(); self.theme.currentTextChanged.connect(self.change_theme); extras.addWidget(self.theme)
        boardrow=QHBoxLayout(); left.addLayout(boardrow,1)
        self.bar=QProgressBar(); self.bar.setOrientation(Qt.Orientation.Vertical); self.bar.setRange(0,100); self.bar.setValue(50); self.bar.setTextVisible(False); self.bar.setFixedWidth(15)
        self.bar.setStyleSheet('QProgressBar {background:#242b28;border:0;} QProgressBar::chunk {background:#e6ebdf;}')
        boardrow.addWidget(self.bar); boardrow.addWidget(self.board,1)
        self.position_label = QLabel(); left.addWidget(self.position_label)
        self.material=QLabel(); left.addWidget(self.material)
        self.clock_label=QLabel(); left.addWidget(self.clock_label)
        self.clock_minutes=QSpinBox(); self.clock_minutes.setRange(0,120); self.clock_minutes.setValue(10); self.clock_minutes.setPrefix("Clock minutes (0 = off): "); left.addWidget(self.clock_minutes)
        self.clock_minutes.valueChanged.connect(self.reset_clock)
        files=QHBoxLayout(); left.addLayout(files)
        for name,cb in [("Save PGN",self.save_pgn),("Load PGN",self.load_pgn)]:
            btn=QPushButton(name); btn.clicked.connect(cb); files.addWidget(btn)
        self.game_result = QLabel(); self.game_result.setWordWrap(True)
        self.game_result.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.game_result.setStyleSheet('background:#254b36;color:#b9f5c9;font-size:24pt;font-weight:bold;padding:14px;border-radius:8px;')
        self.game_result.hide(); left.addWidget(self.game_result)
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
        self.history=QListWidget(); self.history.setMaximumHeight(125); right.addWidget(self.history); self.history.itemDoubleClicked.connect(lambda item:self.preview_history(self.history.row(item)+1))
        navrow=QHBoxLayout(); right.addLayout(navrow)
        for title,delta in [('◀ Previous',-1),('Next ▶',1),('Live',0)]:
            btn=QPushButton(title); btn.clicked.connect(lambda checked=False,d=delta:self.navigate_history(d)); navrow.addWidget(btn)
        self.preview_ply=None; self.live_board=None
        undo=QPushButton('Undo move'); undo.clicked.connect(self.undo); right.addWidget(undo)
        controls=QHBoxLayout(); whole.addLayout(controls)
        for title, cb in [('Start analysis',self.start_analysis), ('Pause',self.pause_analysis),
                          ('Stop',self.stop_analysis), ('Reset board',self.reset_board),
                          ('Import screenshot',self.import_screenshot), ('Flip board',self.flip_board),
                          ('Settings',self.open_settings)]:
            button=QPushButton(title); button.clicked.connect(cb); controls.addWidget(button)
        self.status=QLabel('Ready'); whole.addWidget(self.status)

    def position_changed(self, fen):
        if self.last_fen and self.last_fen!=fen and self.sound.isChecked():
            try:
                import winsound
                winsound.PlaySound('SystemAsterisk',winsound.SND_ALIAS|winsound.SND_ASYNC)
            except (ImportError,RuntimeError): pass
        self.last_fen=fen
        self.clock_side=self.board.board.turn; self.clock_last=time.monotonic()
        self.update_material()
        replay=self.board.board.root(); moves=[]
        for m in self.board.board.move_stack:
            moves.append((str(replay.fullmove_number)+'. ' if replay.turn else '')+replay.san(m)); replay.push(m)
        self.history.clear(); self.history.addItems(moves); self.history.scrollToBottom()
        self.autosave()
        self.fen.setText(fen)
        self.position_label.setText('White to move' if self.board.board.turn else 'Black to move')
        self.clear_results()
        self.update_game_result()
        if self.running and not self.paused:
            self.schedule()

    def update_game_result(self):
        outcome = self.board.board.outcome(claim_draw=True)
        if outcome is None:
            self.game_result.hide()
            return False
        winner = 'Draw' if outcome.winner is None else ('White wins!' if outcome.winner else 'Black wins!')
        reason = outcome.termination.name.replace('_', ' ').capitalize()
        self.game_result.setText(f'GAME OVER — {winner}\n{reason} · {outcome.result()}')
        self.game_result.show()
        self.position_label.setText(winner)
        self.status.setText(f'Game over: {winner} — {reason}')
        self.running=False; self.pending=False; self.current_id+=1
        return True

    def engine_turn(self):
        return self.mode.currentIndex()==3 or (self.mode.currentIndex()==1 and self.board.board.turn!=self.board.human_color)

    def change_mode(self,*args):
        self.restore_live(); self.head.setText(self.mode.currentText().upper())
        self.stop_analysis()
        play=self.mode.currentIndex()==1
        self.board.spectator=self.mode.currentIndex()==3
        self.color.setEnabled(play)
        self.board.selected=None
        self.board.human_color=(self.color.currentIndex()==0) if play else None
        self.board.flipped=play and not self.board.human_color
        self.board.refresh()
        if play or self.mode.currentIndex()==3 or self.auto.isChecked(): self.start_analysis()
        else: self.status.setText('External analysis: import a permitted screenshot' if self.mode.currentIndex()==2 else 'Analysis Studio ready')

    def toggle_auto(self,enabled):
        if enabled: self.start_analysis()
        elif self.mode.currentIndex() not in (1,3): self.stop_analysis()

    def change_level(self,*args):
        if self.mode.currentIndex() in (1,3) and self.running:
            self.cache_key=None; self.schedule()

    def undo(self):
        self.restore_live()
        self.stop_analysis()
        b=self.board.board
        if b.move_stack: b.pop()
        if self.mode.currentIndex()==1 and b.turn!=self.board.human_color and b.move_stack: b.pop()
        self.board.selected=None; self.board.refresh(); self.position_changed(b.fen())
        if self.mode.currentIndex()==1 or self.auto.isChecked() and self.mode.currentIndex()!=3: self.start_analysis()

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
        self.restore_live()
        if not self.engine_settings():
            QMessageBox.warning(self, 'Stockfish not found', 'Download Stockfish and select stockfish.exe in Settings.')
            return
        if self.clock_flag: return
        self.clock_last=time.monotonic(); self.running=True; self.paused=False; self.cache_key=None; self.schedule()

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
        if self.clock_flag or self.update_game_result(): return
        opponent=self.engine_turn()
        depth=self.level.value() if opponent else self.settings.depth
        key=(self.board.board.fen(), path, depth, 1 if opponent else self.settings.multipv, self.settings.threads, (self.white_skill.value() if self.board.board.turn else self.black_skill.value()) if opponent else 20)
        if opponent and self.elo_enabled.isChecked():
            key=(*key[:-1], -(self.white_elo.value() if self.board.board.turn else self.black_elo.value()))
        if key == self.cache_key:
            return
        if self.working:
            self.pending=True
            self.current_id+=1
            self.status.setText('Position updated — waiting for current calculation')
            return
        self.cache_key=key; self.job_key=key; self.current_id+=1; self.working=True
        self.status.setText(f'Calculating… depth {depth}')
        self.request_analysis.emit(self.current_id, key[0], key[1], key[2], key[3], key[4], key[5])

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
        if self.engine_turn():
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
        self.restore_live()
        try:
            self.stop_analysis(); self.reset_clock(); self.board.set_fen(self.fen.text().strip())
        except (ValueError, chess.InvalidMoveError) as exc:
            QMessageBox.warning(self,'Invalid FEN',str(exc))

    def copy_fen(self):
        from PySide6.QtWidgets import QApplication
        QApplication.clipboard().setText(self.board.board.fen())
        self.status.setText('FEN copied')

    def reset_board(self):
        self.restore_live()
        self.stop_analysis()
        self.reset_clock()
        self.board.set_fen(chess.STARTING_FEN)
        if self.mode.currentIndex() in (1,3) or self.auto.isChecked(): self.start_analysis()

    def reset_clock(self,*args):
        self.clock_remaining=[60.*self.clock_minutes.value()]*2
        self.clock_flag=False; self.clock_last=time.monotonic()
        self.board.locked=False
        self.update_game_result()

    def tick_clock(self):
        now=time.monotonic(); elapsed=now-self.clock_last; self.clock_last=now
        if self.clock_minutes.value() and self.running and not self.paused and self.mode.currentIndex() in (1,3) and not self.clock_flag:
            i=int(not self.clock_side); self.clock_remaining[i]=max(0,self.clock_remaining[i]-elapsed)
            if self.clock_remaining[i]<=0:
                self.stop_analysis(); self.clock_flag=True; self.board.locked=True
                draw=self.board.board.has_insufficient_material(not self.clock_side)
                self.game_result.setText('GAME OVER — '+('Draw' if draw else ('Black wins!' if self.clock_side else 'White wins!'))+'\nTime expired'); self.game_result.show()
        def fmt(t): return f'{int(t)//60:02d}:{int(t)%60:02d}'
        self.clock_label.setText('White  '+fmt(self.clock_remaining[0])+'     Black  '+fmt(self.clock_remaining[1]) if self.clock_minutes.value() else 'Clock off')

    def update_material(self):
        b=self.board.board; replay=b.root(); captures={True:[],False:[]}
        for m in b.move_stack:
            if replay.is_capture(m):
                piece=replay.piece_at(m.to_square)
                captures[replay.turn].append('P' if replay.is_en_passant(m) else piece.symbol().upper())
            replay.push(m)
        values={1:1,2:3,3:3,4:5,5:9}; diff=sum(v*(len(b.pieces(k,True))-len(b.pieces(k,False))) for k,v in values.items())
        self.material.setText(f"White captured: {' '.join(captures[True]) or '—'} | Black: {' '.join(captures[False]) or '—'} | Material {diff:+d} White")

    def save_pgn(self):
        self.restore_live()
        name,_=QFileDialog.getSaveFileName(self,'Save game','','PGN (*.pgn)')
        if name:
            try:
                game=chess.pgn.Game.from_board(self.board.board)
                with open(name,'w',encoding='utf-8') as f: print(game,file=f,end='\n\n')
            except OSError as e: QMessageBox.warning(self,'Save error',str(e))

    def load_pgn(self):
        self.restore_live()
        name,_=QFileDialog.getOpenFileName(self,'Load game','','PGN (*.pgn)')
        if not name:return
        try:
            with open(name,encoding='utf-8-sig') as f: game=chess.pgn.read_game(f)
            if game is None or game.errors: raise ValueError('Invalid PGN')
            b=game.end().board()
            if not b.is_valid(): raise ValueError('Invalid position')
            self.stop_analysis(); self.mode.setCurrentIndex(0); self.stop_analysis(); self.reset_clock()
            self.board.board=b; self.board.selected=None; self.board.refresh(); self.position_changed(b.fen())
        except (OSError,ValueError) as e: QMessageBox.warning(self,'Load error',str(e))

    def toggle_fullscreen(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def change_theme(self,name):
        self.board.theme=name; self.board.refresh(); self.settings.board_theme=name
        try: self.settings.save()
        except OSError as exc: self.status.setText(str(exc))

    def autosave(self):
        if not self.board.board.move_stack: return
        try:
            folder=Path.home()/'.chesswin'; folder.mkdir(exist_ok=True)
            temp=folder/'last-game.tmp'; temp.write_text(str(chess.pgn.Game.from_board(self.board.board))+'\n',encoding='utf-8'); temp.replace(folder/'last-game.pgn')
        except OSError as exc: self.status.setText('Autosave failed: '+str(exc))

    def restore_live(self):
        if self.live_board is not None:
            self.board.board=self.live_board; self.live_board=None; self.preview_ply=None; self.board.locked=self.clock_flag; self.board.refresh(); self.fen.setText(self.board.board.fen()); self.position_label.setText('White to move' if self.board.board.turn else 'Black to move')

    def preview_history(self,ply):
        self.pause_analysis()
        if self.live_board is None: self.live_board=self.board.board.copy()
        self.preview_ply=max(0,min(ply,len(self.live_board.move_stack)))
        b=self.live_board.root()
        for move in self.live_board.move_stack[:self.preview_ply]: b.push(move)
        self.board.board=b; self.board.locked=True; self.board.selected=None; self.clear_results(); self.fen.setText(b.fen()); self.position_label.setText(f'History preview · ply {self.preview_ply}'); self.status.setText('History preview — Live returns to current game')

    def navigate_history(self,delta):
        if not delta: self.restore_live(); self.status.setText('Live position — press Start to resume'); return
        ply=self.preview_ply if self.preview_ply is not None else len(self.board.board.move_stack)
        self.preview_history(ply+delta)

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

    def review_game(self):
        self.restore_live()
        if not self.board.board.move_stack:
            QMessageBox.information(self,'Game review','Play or load a game first.'); return
        path=self.engine_settings()
        if not path: return
        self.pause_analysis()
        dialog=ReviewDialog(self.board.board,path,min(14,self.settings.depth),self.settings.threads,self)
        dialog.exec()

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
