"""Scalable, square chessboard with legal click-to-move controls."""
from PySide6.QtCore import Qt, Signal, QRectF, QPointF
from PySide6.QtGui import QPainter, QColor, QFont, QPen, QPolygonF
from PySide6.QtWidgets import QWidget, QInputDialog
import chess

PIECES = dict(zip('KQRBNPkqrbnp', '♚♛♜♝♞♟♚♛♜♝♞♟'))

class BoardWidget(QWidget):
    themes = {"Tournament": ("#eeeed2", "#769656"), "Classic": ("#f0d9b5", "#b58863"), "Midnight": ("#b5c5d6", "#526b86"), "Monochrome": ("#dddddd", "#777777"), "Ocean": ("#d9e8ec", "#6296ad"), "Walnut": ("#e4c5a0", "#79543c")}
    changed = Signal(str)
    def __init__(self, parent=None):
        super().__init__(parent)
        self.board = chess.Board()
        self.selected = self.best_move = None
        self.flipped = False
        self.theme = "Tournament"
        self.human_color = None
        self.spectator = False
        self.locked = False
        self.setMinimumSize(320, 320)

    def geometry_board(self):
        size = min(self.width(), self.height()) / 8
        return (self.width()-8*size)/2, (self.height()-8*size)/2, size

    def square_at(self, row, col):
        return chess.square(7-col if self.flipped else col, row if self.flipped else 7-row)

    def refresh(self):
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        x,y,z = self.geometry_board()
        targets = {m.to_square for m in self.board.legal_moves if m.from_square == self.selected}
        for row in range(8):
            for col in range(8):
                s = self.square_at(row,col)
                rect = QRectF(x+col*z,y+row*z,z,z)
                light = (row+col)%2 == 0
                bg = self.themes[self.theme][0 if light else 1]
                if self.best_move and s in (self.best_move.from_square,self.best_move.to_square): bg = '#65c77c'
                if s == self.selected: bg = '#e5bb58'
                p.fillRect(rect,QColor(bg))
                piece = self.board.piece_at(s)
                if piece:
                    font=QFont('Segoe UI Symbol'); font.setPixelSize(max(12,int(z*.76))); p.setFont(font)
                    p.setPen(QColor('#26312b'))
                    p.drawText(rect.translated(1,1),Qt.AlignmentFlag.AlignCenter,PIECES[piece.symbol()])
                    p.setPen(QColor('#fffdf5' if piece.color else '#17221e'))
                    p.drawText(rect,Qt.AlignmentFlag.AlignCenter,PIECES[piece.symbol()])
                if s in targets:
                    p.setPen(QPen(QColor('#315b39'),max(2,z*.04))); p.setBrush(Qt.BrushStyle.NoBrush)
                    radius=z*(.42 if piece else .11); p.drawEllipse(rect.center(),radius,radius)
                font=QFont('Segoe UI'); font.setPixelSize(max(9,int(z*.15))); p.setFont(font); p.setPen(QColor('#26312b'))
                if col==0: p.drawText(rect.adjusted(3,2,-3,-2),Qt.AlignmentFlag.AlignTop|Qt.AlignmentFlag.AlignLeft,str(chess.square_rank(s)+1))
                if row==7: p.drawText(rect.adjusted(3,2,-3,-2),Qt.AlignmentFlag.AlignBottom|Qt.AlignmentFlag.AlignRight,chess.FILE_NAMES[chess.square_file(s)])
        if self.best_move:
            import math
            def center(s):
                c=chess.square_file(s); r=chess.square_rank(s)
                return QPointF(x+(7-c if self.flipped else c)*z+z/2,y+(r if self.flipped else 7-r)*z+z/2)
            a,b=center(self.best_move.from_square),center(self.best_move.to_square)
            angle=math.atan2(b.y()-a.y(),b.x()-a.x()); tip=z*.27
            color=QColor(25,130,62,185); p.setPen(QPen(color,z*.10)); p.drawLine(a,b)
            p.setBrush(color); p.setPen(Qt.PenStyle.NoPen)
            p.drawPolygon(QPolygonF([b,QPointF(b.x()-tip*math.cos(angle-.55),b.y()-tip*math.sin(angle-.55)),QPointF(b.x()-tip*math.cos(angle+.55),b.y()-tip*math.sin(angle+.55))]))
        p.end()

    def mousePressEvent(self,event):
        x,y,z=self.geometry_board(); pos=event.position()
        if x<=pos.x()<x+8*z and y<=pos.y()<y+8*z:
            self.click_square(self.square_at(int((pos.y()-y)/z),int((pos.x()-x)/z)))

    def set_fen(self,fen):
        board=chess.Board(fen)
        if not board.is_valid(): raise ValueError('Invalid chess position.')
        self.board=board; self.selected=self.best_move=None; self.refresh(); self.changed.emit(board.fen())

    def push_move(self,move):
        if move not in self.board.legal_moves: return False
        self.board.push(move); self.selected=self.best_move=None; self.refresh(); self.changed.emit(self.board.fen()); return True

    def click_square(self,square):
        if self.locked or self.spectator or self.board.is_game_over(claim_draw=True): return
        if self.human_color is not None and self.board.turn != self.human_color: return
        if self.selected is not None:
            choices=[m for m in self.board.legal_moves if m.from_square==self.selected and m.to_square==square]
            if choices:
                move=choices[0]
                if len(choices)>1:
                    name,ok=QInputDialog.getItem(self,'Promotion','Promote to:', ['Queen','Rook','Bishop','Knight'],0,False)
                    if not ok: return
                    move=next(m for m in choices if m.promotion=={'Queen':5,'Rook':4,'Bishop':3,'Knight':2}[name])
                self.push_move(move); return
        piece=self.board.piece_at(square)
        self.selected=square if piece and piece.color==self.board.turn else None; self.refresh()
