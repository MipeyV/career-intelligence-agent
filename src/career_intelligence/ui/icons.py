"""Owned monochrome outline glyphs. Names and geometry never come from user/source text."""

import streamlit as st

PATHS = {
    "search": '<circle cx="10.5" cy="10.5" r="6.5"/><path d="m15.5 15.5 5 5"/>',
    "person": '<circle cx="12" cy="7" r="3"/><path d="M5 21v-3a7 7 0 0 1 14 0v3"/>',
    "compass": '<circle cx="12" cy="12" r="9"/><path d="m16 8-2 6-6 2 2-6Z"/>',
    "message": '<path d="M4 4h16v12H9l-5 4Z"/><path d="M8 8h8M8 12h5"/>',
}


def svg(name, *, dark=False):
    color = "#A4B3C8" if dark else "#52657D"
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" viewBox="0 0 24 24" '
        f'fill="none" stroke="{color}" stroke-width="1.7" stroke-linecap="round" '
        f'stroke-linejoin="round">{PATHS[name]}</svg>'
    )


def heading(label, name, *, small=False):
    icon, title = st.columns([1, 16], vertical_alignment="center")
    with icon:
        st.image(svg(name, dark=st.context.theme.type == "dark"), width=28)
    with title:
        if small:
            st.subheader(label)
        else:
            st.header(label)
