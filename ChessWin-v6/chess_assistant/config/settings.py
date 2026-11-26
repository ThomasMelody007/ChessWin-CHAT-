from dataclasses import dataclass
from pathlib import Path
import json

SETTINGS = Path.home() / '.chesswin' / 'settings.json'

@dataclass
class Settings:
    engine_path: str = ''
    depth: int = 15
    multipv: int = 3
    threads: int = 2
    board_theme: str = "Tournament"

    @classmethod
    def load(cls):
        try:
            data = json.loads(SETTINGS.read_text(encoding='utf-8'))
            return cls(**{k:v for k,v in data.items() if k in cls.__dataclass_fields__})
        except (OSError, ValueError, TypeError):
            return cls()

    def save(self):
        SETTINGS.parent.mkdir(parents=True, exist_ok=True)
        SETTINGS.write_text(json.dumps(self.__dict__, indent=2), encoding='utf-8')
