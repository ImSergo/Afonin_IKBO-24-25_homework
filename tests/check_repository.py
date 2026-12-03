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


def git_lines(*args: str) -> list[str]:
    """Возвращает строки вывода Git из текущего каталога."""
    result = subprocess.run(
        ["git", "-c", "i18n.logOutputEncoding=UTF-8", *args],
        check=True,
        capture_output=True,
        encoding="utf-8",
    )
    return result.stdout.splitlines()


def check_structure(files: set[str]) -> list[str]:
    """Проверяет наличие обязательных файлов и каталогов."""
    issues = [f"Отсутствует {name}" for name in sorted(REQUIRED_FILES - files)]
    if not files & LAUNCHERS:
        issues.append("Отсутствует run.bat, run.sh или Makefile")
    for folder in ("src", "tests"):
        if not any(path.startswith(f"{folder}/") for path in files):
            issues.append(f"Отсутствует каталог {folder}/")
    return issues


def check_function(node: ast.FunctionDef | ast.AsyncFunctionDef) -> list[str]:
    """Проверяет длину функции и количество её параметров."""
    args = node.args
    count = len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
    count += int(args.vararg is not None) + int(args.kwarg is not None)
    span = node.end_lineno - node.lineno + 1
    issues = []
    if span > MAX_FUNCTION_LINES:
        issues.append(f"{node.name}: слишком длинная функция ({span} строк)")
    if count > MAX_PARAMETERS:
        issues.append(f"{node.name}: слишком много параметров ({count})")
    return issues


def is_numeric_literal(node: ast.expr) -> bool:
    """Распознаёт числовой литерал, в том числе со знаком."""
    if isinstance(node, ast.UnaryOp):
        return is_numeric_literal(node.operand)
    return isinstance(node, ast.Constant) and type(node.value) in (
        int, float, complex
    )


def check_python(filename: Path, content: str) -> list[str]:
    """Проверяет ограничения функций и числовые литералы в сравнениях."""
    issues = []
    for node in ast.walk(ast.parse(content, filename=str(filename))):
        if isinstance(node, FUNCTION_NODES):
            issues.extend(
                f"{filename}:{node.lineno}: {issue}"
                for issue in check_function(node)
            )
        if isinstance(node, ast.Compare):
            if any(map(is_numeric_literal, (node.left, *node.comparators))):
                message = "числовой литерал в сравнении"
                issues.append(f"{filename}:{node.lineno}: {message}")
    return issues


def check_file(filename: Path) -> list[str]:
    """Проверяет текстовый формат и ограничения длины файла и строк."""
    try:
        content = filename.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return [f"{filename}: ожидается текстовый файл в UTF-8"]
    if "\x00" in content:
        return [f"{filename}: бинарный файл"]
    lines = content.splitlines()
    limit = MAX_PYTHON_LINE if filename.suffix == ".py" else MAX_OTHER_LINE
    issues = [
        f"{filename}:{index}: длина строки {len(line)} > {limit}"
        for index, line in enumerate(lines, start=1)
        if len(line) > limit
    ]
    if len(lines) > MAX_FILE_LINES:
        issues.append(f"{filename}: слишком длинный файл ({len(lines)} строк)")
    if filename.suffix == ".py":
        issues.extend(check_python(filename, content))
    return issues


def main() -> int:
    """Печатает все нарушения или подтверждение успешной проверки."""
    files = set(git_lines("ls-files"))
    issues = check_structure(files)
    ignored = git_lines("ls-files", "-ci", "--exclude-per-directory=.gitignore")
    issues.extend(
        f"{path}: отслеживаемый файл исключён правилами .gitignore"
        for path in ignored
    )
    issues.extend(
        f"Некорректное сообщение коммита: {subject}"
        for subject in git_lines("log", "--format=%s")
        if not SCOPED_COMMIT.fullmatch(subject)
    )
    for filename in sorted(files):
        issues.extend(check_file(Path(filename)))
    if issues:
        print("\n".join(issues))
        return 1
    print("Оформление репозитория и история коммитов: проверка пройдена.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
