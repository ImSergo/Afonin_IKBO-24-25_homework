"""Проверяет структуру, историю и ограничения из задания."""

import ast
import re
import subprocess
from pathlib import Path

MAX_FILE_LINES = 1000
MAX_PYTHON_LINE = 80
MAX_OTHER_LINE = 120
MAX_FUNCTION_LINES = 40
MAX_PARAMETERS = 7
REQUIRED_FILES = {"README.md", ".gitignore"}
LAUNCHERS = {"run.bat", "run.sh", "Makefile"}
SCOPED_COMMIT = re.compile(r"[a-z]+\([a-z0-9][a-z0-9-]*\)!?: \S.*")
FUNCTION_NODES = (ast.FunctionDef, ast.AsyncFunctionDef)


def require(condition: bool, message: str) -> None:
    """Завершает проверку с сообщением о нарушении."""
    if not condition:
        raise SystemExit(message)


def git_lines(*args: str) -> list[str]:
    """Возвращает строки вывода Git из текущего каталога."""
    output = subprocess.check_output(
        ["git", "-c", "i18n.logOutputEncoding=UTF-8", *args],
        encoding="utf-8",
    )
    return output.splitlines()


def check_structure(files: set[str]) -> None:
    """Проверяет наличие обязательных файлов и каталогов."""
    for name in sorted(REQUIRED_FILES):
        require(name in files, f"Отсутствует {name}")
    require(bool(files & LAUNCHERS), "Отсутствует run.bat, run.sh или Makefile")
    for folder in ("src", "tests"):
        present = any(path.startswith(f"{folder}/") for path in files)
        require(present, f"Отсутствует каталог {folder}/")


def check_function(
    filename: Path, node: ast.FunctionDef | ast.AsyncFunctionDef
) -> None:
    """Проверяет длину функции и количество её параметров."""
    args = node.args
    count = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    count += int(args.vararg is not None) + int(args.kwarg is not None)
    start = min([node.lineno, *(item.lineno for item in node.decorator_list)])
    span = node.end_lineno - start + 1
    location = f"{filename}:{node.lineno}: {node.name}"
    require(span <= MAX_FUNCTION_LINES, f"{location}: {span} строк в функции")
    require(count <= MAX_PARAMETERS, f"{location}: {count} параметров")


def is_numeric_literal(node: ast.expr) -> bool:
    """Распознаёт числовой литерал, в том числе со знаком."""
    if isinstance(node, ast.UnaryOp):
        return is_numeric_literal(node.operand)
    return isinstance(node, ast.Constant) and type(node.value) in (
        int, float, complex
    )


def check_python(filename: Path, content: str) -> None:
    """Проверяет ограничения функций и числовые литералы в сравнениях."""
    for node in ast.walk(ast.parse(content, filename=str(filename))):
        if isinstance(node, FUNCTION_NODES):
            check_function(filename, node)
        elif isinstance(node, ast.Compare):
            operands = (node.left, *node.comparators)
            message = f"{filename}:{node.lineno}: числовой литерал в сравнении"
            require(not any(map(is_numeric_literal, operands)), message)


def check_file(filename: Path) -> None:
    """Проверяет текстовый формат и ограничения длины файла и строк."""
    try:
        content = filename.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        raise SystemExit(f"{filename}: ожидается файл в UTF-8") from None
    require("\x00" not in content, f"{filename}: бинарный файл")
    lines = content.splitlines()
    require(len(lines) <= MAX_FILE_LINES, f"{filename}: {len(lines)} строк")
    is_python = filename.suffix == ".py"
    limit = MAX_PYTHON_LINE if is_python else MAX_OTHER_LINE
    for index, line in enumerate(lines, start=1):
        require(len(line) <= limit, f"{filename}:{index}: свыше {limit} знаков")
    if is_python:
        check_python(filename, content)


def main() -> None:
    """Проверяет отслеживаемые файлы и историю коммитов."""
    files = set(git_lines("ls-files"))
    check_structure(files)
    ignored = git_lines("ls-files", "-ci", "--exclude-per-directory=.gitignore")
    require(not ignored, f"Отслеживаемые файлы из .gitignore: {ignored}")
    for subject in git_lines("log", "--format=%s"):
        message = f"Некорректное сообщение коммита: {subject}"
        require(bool(SCOPED_COMMIT.fullmatch(subject)), message)
    for filename in sorted(files):
        check_file(Path(filename))
    print("Оформление репозитория и история коммитов: проверка пройдена.")


if __name__ == "__main__":
    main()
