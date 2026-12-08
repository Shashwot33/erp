from __future__ import annotations

from dataclasses import dataclass

DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")
NEPALI_UNDER_100 = (
    "शून्य एक दुई तीन चार पाँच छ सात आठ नौ दस एघार बाह्र तेह्र चौध पन्ध्र सोह्र सत्र अठार उन्नाइस "
    "बीस एक्काइस बाइस तेइस चौबीस पच्चीस छब्बीस सत्ताइस अठ्ठाइस उनन्तीस तीस एकतीस बत्तीस तेत्तीस "
    "चौँतीस पैँतीस छत्तीस सैँतीस अठतीस उनन्चालीस चालीस एकचालीस बयालीस त्रिचालीस चवालीस पैँतालीस "
    "छयालीस सतचालीस अठचालीस उनन्चास पचास एकाउन्न बाउन्न त्रिपन्न चौवन्न पचपन्न छपन्न सन्ताउन्न "
    "अन्ठाउन्न उनन्साठी साठी एकसट्ठी बयसट्ठी त्रिसट्ठी चौँसट्ठी पैँसट्ठी छयसट्ठी सतसट्ठी अठसट्ठी "
    "उनन्सत्तरी सत्तरी एकहत्तर बहत्तर त्रिहत्तर चौहत्तर पचहत्तर छयहत्तर सतहत्तर अठहत्तर उनासी असी "
    "एकासी बयासी त्रियासी चौरासी पचासी छयासी सतासी अठासी उनान्नब्बे नब्बे एकानब्बे बयानब्बे "
    "त्रियानब्बे चौरानब्बे पन्चानब्बे छयानब्बे सन्तानब्बे अन्ठानब्बे उनान्सय"
).split()
ENGLISH_UNDER_20 = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen"
).split()
ENGLISH_TENS = (
    "",
    "",
    "twenty",
    "thirty",
    "forty",
    "fifty",
    "sixty",
    "seventy",
    "eighty",
    "ninety",
)
SCALES = (
    (10**17, "shankh", "शङ्ख"),
    (10**15, "padma", "पद्म"),
    (10**13, "neel", "नील"),
    (10**11, "kharab", "खर्ब"),
    (10**9, "arab", "अर्ब"),
    (10**7, "crore", "करोड"),
    (10**5, "lakh", "लाख"),
    (10**3, "thousand", "हजार"),
    (100, "hundred", "सय"),
)


def nepali_digits(value: str | int) -> str:
    return str(value).translate(DIGITS)


def number_to_words(value: int, *, nepali: bool = False) -> str:
    if type(value) is not int:
        raise TypeError("An integer is required.")
    if value < 0:
        prefix = "ऋणात्मक" if nepali else "minus"
        return f"{prefix} {number_to_words(-value, nepali=nepali)}"
    if value < 100:
        if nepali:
            return NEPALI_UNDER_100[value]
        if value < 20:
            return ENGLISH_UNDER_20[value]
        tens, unit = divmod(value, 10)
        return ENGLISH_TENS[tens] + (f"-{ENGLISH_UNDER_20[unit]}" if unit else "")
    for scale, english, ne in SCALES:
        if value >= scale:
            leading, remaining = divmod(value, scale)
            words = f"{number_to_words(leading, nepali=nepali)} {ne if nepali else english}"
            return f"{words} {number_to_words(remaining, nepali=nepali)}" if remaining else words
    raise AssertionError("Number scale missing")


@dataclass(frozen=True)
class Money:
    paisa: int

    def __post_init__(self) -> None:
        if type(self.paisa) is not int:
            raise TypeError("Money must be stored as integer paisa.")
        if not -(2**63) <= self.paisa < 2**63:
            raise OverflowError("Amount exceeds bigint storage.")

    def __add__(self, other: Money) -> Money:
        return Money(self.paisa + other.paisa)

    def __sub__(self, other: Money) -> Money:
        return Money(self.paisa - other.paisa)

    def format(self, *, nepali: bool = False) -> str:
        rupees, paisa = divmod(abs(self.paisa), 100)
        leading, last = divmod(rupees, 1000)
        groups = [f"{last:03d}" if leading else str(last)]
        while leading:
            leading, group = divmod(leading, 100)
            groups.append(f"{group:02d}" if leading else str(group))
        sign = "-" if self.paisa < 0 else ""
        value = f"{sign}{','.join(reversed(groups))}.{paisa:02d}"
        return f"रु {nepali_digits(value)}" if nepali else f"NPR {value}"
