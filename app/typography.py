"""Local typefaces and validated home display controls."""
from runtime import BASE

from settings import BASE, load_settings
from runtime import font_uri

from type_defaults import FONTS, DEFAULT, RANGES

def validate(values):
    if not isinstance(values, dict) or values.keys() != DEFAULT.keys():
        raise ValueError("Check the typography fields.")
    for key, value in values.items():
        if key in ("heading", "body", "calendar"):
            valid = isinstance(value, str) and value in FONTS
        elif key.endswith("_weight"):
            valid = type(value) is int and value in range(400, 801, 100)
        else:
            low, high = RANGES[key]
            valid = type(value) is int and low <= value <= high
        if not valid:
            raise ValueError("Invalid value for " + key.replace("_", " "))
    return values


def preferences():
    try:
        return validate(load_settings().get("typography", DEFAULT))
    except ValueError:
        return DEFAULT


def render_style():
    style = preferences()
    fonts = {style[k]: font_uri(style[k])
             for k in ("heading", "body", "calendar")}
    return dict(**style, fonts=fonts)
