from fastapi.templating import Jinja2Templates
from pathlib import Path

templates = Jinja2Templates(directory=str(Path(__file__).parent / "templates"))
# Python 3.14 changed tuple hashing; Jinja2's LRU cache key can contain a dict (unhashable).
# Setting env.cache = None disables in-memory template caching entirely.
templates.env.cache = None  # type: ignore[assignment]
