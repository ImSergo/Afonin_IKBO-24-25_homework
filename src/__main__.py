"""Командная строка для конвертации конфигурационного файла в XML."""

import argparse
import sys
from pathlib import Path
from tempfile import NamedTemporaryFile

from .parser import ConfigurationError, parse_configuration
from .xml_output import render_xml


def write_xml(destination: Path, content: bytes) -> None:
    """Заменяет выходной файл после успешной записи всего документа."""
    temporary_path = None
    try:
        with NamedTemporaryFile(dir=destination.parent, delete=False) as file:
            temporary_path = Path(file.name)
            file.write(content)
        temporary_path.replace(destination)
        temporary_path = None
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    """Обрабатывает параметры, запускает конвертацию и сообщает об ошибках."""
    parser = argparse.ArgumentParser(
        description="Преобразовать учебную конфигурацию варианта №2 в XML.",
    )
    parser.add_argument(
        "-i", "--input", type=Path, required=True, help="входной файл UTF-8"
    )
    parser.add_argument(
        "-o", "--output", type=Path, required=True, help="выходной файл XML"
    )
    args = parser.parse_args(argv)
    try:
        text = args.input.read_text(encoding="utf-8-sig")
        write_xml(args.output, render_xml(parse_configuration(text)))
    except ConfigurationError as error:
        print(f"{args.input}:{error}", file=sys.stderr)
        return 1
    except UnicodeError:
        print(f"{args.input}: ожидается файл в UTF-8", file=sys.stderr)
        return 1
    except OSError as error:
        print(f"Ошибка файла: {error}", file=sys.stderr)
        return 1
    except RecursionError:
        print(f"{args.input}: слишком глубокая вложенность", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
