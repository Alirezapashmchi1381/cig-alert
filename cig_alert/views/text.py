"""Display-only text helpers for the view layer."""

# Left-to-right embedding markers so a right-to-left word like "نسخم"
# renders left-to-right at display sites.
_LRE = "‪"
_PDF = "‬"


def _display_text(raw: str) -> str:
    """Return a display-only LTR-embedded copy of ``raw``.

    Only for rendering (buttons, overlay label, log). The underlying value is
    unchanged, so wire format, PRESETS comparison, and the ``_on_alert`` gate
    all keep the bare text.
    """
    return f"{_LRE}{raw if raw else ''}{_PDF}"


def _bare_text(displayed: str) -> str:
    """Return the bare text underlying a ``_display_text``-wrapped string.

    Inverse of ``_display_text``: strips one leading LRE and one trailing PDF
    marker. The guard keeps a dangling marker from reaching the wire or the
    controller gate if ``displayed`` was not actually wrapped. ``str.strip()``
    cannot do this -- U+202A/U+202C are format controls (category Cf), not
    whitespace, and Python leaves them in place.
    """
    if displayed.startswith(_LRE) and displayed.endswith(_PDF):
        return displayed[len(_LRE):-len(_PDF)]
    return displayed
