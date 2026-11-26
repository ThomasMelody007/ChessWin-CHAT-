import unittest
from PIL import Image
import numpy as np
from chess_assistant.vision.recognition import detect_board,square_images,pieces_to_fen
import chess

class VisionTests(unittest.TestCase):
    def test_tiles_white_and_black(self):
        img=np.zeros((320,320,3),dtype=np.uint8)
        img[0:40,0:40]=[200,50,0]
        board=detect_board(Image.fromarray(img),(0,0,320,320))
        self.assertEqual(len(square_images(board)),64)
        self.assertEqual(square_images(board)['a8'][0,0].tolist(),[200,50,0])
        self.assertEqual(square_images(board,True)['h1'][0,0].tolist(),[200,50,0])
    def test_start_fen(self):
        original=chess.Board()
        pieces={chess.square_name(s):p.symbol() for s,p in original.piece_map().items()}
        self.assertEqual(pieces_to_fen(pieces,'w','KQkq'),chess.STARTING_FEN)
    def test_bad_fen(self):
        with self.assertRaises(ValueError):
            pieces_to_fen({'a1':'K'},'w')

if __name__=='__main__':unittest.main()
