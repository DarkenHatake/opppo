"""Практическая работа 1.1, вариант 14. Обработка команд из файла."""

import argparse
import operator
import re
import shlex
import sys
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, fields
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, ClassVar, TextIO, cast


@dataclass(frozen=True)
class Pet(ABC):
    name: str
    last_vet_visit: date
    kind: ClassVar[str]
    label: ClassVar[str]

    @abstractmethod
    def details(self) -> str:
        """Возвращает поля, характерные для конкретного вида."""

    def __str__(self) -> str:
        return (
            f"{self.label} | Имя: {self.name} | "
            f"Визит к ветеринару: {self.last_vet_visit.isoformat()} | {self.details()}"
        )


@dataclass(frozen=True)
class Dog(Pet):
    kind: ClassVar[str] = "dog"
    label: ClassVar[str] = "Собака"
    breed: str
    age: int
    weight: Decimal

    def details(self) -> str:
        return f"Порода: {self.breed} | Возраст: {self.age} лет | Вес: {self.weight} кг"


@dataclass(frozen=True)
class Cat(Pet):
    kind: ClassVar[str] = "cat"
    label: ClassVar[str] = "Кошка"
    breed: str
    age: int
    fur_color: str

    def details(self) -> str:
        return f"Порода: {self.breed} | Возраст: {self.age} лет | Шерсть: {self.fur_color}"


@dataclass(frozen=True)
class Parrot(Pet):
    kind: ClassVar[str] = "parrot"
    label: ClassVar[str] = "Попугай"
    species: str
    wingspan: Decimal

    def details(self) -> str:
        return f"Вид: {self.species} | Размах крыльев: {self.wingspan} см"


class PetContainer:
    def __init__(self) -> None:
        self._pets: list[Pet] = []

    def add(self, pet: Pet) -> None:
        self._pets.append(pet)

    def remove(self, matches: Callable[[Pet], bool]) -> None:
        self._pets = [pet for pet in self._pets if not matches(pet)]

    def print_contents(self) -> None:
        print(f"Питомцев в контейнере: {len(self._pets)}")
        for pet in self._pets:
            print(pet)
        print()


PET_TYPES = {pet_type.kind: pet_type for pet_type in (Dog, Cat, Parrot)}
FIELD_TYPES = {
    field.name: cast(type, field.type)
    for pet_type in PET_TYPES.values()
    for field in fields(pet_type)
}
FIELD_TYPES["kind"] = str

COMPARISONS = {
    "==": operator.eq,
    "!=": operator.ne,
    ">": operator.gt,
    ">=": operator.ge,
    "<": operator.lt,
    "<=": operator.le,
}
CONDITION = re.compile(r"([a-z_]+)\s*(==|!=|>=|<=|>|<)\s*(.+)")


def parse_value(text: str, value_type: type) -> str | date | int | Decimal:
    text = text.strip()
    if not text:
        raise ValueError("пустое значение")
    if value_type is str:
        return text
    if value_type is date:
        try:
            parsed_date = date.fromisoformat(text)
        except ValueError:
            raise ValueError("укажите действительную дату в формате ГГГГ-ММ-ДД") from None
        if parsed_date.isoformat() != text:
            raise ValueError("укажите дату в формате ГГГГ-ММ-ДД")
        return parsed_date
    if value_type is int:
        try:
            return int(text)
        except ValueError:
            raise ValueError("ожидается целое число") from None

    try:
        value = Decimal(text.replace(",", "."))
    except InvalidOperation:
        raise ValueError("ожидается число") from None
    if not value.is_finite():
        raise ValueError("число должно быть конечным")
    return value


def parse_pet(arguments: str) -> Pet:
    tokens = shlex.split(arguments)
    if not tokens or tokens[0] not in PET_TYPES:
        raise ValueError("допустимые типы животных: dog, cat, parrot")

    pet_type = PET_TYPES[tokens[0]]
    pet_fields = fields(pet_type)
    if len(tokens) - 1 != len(pet_fields):
        field_order = " ".join(field.name for field in pet_fields)
        raise ValueError(f"формат: ADD {tokens[0]} {field_order}")

    # Имена аргументов заранее известны только выбранному классу dataclass.
    values: dict[str, Any] = {}
    for field, text in zip(pet_fields, tokens[1:]):
        value = parse_value(text, FIELD_TYPES[field.name])
        if field.name == "age" and isinstance(value, int) and value < 0:
            raise ValueError("возраст не может быть отрицательным")
        if field.name in ("weight", "wingspan") and isinstance(value, Decimal) and value <= 0:
            raise ValueError("вес и размах крыльев должны быть положительными")
        values[field.name] = value
    return pet_type(**values)


def parse_condition(arguments: str) -> Callable[[Pet], bool]:
    condition = CONDITION.fullmatch(arguments)
    if condition is None:
        raise ValueError("формат: REM поле оператор значение")

    field_name, sign, raw_value = condition.groups()
    if field_name not in FIELD_TYPES:
        raise ValueError(f"неизвестное поле «{field_name}»")
    value_type = FIELD_TYPES[field_name]
    if value_type is str and sign not in ("==", "!="):
        raise ValueError("для текста доступны только операторы == и !=")
    tokens = shlex.split(raw_value)
    if len(tokens) != 1:
        raise ValueError("значение с пробелами нужно заключить в кавычки")
    expected = parse_value(tokens[0], value_type)
    compare = COMPARISONS[sign]

    def matches(pet: Pet) -> bool:
        # Питомец без запрошенного поля не подходит под условие.
        current = getattr(pet, field_name, None)
        return current is not None and compare(current, expected)

    return matches


class CommandProcessor:
    def __init__(self) -> None:
        self._container = PetContainer()

    def execute(self, command: str, arguments: str) -> None:
        match command.upper():
            case "ADD":
                self._container.add(parse_pet(arguments))
            case "REM":
                self._container.remove(parse_condition(arguments))
            case "PRINT":
                if arguments:
                    raise ValueError("PRINT выполняется без аргументов")
                self._container.print_contents()
            case _:
                raise ValueError(f"неизвестная команда «{command}»")


def process_commands(lines: TextIO) -> bool:
    processor = CommandProcessor()
    success = True
    for line_number, line in enumerate(lines, start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        command, *parts = line.split(maxsplit=1)
        arguments = parts[0] if parts else ""
        try:
            processor.execute(command, arguments)
        except ValueError as error:
            print(f"Строка {line_number}: {error}.", file=sys.stderr)
            success = False
    return success


def main() -> int:
    parser = argparse.ArgumentParser(description="Обработка файла команд учёта питомцев")
    parser.add_argument("commands", type=Path, help="путь к текстовому файлу команд")
    args = parser.parse_args()
    try:
        with args.commands.open(encoding="utf-8-sig") as file:
            return 0 if process_commands(file) else 1
    except (OSError, UnicodeError) as error:
        print(f"Ошибка чтения файла: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
