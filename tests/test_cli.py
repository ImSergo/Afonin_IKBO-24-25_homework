"""Сквозные проверки запуска конвертера и содержимого XML."""

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from xml.etree import ElementTree

from src.xml_output import render_xml

ROOT = Path(__file__).resolve().parents[1]


def run_cli(*arguments: str | Path) -> subprocess.CompletedProcess:
    """Запускает основной модуль тем же Python, что и тесты."""
    command = [sys.executable, "-X", "utf8", "-m", "src", *map(str, arguments)]
    return subprocess.run(
        command, cwd=ROOT, capture_output=True, encoding="utf-8", check=False
    )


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
        root = ElementTree.fromstring(render_xml((1, "", (), "  ")))
        self.assertEqual(
            [item.tag for item in root], ["number", "string", "array", "string"]
        )
        self.assertEqual(root.findtext("string"), "")
        self.assertEqual(root.findall("string")[-1].text, "  ")
