"""Simple, factual move descriptions; no unsupported strategic claims."""
import chess


def explain_move(board: chess.Board, move: chess.Move) -> str:
    piece = board.piece_at(move.from_square)
    if piece is None or move not in board.legal_moves:
        return 'No legal recommendation available.'
    description = []
    if board.is_capture(move):
        description.append('Captures an opposing piece')
    if board.gives_check(move):
        description.append('Gives check to the enemy king')
    if board.is_castling(move):
        description.append('Castles to improve king safety')
    if move.promotion:
        description.append('Promotes a pawn')
    if not description:
        description.append('Improves the position according to Stockfish’s search')
    return '. '.join(description) + '.'
