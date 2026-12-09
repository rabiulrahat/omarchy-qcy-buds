"""QCY MeloBuds N20 Pro RFCOMM/RCSP (`JL_NEW`) control library and CLI."""

from .protocol import (
    ANC_SCENES,
    ANC_STRENGTHS,
    EQ_PRESET_NAMES,
    FORBIDDEN_QCY_CMDS,
    FORBIDDEN_RCSP_OPCODES,
    KEY_ACTIONS,
    KEY_GESTURES,
)

__version__ = "0.1.0"

__all__ = [
    "__version__",
    "ANC_SCENES",
    "ANC_STRENGTHS",
    "EQ_PRESET_NAMES",
    "FORBIDDEN_QCY_CMDS",
    "FORBIDDEN_RCSP_OPCODES",
    "KEY_ACTIONS",
    "KEY_GESTURES",
]
