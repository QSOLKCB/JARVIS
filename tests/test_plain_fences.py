import unittest
from jarvis.plain import PlainStream, normalize

class FenceTests(unittest.TestCase):
    def assert_streams(self, raw, expected):
        self.assertEqual(normalize(raw), expected)
        for split in range(len(raw)+1):
            with self.subTest(split=split):
                stream=PlainStream()
                self.assertEqual(stream.feed(raw[:split])+stream.feed(raw[split:])+stream.feed("",final=True),expected)
        stream=PlainStream()
        self.assertEqual("".join(stream.feed(ch) for ch in raw)+stream.feed("",final=True),expected)

    def test_reported_python_starred_unpacking(self):
        code='```python\ntick = "`"\n*items, last = values\n```'
        self.assert_streams(code,code)
        self.assert_streams(code+'\n*Done*.',code+'\nDone.')

    def test_fence_marker_and_minimum_length(self):
        code='````python\n```\n*items = values\n~~~\n**p = 2\n`````'
        self.assert_streams(code+'\n*Done*.',code+'\nDone.')

    def test_tilde_fence_and_invalid_closing_line(self):
        code='~~~python\n```\n~~~ not a closing fence\n*items, last = values\n  ~~~  '
        self.assert_streams(code+'\n*Done*.',code+'\nDone.')

    def test_inline_delimiter_length(self):
        code='``literal ` *items ``'
        self.assert_streams(code+' *Done*.',code+' Done.')

    def test_unclosed_fence_stays_literal(self):
        code='```python\n`\n*items, last = values'
        self.assert_streams(code,code)

    def test_existing_conversational_contracts(self):
        raw='*Ah*, *brilliant*. **snaps fingers** You *really* did that. 2 * 2 and 2*2. x_y #42. `*p`.'
        expected='Ah, brilliant.  You really did that. 2 * 2 and 2*2. x_y #42. `*p`.'
        self.assert_streams(raw,expected)
        code='Example: ```\n*p = x*y;\n**p = 2;\n```\n2 * 2'
        self.assert_streams(code,code)
