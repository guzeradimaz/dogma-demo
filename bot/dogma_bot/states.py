from aiogram.fsm.state import State, StatesGroup


class Client(StatesGroup):
    phone = State()


class Admin(StatesGroup):
    add = State()
