"""Comprova les metadades i la detecció de catàlegs desactualitzats."""

import importlib.util
import io
from pathlib import Path
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "catalog", Path(__file__).resolve().parents[1] / "generate_catalog.py"
)
catalog = importlib.util.module_from_spec(spec)
spec.loader.exec_module(catalog)


class CatalogTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.docs = self.root / "docs"
        self.docs.mkdir()

    def write(self, name, content):
        path = self.docs / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_metadata_only_and_deterministic_order(self):
        self.write("z.md", '---\ntitle: >-\n  Títol llarg\n  en català\n'
                   'tags: [hall, 8181, hall, postgresql]\n---\n'
                   '# Cos\n```yaml\ntags: [ignorat]\n```\n')
        self.write("a.md", '---\ntitle: Primer\n---\n# Cos\n')
        self.assertEqual(catalog.generate_catalog(self.docs),
                         'path\ttitle\ttags\na.md\tPrimer\t\n'
                         'z.md\tTítol llarg en català\t8181, hall, postgresql\n')

    def test_heading_fallback(self):
        path = self.write("a.md", '---\ntags: [hall]\n---\n\n# Títol alternatiu\n')
        self.assertEqual(catalog.read_metadata(path), ("Títol alternatiu", ["hall"]))

    def test_invalid_metadata(self):
        for content in ('# Sense YAML\n', '---\ntitle: Incomplet\n',
                        '---\n- llista\n---\n', '---\ntags: []\n---\n',
                        '---\ntitle: Títol\ntags: hall\n---\n',
                        '---\ntitle: Títol\ntags: [{hall: edison}]\n---\n'):
            with self.subTest(content=content):
                path = self.write("a.md", content)
                with self.assertRaises(ValueError):
                    catalog.read_metadata(path)

    def test_check_detects_changes_without_writing(self):
        self.write("a.md", '---\ntitle: Primer\ntags: [hall]\n---\n')
        target = self.root / "catalog.tsv"
        with patch.object(catalog, "ROOT", self.root), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            self.assertEqual(catalog.main(["--check"]), 1)
            self.assertFalse(target.exists())
            self.assertEqual(catalog.main([]), 0)
            original = target.read_bytes()
            self.assertEqual(catalog.main(["--check"]), 0)
            self.write("b.md", '---\ntitle: Segon\n---\n')
            self.assertEqual(catalog.main(["--check"]), 1)
            self.assertEqual(target.read_bytes(), original)
            catalog.main([])
            self.assertEqual(catalog.main(["--check"]), 0)
            (self.docs / "a.md").unlink()
            self.assertEqual(catalog.main(["--check"]), 1)


if __name__ == "__main__":
    unittest.main()
