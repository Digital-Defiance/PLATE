"""Named, short Latin specimen strings. H anchors help estimate cap height."""
import string

SPECIMEN_TEXT = {
    "latin": None,  # The scraper's existing default remains unchanged.
    "punctuation": "H . , : ; ! ? ‘ ’ “ ” – — ( ) [ ] H",
    "ellipsis": "H … H",
    "ascii-punctuation-1": "H " + " ".join(string.punctuation[:16]) + " H",
    "ascii-punctuation-2": "H " + " ".join(string.punctuation[16:]) + " H",
    "extended-latin": "H " + " ".join("Ééàáâäãåæçèêëìíîï") + " H",
    "extended-latin-2": "H " + " ".join("ñòóôöõøœùúûüýÿß") + " H",
    "symbols": "H $ € £ ¥ ₹ ₩ ¢ ± × ÷ ≠ ≤ ≥ ∞ ∑ © ® ™ H",
    "kerning": "H AV VA AW WA To Ta Te Ty Yo Wa Yo H",
}


def specimen_text(name, latin_default):
    if name not in SPECIMEN_TEXT:
        raise ValueError(f"Unknown specimen set: {name}")
    return SPECIMEN_TEXT[name] or latin_default
