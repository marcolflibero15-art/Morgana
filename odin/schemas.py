from pydantic import BaseModel
from datetime import datetime


class MemoryNode(BaseModel):
    id: str
    text: str
    timestamp: datetime

    importance: float = 0.5
    frequency: int = 1

    cluster: str | None = None

    links: list[str] = []   