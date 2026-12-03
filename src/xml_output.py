"""Представление чисел, строк и массивов в XML."""

from xml.etree import ElementTree

from .parser import Value


def append_value(parent: ElementTree.Element, value: Value) -> None:
    """Добавляет типизированный элемент, сохраняя вложенность массивов."""
    if isinstance(value, tuple):
        array = ElementTree.SubElement(parent, "array")
        for item in value:
            append_value(array, item)
    elif isinstance(value, int):
        ElementTree.SubElement(parent, "number").text = str(value)
    else:
        ElementTree.SubElement(parent, "string").text = value


def render_xml(values: tuple[Value, ...]) -> bytes:
    """Возвращает XML-документ с декларацией UTF-8."""
    root = ElementTree.Element("configuration")
    for value in values:
        append_value(root, value)
    ElementTree.indent(root)
    xml = ElementTree.tostring(root, encoding="utf-8", xml_declaration=True)
    return xml + b"\n"
