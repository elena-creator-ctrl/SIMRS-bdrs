"""Uji tombol tetesan darah (Perkiraan stok -> Pasokan UTD)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import bdrs_tombol_utd as TU  # noqa: E402
from streamlit.testing.v1 import AppTest  # noqa: E402

# Skrip uji: meniru daftar menu (U.PAGES) dan mencatat ke mana st.switch_page diarahkan.
SCRIPT = ("import sys; sys.path.insert(0, {root!r})\nimport streamlit as st\nimport bdrs_ui as U\n"
          "import bdrs_tombol_utd as TU\n{register}"
          "st.switch_page = lambda page: st.session_state.__setitem__('went', page)\nTU.show_button()\n")


def run(register: bool) -> AppTest:
    code = SCRIPT.format(root=str(ROOT), register="U.PAGES['pasokan'] = 'halaman-pasokan'\n" if register else "")
    at = AppTest.from_string(code, default_timeout=30)
    at.run()
    return at


class TombolUTD(unittest.TestCase):
    def test_svg_and_css_are_valid(self):
        self.assertTrue(TU.DROP_URI.startswith("data:image/svg+xml,%3Csvg"))
        self.assertNotIn("#", TU.DROP_URI)                 # '#' harus di-encode agar URL CSS tidak terpotong
        self.assertIn(f".st-key-{TU.BUTTON_KEY}", TU.CSS)

    def test_button_shown_when_menu_is_available(self):
        at = run(True)
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual([b.label for b in at.button], ["Pasokan UTD"])
        self.assertTrue(any("data:image/svg+xml" in m.value for m in at.markdown))

    def test_button_hidden_when_user_has_no_access_to_menu(self):
        at = run(False)
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(len(at.button), 0)

    def test_click_goes_to_pasokan_page(self):
        at = run(True)
        at.button[0].click()
        at.run()
        self.assertFalse(at.exception, [e.value for e in at.exception])
        self.assertEqual(at.session_state["went"], "halaman-pasokan")


if __name__ == "__main__":
    unittest.main()
