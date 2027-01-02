import unittest
from unittest.mock import patch

from app.utils import macos_quit


class MacosQuitTests(unittest.TestCase):
    def test_sans_effet_hors_de_macos(self):
        for system in ("Linux", "Windows"):
            with patch("platform.system", return_value=system), \
                    patch.object(macos_quit, "_install") as install:
                self.assertFalse(macos_quit.allow_system_shutdown())
                install.assert_not_called()

    def test_une_erreur_laisse_l_application_demarrer(self):
        with patch("platform.system", return_value="Darwin"), \
                patch.object(macos_quit, "_install", side_effect=OSError):
            self.assertFalse(macos_quit.allow_system_shutdown())


if __name__ == "__main__":
    unittest.main()
