"""Разбор конфигурации варианта №2 и её преобразование в XML."""

import re
from decimal import Decimal
from typing import TypeAlias
from xml.etree import ElementTree

from lark import Lark, Token, UnexpectedInput, UnexpectedToken, v_args
from lark.exceptions import VisitError
from lark.visitors import Discard, Transformer_NonRecursive

GRAMMAR = r"""
start: _GAP? [statement (_GAP statement)* _GAP?] -> sequence

?statement: declaration | value
declaration: "const" _GAP NAME _GAP? "=" _GAP? value

?value: NUMBER -> number
      | STRING -> string
      | REFERENCE -> reference
      | array

array: "[" _GAP? [value (_GAP value)* _GAP?] "]" -> sequence

NAME: /[a-zA-Z][_a-zA-Z0-9]*/
NUMBER: /[+-]?\d+/
STRING: /q\([^)]*\)/
REFERENCE: "${" NAME "}"
_GAP: /(?:\s|--[^\r\n]*)+/
"""

Value: TypeAlias = Decimal | str | tuple["Value", ...]
PARSER = Lark(GRAMMAR, parser="lalr", maybe_placeholders=False)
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

    def sequence(self, *values: Value) -> tuple[Value, ...]:
        """Сохраняет значения документа или массива по порядку."""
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

    def number(self, token: Token) -> Decimal:
        """Преобразует целый литерал без ограничения на число цифр."""
        value = Decimal(token)
        return value.copy_abs() if value.is_zero() else value

    def string(self, token: Token) -> str:
        """Извлекает строку и проверяет допустимость её символов в XML."""
        value = token[2:-1]
        if INVALID_XML_CHAR.search(value):
            raise at_token(token, "строка содержит недопустимый символ XML")
        return value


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
        return Evaluator().transform(PARSER.parse(text))
    except UnexpectedInput as error:
        raise syntax_error(text, error) from error
    except VisitError as error:
        if isinstance(error.orig_exc, ConfigurationError):
            raise error.orig_exc from error
        raise


def append_value(parent: ElementTree.Element, value: Value) -> None:
    """Добавляет элемент XML и сохраняет вложенность массивов."""
    if isinstance(value, tuple):
        array = ElementTree.SubElement(parent, "array")
        for item in value:
            append_value(array, item)
    elif isinstance(value, Decimal):
        ElementTree.SubElement(parent, "number").text = str(value)
    else:
        ElementTree.SubElement(parent, "string").text = value


def translate(text: str) -> bytes:
    """Преобразует конфигурацию в XML с декларацией UTF-8."""
    root = ElementTree.Element("configuration")
    for value in parse_configuration(text):
        append_value(root, value)
    ElementTree.indent(root)
    xml = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    return xml + b"\n"
