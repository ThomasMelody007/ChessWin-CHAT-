"""Stockfish analysis worker. All UCI operations run outside the GUI thread."""
from __future__ import annotations
import os
import shutil
from pathlib import Path
import chess
import chess.engine
from PySide6.QtCore import QObject, Signal, Slot


def find_stockfish(configured: str = '') -> str | None:
    paths = [configured, os.environ.get('STOCKFISH_PATH', ''), shutil.which('stockfish') or '',
             str(Path.home() / 'stockfish' / 'stockfish.exe'),
             str(Path('stockfish') / 'stockfish.exe'), '/usr/games/stockfish']
    return next((str(Path(p).resolve()) for p in paths if p and Path(p).is_file()), None)


class AnalysisWorker(QObject):
    result = Signal(int, object)
    error = Signal(int, str)
    completed = Signal(int)

    @Slot(int, str, str, int, int, int, int)
    def analyse(self, task_id: int, fen: str, engine_path: str, depth: int, multipv: int, threads: int, skill: int):
        engine = None
        try:
            board = chess.Board(fen)
            engine = chess.engine.SimpleEngine.popen_uci(engine_path, timeout=15)
            engine.configure({'Threads': threads, 'Hash': 64, 'Skill Level': max(0,skill) if skill>=0 else 20})
            if skill<0:
                option=engine.options.get('UCI_Elo')
                if option is None: raise ValueError('This engine does not support Elo limits')
                engine.configure({'UCI_LimitStrength':True,'UCI_Elo':max(option.min,min(option.max,-skill))})
            infos = engine.analyse(board, chess.engine.Limit(depth=depth), multipv=multipv)
            if skill < 20:
                chosen=engine.play(board,chess.engine.Limit(depth=depth)).move
                if chosen is not None:
                    infos=[engine.analyse(board,chess.engine.Limit(depth=depth),root_moves=[chosen])]
            rows = []
            for info in infos:
                pv = info.get('pv', [])
                if not pv:
                    continue
                working = board.copy()
                san_moves = []
                for move in pv:
                    if move not in working.legal_moves:
                        break
                    san_moves.append(working.san(move))
                    working.push(move)
                score = info['score'].white()
                rows.append({'uci': pv[0].uci(), 'san': san_moves[0], 'pv': ' '.join(san_moves),
                             'cp': score.score(), 'mate': score.mate(),
                             'depth': info.get('depth', 0), 'nodes': info.get('nodes', 0),
                             'nps': info.get('nps', 0)})
            if rows:
                after = board.copy()
                after.push(chess.Move.from_uci(rows[0]['uci']))
                info = engine.analyse(after, chess.engine.Limit(depth=depth))
                score = info['score'].white()
                rows[0]['after_cp'] = score.score()
                rows[0]['after_mate'] = score.mate()
            self.result.emit(task_id, rows)
        except Exception as exc:
            self.error.emit(task_id, str(exc))
        finally:
            if engine is not None:
                try:
                    engine.quit()
                except Exception:
                    pass
            self.completed.emit(task_id)
