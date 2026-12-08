"""farm_lib replacement — encrypted vault loader. 🔬 zync + 🦞
Original package imported farm_lib.load_account() from outside the zip (unaudited).
This shim loads the dedicated SAMB maker from AES-GCM/PBKDF2-600k vault only."""
from samb_vault import load_account  # noqa: F401
