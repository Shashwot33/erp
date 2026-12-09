import re
from string import Formatter
from unicodedata import normalize

from django.core.exceptions import ValidationError
from django.utils.translation import gettext as _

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


def address_part(value: str, fallback: str, *, transliterate: bool = True) -> str:
    text = normalize("NFKD", value.casefold())
    rendered = []
    for index, char in enumerate(text):
        following = text[index + 1 : index + 2]
        if not transliterate and not char.isascii():
            continue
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


def mailbox_alias(pattern: str, *, first: str, last: str, student_id_suffix: str) -> str:
    values = {"first": first, "last": last, "student_id_suffix": student_id_suffix}
    try:
        if len(pattern) > 80:
            raise ValueError
        for literal, field, spec, conversion in Formatter().parse(pattern):
            if not re.fullmatch(r"[a-z0-9.]*", literal):
                raise ValueError
            if field is not None and (field not in values or spec or conversion):
                raise ValueError
        alias = pattern.format(**values)
        if len(alias) > 54 or not re.fullmatch(r"[a-z0-9]+(\.[a-z0-9]+)*", alias):
            raise ValueError
    except ValueError as exc:
        raise ValidationError(_("Enter a valid school mailbox name pattern.")) from exc
    return alias
