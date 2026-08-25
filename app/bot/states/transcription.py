"""FSM states for audio transcription."""

from aiogram.fsm.state import State, StatesGroup


class TranscriptionStates(StatesGroup):
    """States used while collecting audio for transcription."""

    waiting_for_audio = State()
    result_ready = State()
