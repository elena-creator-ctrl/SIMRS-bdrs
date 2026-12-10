"""Modul add-on SIMRS BDRS: tampilan, ilustrasi, dan fitur tambahan.

Add-on dipasang dari `simrs.py` lewat `addons.install()` yang membungkus dua fungsi:
1. `bdrs_ui.inject_css`: CSS bawaan dipasang, lalu CSS add-on ditambahkan.
2. `streamlit.navigation`: halaman add-on ditambahkan ke menu sesuai role.
"""
from __future__ import annotations

import sys
from typing import Any

import streamlit as st

import bdrs_ui as U

_ORIGINAL: dict[str, Any] = {}


def _patched_inject_css() -> None:
    _ORIGINAL["inject_css"]()
    from addons import style  # impor di sini agar add-on hanya dimuat saat dipakai
    style.inject()


def _patched_navigation(pages: Any, *args: Any, **kwargs: Any):
    """Menambahkan halaman add-on ke menu yang dibangun simrs.build_navigation()."""
    user = st.session_state.get("user")
    if isinstance(pages, dict) and user and not user.get("must_change_password"):
        caller = sys._getframe(1)
        wrap = caller.f_globals.get("wrap")  # pembungkus halaman milik simrs.py (header + CSS)
        me = caller.f_locals.get("me") or user
        from addons.pages import add_to_sections
        add_to_sections(pages, me, wrap)
    return _ORIGINAL["navigation"](pages, *args, **kwargs)


def install() -> None:
    """Memasang kait. Aman dipanggil berulang kali (setiap rerun Streamlit)."""
    if _ORIGINAL:
        return
    _ORIGINAL["inject_css"] = U.inject_css
    _ORIGINAL["navigation"] = st.navigation
    U.inject_css = _patched_inject_css
    st.navigation = _patched_navigation


def uninstall() -> None:
    """Melepas kait dan mengembalikan fungsi asli (dipakai oleh pengujian)."""
    if not _ORIGINAL:
        return
    U.inject_css = _ORIGINAL.pop("inject_css")
    st.navigation = _ORIGINAL.pop("navigation")


def is_installed() -> bool:
    return bool(_ORIGINAL)
