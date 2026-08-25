"""FSM states for key-point extraction."""

from aiogram.fsm.state import State, StatesGroup


class SummaryStates(StatesGroup):
    """States used while collecting text or a document for a summary."""

    waiting_for_text = State()
    waiting_for_document = State()
