"""Optional FontID sampler extension. Installed only in a temporary training copy."""


def install(namespace, rate):
    """Mix available supplemental glyphs into the existing Latin text generator."""
    if not 0 <= rate <= 1:
        raise ValueError("rate must be between zero and one")
    original = namespace["random_text"]
    latin = set(namespace["UPPER"] + namespace["LOWER"] + namespace["DIGITS"])

    def random_text(rng, available):
        text = original(rng, available)
        extra = sorted(c for c in available - latin if len(c) == 1 and not c.isspace())
        if not text or not extra or rng.random() >= rate:
            return text
        chars = list(text)
        count = int(rng.integers(1, min(3, len(chars)) + 1))
        for position in rng.choice(len(chars), count, replace=False):
            chars[int(position)] = str(rng.choice(extra))
        return "".join(chars)

    namespace["random_text"] = random_text
