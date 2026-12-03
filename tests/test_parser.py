"""Проверки грамматики варианта №2 и вычисления констант."""

import unittest

from src.parser import ConfigurationError, parse_configuration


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
