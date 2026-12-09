import re
from unicodedata import normalize

VOWELS = dict(
    zip("अआइईउऊऋएऐओऔ", ("a", "aa", "i", "ii", "u", "uu", "ri", "e", "ai", "o", "au"), strict=True)
)
SIGNS = dict(zip("ािीुूृेैोौ", ("aa", "i", "ii", "u", "uu", "ri", "e", "ai", "o", "au"), strict=True))
CONSONANTS = dict(
    zip(
        "कखगघङचछजझञटठडढणतथदधनपफबभमयरलवशषसह",
        "k kh g gh ng ch chh j jh ny t th d dh n t th d dh n p ph b bh m y r l w sh sh s h".split(),
        strict=True,
    )
)


def address_part(value: str, fallback: str) -> str:
    text = normalize("NFKD", value.casefold())
    rendered = []
    for index, char in enumerate(text):
        following = text[index + 1 : index + 2]
        if char in CONSONANTS:
            rendered.append(CONSONANTS[char])
            if following and following not in SIGNS and following != "्" and not following.isspace():
                rendered.append("a")
        elif char in VOWELS:
            rendered.append(VOWELS[char])
        elif char in SIGNS:
            rendered.append(SIGNS[char])
        elif char in {"ं", "ँ"}:
            rendered.append("n")
        elif char.isascii():
            rendered.append(char)
    return re.sub(r"[^a-z0-9]", "", "".join(rendered))[:22] or fallback
