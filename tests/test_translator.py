"""Проверки грамматики варианта №2, XML и командной строки."""

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from src.translator import ConfigurationError, parse_configuration, translate


ROOT = Path(__file__).resolve().parents[1]


def run_cli(*arguments: str | Path) -> subprocess.CompletedProcess:
    """Запускает основной модуль тем же Python, что и тесты."""
    command = [sys.executable, "-X", "utf8", "-m", "src", *map(str, arguments)]
    return subprocess.run(
        command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False
    )


class ParserTests(unittest.TestCase):
    """Проверяет допустимые конструкции и диагностику ошибок."""

    def test_signed_decimal_numbers(self):
        values = parse_configuration("+12 -4 0 007 ٢")
        self.assertEqual(values, (12, -4, 0, 7, 2))

    def test_strings_preserve_contents(self):
        source = "q() q(  Строка -- [<>&] ${Var}\nвторая строка  )"
        self.assertEqual(
            parse_configuration(source),
            ("", "  Строка -- [<>&] ${Var}\nвторая строка  "),
        )

    def test_empty_and_nested_arrays(self):
        self.assertEqual(
            parse_configuration("[] [[1 q(два)] [ [-3] [] ]]"),
            ((), ((1, "два"), ((-3,), ()))),
        )

    def test_comments_separate_values(self):
        text = "-- начало\n[+1-- комментарий\n -2]-- без перевода строки"
        self.assertEqual(parse_configuration(text), ((1, -2),))
        self.assertEqual(parse_configuration("-- только комментарий"), ())

    def test_declarations_and_references(self):
        text = """
        const Port_2 = +8080
        const Title = q(Сервис)
        const Defaults = [${Port_2} [${Title}]]
        const Copy = ${Defaults}
        ${Title} [${Copy} ${Port_2}] ${Defaults}
        """
        defaults = (8080, ("Сервис",))
        self.assertEqual(
            parse_configuration(text), ("Сервис", (defaults, 8080), defaults)
        )

    def test_declarations_do_not_emit_values(self):
        source = "const const=1 const q=${const}"
        self.assertEqual(parse_configuration(source), ())

    def test_constants_are_case_sensitive(self):
        source = "const Name=1 const name=2 ${Name} ${name}"
        self.assertEqual(parse_configuration(source), (1, 2))

    def test_empty_document(self):
        self.assertEqual(parse_configuration(" \n\t "), ())

    def test_invalid_syntax(self):
        cases = (
            "1.5",
            "1e2",
            "+",
            "[1-2]",
            "[1, 2]",
            "[const x=1]",
            "[1 [2]",
            "[1]]",
            "q(незакрытая строка",
            "const _bad = 1",
            "const 1bad = 1",
            "const плохоеИмя = 1",
            "const x 1",
            "const x =",
            "const x = bare",
            "${_bad}",
            "${ name }",
        )
        for text in cases:
            with self.subTest(text=text):
                with self.assertRaisesRegex(ConfigurationError, r"^\d+:\d+:"):
                    parse_configuration(text)

    def test_error_locations(self):
        with self.assertRaisesRegex(ConfigurationError, r"^2:3:.*синтаксис"):
            parse_configuration("-- строка\n[1, 2]")
        with self.assertRaisesRegex(ConfigurationError, r"^2:1:.*конец файла"):
            parse_configuration("[1\n")

    def test_undefined_and_forward_references(self):
        for text in ("${Missing}", "${Missing}\nconst Missing=42"):
            with self.subTest(text=text):
                with self.assertRaisesRegex(ConfigurationError, "не объявлена"):
                    parse_configuration(text)

    def test_duplicate_declaration(self):
        text = "const x=1\nconst x=2"
        diagnostic = r"^2:7:.*уже объявлена"
        with self.assertRaisesRegex(ConfigurationError, diagnostic):
            parse_configuration(text)

    def test_constants_are_local_to_each_document(self):
        parse_configuration("const x=7 ${x}")
        with self.assertRaisesRegex(ConfigurationError, "не объявлена"):
            parse_configuration("${x}")

    def test_invalid_xml_character_in_string(self):
        with self.assertRaisesRegex(ConfigurationError, "символ XML"):
            parse_configuration("q(abc\x00)")

    def test_long_integer_is_written_in_full(self):
        digits = "9" * 5000
        root = ElementTree.fromstring(translate(f"+{digits} -000"))
        self.assertEqual(root.findtext("number"), digits)
        self.assertEqual(root.findtext("number[2]"), "0")


class CliTests(unittest.TestCase):
    """Проверяет ввод, вывод и завершение при файловых ошибках."""

    def test_writes_utf8_xml_and_escapes_text(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "вход файл.cfg"
            target = Path(directory) / "result.xml"
            source.write_text("const x=-2\n[q( А & < Б ) [${x}]]", "utf-8-sig")
            result = run_cli("--input", source, "--output", target)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout, "")
            xml = target.read_bytes()
            self.assertTrue(xml.startswith(b"<?xml"))
            self.assertIn(b"&amp; &lt;", xml)
            root = ElementTree.fromstring(xml)
            self.assertEqual(root.tag, "configuration")
            self.assertEqual(root.findtext("array/string"), " А & < Б ")
            self.assertEqual(root.findtext("array/array/number"), "-2")

    def test_all_three_domain_examples(self):
        cases = {
            "web_server": ("Веб-сервер", "array/array/number", "8080"),
            "greenhouse": ("Северная зона", "array/array/number[2]", "-3"),
            "library": (
                "Городская библиотека", "array/array/array/number", "14"
            ),
        }
        with TemporaryDirectory() as directory:
            for name, (title, field, value) in cases.items():
                with self.subTest(name=name):
                    source = ROOT / "examples" / f"{name}.cfg"
                    target = Path(directory) / f"{name}.xml"
                    result = run_cli("-i", source, "-o", target)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    root = ElementTree.parse(target).getroot()
                    self.assertEqual(root.findtext("array/string"), title)
                    self.assertEqual(root.findtext(field), value)

    def test_bad_config_does_not_replace_existing_xml(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "broken.cfg"
            target = Path(directory) / "existing.xml"
            source.write_text("[1, 2]", encoding="utf-8")
            target.write_bytes(b"<original />")
            result = run_cli("-i", source, "-o", target)
            self.assertEqual(result.returncode, 1)
            self.assertIn("broken.cfg:1:3:", result.stderr)
            self.assertEqual(target.read_bytes(), b"<original />")
            self.assertNotIn("Traceback", result.stderr)

    def test_missing_input_and_bad_encoding_do_not_create_output(self):
        with TemporaryDirectory() as directory:
            source = Path(directory) / "missing.cfg"
            target = Path(directory) / "result.xml"
            result = run_cli("-i", source, "-o", target)
            self.assertEqual(result.returncode, 1)
            self.assertIn("missing.cfg", result.stderr)
            source.write_bytes(b"\xff")
            result = run_cli("-i", source, "-o", target)
            self.assertEqual(result.returncode, 1)
            self.assertIn("UTF-8", result.stderr)
            self.assertFalse(target.exists())

    def test_cleans_temporary_output_if_replace_fails(self):
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            source = folder / "input.cfg"
            source.write_text("1", encoding="utf-8")
            target = folder / "result.xml"
            target.mkdir()
            result = run_cli("-i", source, "-o", target)
            self.assertEqual(result.returncode, 1)
            self.assertTrue(target.is_dir())
            self.assertEqual(set(folder.iterdir()), {source, target})

    def test_requires_both_flags(self):
        for option in ("--input", "--output"):
            with self.subTest(option=option):
                result = run_cli(option, "file")
                self.assertEqual(result.returncode, 2)
                self.assertIn("required", result.stderr)

    def test_xml_preserves_empty_values_and_order(self):
        root = ElementTree.fromstring(translate("1 q() [] q(  )"))
        self.assertEqual(
            [item.tag for item in root], ["number", "string", "array", "string"]
        )
        self.assertEqual(root.findtext("string"), "")
        self.assertEqual(root.findall("string")[-1].text, "  ")
