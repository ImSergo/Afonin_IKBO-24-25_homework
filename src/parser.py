"""Разбор грамматики Lark и подстановка объявленных констант."""

import re
from pathlib import Path
from typing import TypeAlias

from lark import Lark, Token, UnexpectedInput, UnexpectedToken, v_args
from lark.exceptions import VisitError
from lark.visitors import Discard, Transformer_NonRecursive

Value: TypeAlias = int | str | tuple["Value", ...]

PARSER = Lark.open(
    str(Path(__file__).with_name("configuration.lark")),
    parser="lalr",
    maybe_placeholders=False,
)
INVALID_XML_CHAR = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]")


class ConfigurationError(ValueError):
    """Ошибка исходного текста, которую можно показать пользователю."""


def at_token(token: Token, message: str) -> ConfigurationError:
    """Привязывает сообщение к позиции токена в исходном файле."""
    return ConfigurationError(f"{token.line}:{token.column}: {message}")


@v_args(inline=True)
class Evaluator(Transformer_NonRecursive):
    """Вычисляет значения в порядке чтения исходного файла."""

    def __init__(self) -> None:
        """Создаёт отдельную таблицу констант для каждого файла."""
        super().__init__()
        self.constants: dict[str, Value] = {}

    def start(self, *values: Value) -> tuple[Value, ...]:
        """Сохраняет значения верхнего уровня по порядку."""
        return values

    def declaration(self, name: Token, value: Value):
        """Запоминает константу и исключает её объявление из результата."""
        if name in self.constants:
            message = f"константа «{name}» уже объявлена"
            raise at_token(name, message)
        self.constants[name] = value
        return Discard

    def reference(self, token: Token) -> Value:
        """Подставляет значение ранее объявленной константы."""
        name = token[2:-1]
        if name not in self.constants:
            message = f"константа «{name}» не объявлена"
            raise at_token(token, message)
        return self.constants[name]

    def number(self, token: Token) -> int:
        """Преобразует десятичный литерал в целое число."""
        try:
            return int(token)
        except ValueError as error:
            raise at_token(token, "слишком длинное целое число") from error

    def string(self, token: Token) -> str:
        """Извлекает строку и проверяет допустимость её символов в XML."""
        value = token[2:-1]
        if INVALID_XML_CHAR.search(value):
            raise at_token(token, "строка содержит недопустимый символ XML")
        return value

    def array(self, *values: Value) -> tuple[Value, ...]:
        """Сохраняет элементы массива по порядку, включая вложенные."""
        return values


def syntax_error(text: str, error: UnexpectedInput) -> ConfigurationError:
    """Формирует диагностику синтаксиса со строкой и столбцом."""
    if isinstance(error, UnexpectedToken) and error.token.type == "$END":
        line = text.count("\n") + 1
        column = len(text.rsplit("\n", 1)[-1]) + 1
        message = f"{line}:{column}: неожиданный конец файла"
    else:
        context = error.get_context(text).rstrip()
        message = f"{error.line}:{error.column}: неверный синтаксис\n{context}"
    return ConfigurationError(message)


def parse_configuration(text: str) -> tuple[Value, ...]:
    """Возвращает значения документа после разбора и подстановки."""
    try:
        tree = PARSER.parse(text)
    except UnexpectedInput as error:
        raise syntax_error(text, error) from error
    try:
        return Evaluator().transform(tree)
    except VisitError as error:
        if isinstance(error.orig_exc, ConfigurationError):
            raise error.orig_exc from error
        raise
