from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

spec = spec_from_file_location("init_local_env", Path(__file__).with_name("init-local-env.py"))
module = module_from_spec(spec)
spec.loader.exec_module(module)


class LocalEnvironmentTests(TestCase):
    def test_missing_or_bad_template_leaves_directory_unchanged(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            with self.assertRaises(FileNotFoundError):
                module.initialize(directory)
            self.assertFalse((directory / ".env").exists())
            (directory / ".env.example").write_text("POSTGRES_DB=oyna\n")
            with self.assertRaises(ValueError):
                module.initialize(directory)
            self.assertEqual([file.name for file in directory.iterdir()], [".env.example"])

    def test_fresh_file_is_private_and_existing_credentials_are_preserved(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / ".env.example").write_text((module.ROOT / ".env.example").read_text())
            module.initialize(directory)
            path = directory / ".env"
            text = path.read_text()
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            self.assertIn("DJANGO_SECRET_KEY=", text)
            module.initialize(directory)
            self.assertEqual(path.read_text(), text)

    def test_existing_broken_file_is_reported_without_overwrite(self):
        with TemporaryDirectory() as temporary:
            directory = Path(temporary)
            path = directory / ".env"
            path.touch()
            with self.assertRaises(ValueError):
                module.initialize(directory)
            self.assertEqual(path.read_text(), "")
