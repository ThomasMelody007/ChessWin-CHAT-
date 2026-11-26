"""Conservative screenshot-to-FEN recognition. Requires user confirmation for ambiguous rules."""
from __future__ import annotations
from dataclasses import dataclass
import cv2
import numpy as np
from PIL import Image
import chess

@dataclass
class BoardCrop:
    image: np.ndarray
    rectangle: tuple[int, int, int, int]


def detect_board(image: Image.Image, rectangle: tuple[int, int, int, int] | None = None) -> BoardCrop:
    rgb = np.asarray(image.convert('RGB'))
    height, width = rgb.shape[:2]
    if rectangle is not None:
        x, y, w, h = rectangle
        if min(w, h) < 120 or min(x, y) < 0 or x+w > width or y+h > height:
            raise ValueError('Board selection must be at least 120 × 120 pixels and inside the image.')
        if abs(w-h) > .12*max(w,h):
            raise ValueError('Please select a square board area.')
        return BoardCrop(rgb[y:y+h, x:x+w], rectangle)
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    contours, _ = cv2.findContours(cv2.Canny(gray, 45, 130), cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    candidates = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w < 180 or h < 180 or abs(w-h) > .06*max(w,h):
            continue
        if w*h > .92*width*height:
            continue
        candidates.append((w*h, x, y, w, h))
    if not candidates:
        raise ValueError('Board not detected. Use Manual Crop on the screenshot.')
    _, x, y, w, h = max(candidates)
    return BoardCrop(rgb[y:y+h, x:x+w], (x,y,w,h))


def square_images(crop: BoardCrop, flipped: bool = False) -> dict[str, np.ndarray]:
    """Return correctly indexed image tiles for all 64 squares; orientation is explicit."""
    tiles = {}
    h, w = crop.image.shape[:2]
    for row in range(8):
        for col in range(8):
            x0, x1 = round(col*w/8), round((col+1)*w/8)
            y0, y1 = round(row*h/8), round((row+1)*h/8)
            file_index = 7-col if flipped else col
            rank_index = row if flipped else 7-row
            tiles[chess.square_name(chess.square(file_index, rank_index))] = crop.image[y0:y1, x0:x1]
    return tiles


def pieces_to_fen(positions: dict[str, str], turn: str, castling: str = '-', en_passant: str = '-') -> str:
    """Convert verified symbol positions to FEN; no invented castling/en-passant rights."""
    board = chess.Board(None)
    for name, symbol in positions.items():
        board.set_piece_at(chess.parse_square(name), chess.Piece.from_symbol(symbol))
    board.turn = turn.lower() == 'w'
    board.set_castling_fen(castling)
    board.ep_square = None if en_passant == '-' else chess.parse_square(en_passant)
    if not board.is_valid():
        raise ValueError('Recognised position is not legal. Check the pieces and side to move.')
    return board.fen(en_passant='fen')


def classify_pieces(*args, **kwargs):
    raise NotImplementedError('Automatic piece recognition is not yet supported; use manual FEN or board entry.')
