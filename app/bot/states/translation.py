"""FSM states for text and document translation."""

from aiogram.fsm.state import State, StatesGroup


class TranslationStates(StatesGroup):
    """States used while collecting text or a document for translation."""

    waiting_for_source = State()
    waiting_for_text = State()
    waiting_for_document = State()
    processing_document = State()
    confirming_language = State()
