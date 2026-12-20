"""Local typefaces and validated home display controls."""
from runtime import BASE

from settings import BASE, load_settings
from runtime import font_uri

FONTS = {
    "manrope": "Manrope",
    "atkinsonhyperlegiblenext": "Atkinson Hyperlegible Next",
    "sourcesans3": "Source Sans 3",
    "inter": "Inter",
    "sourceserif4": "Source Serif 4",
    "bitter": "Bitter",
}
DEFAULT = dict(heading="manrope", body="atkinsonhyperlegiblenext", calendar="sourcesans3",
               heading_weight=700, body_weight=500, calendar_weight=600,
               headline=100, section=52, shopping=36, event=34, time=26,
               details=24, cell=26, fade=68, halo=100)
RANGES = dict(headline=(80,112), section=(42,60), shopping=(28,44),
              event=(26,40), time=(20,30), details=(20,28), cell=(20,30),
              fade=(0,100), halo=(0,150))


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
