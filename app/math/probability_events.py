"""Questions over the four disjoint regions of two events."""

import re
from dataclasses import dataclass

REGIONS = ("A", "AB", "B", "")
REGION_NAMES = ("только A", "пересечение A и B", "только B", "вне обоих кругов")


@dataclass(frozen=True, slots=True)
class EventQuestion:
    latex: str
    words: str
    mask: int

    @property
    def regions(self) -> tuple[int, ...]:
        return tuple(i for i in range(len(REGIONS)) if self.mask & (1 << i))

    @property
    def condition(self) -> str:
        symbolic = rf"\({self.latex}\)" if self.latex else ""
        verbal = f"«{self.words}»" if self.words != self.latex else ""
        return f"Найдите вероятность события {' '.join(filter(None, (symbolic, verbal)))}."


A = EventQuestion("A", "A", 0b0011)
B = EventQuestion("B", "B", 0b0110)
NOT_A = EventQuestion(r"\overline{A}", "не A", 0b1100)
NOT_B = EventQuestion(r"\overline{B}", "не B", 0b1001)
UNION = EventQuestion(r"A \cup B", "A или B", 0b0111)
INTERSECTION = EventQuestion(r"A \cap B", "A и B", 0b0010)
ONLY_A = EventQuestion(r"A \cap \overline{B}", "A и не B", 0b0001)
ONLY_B = EventQuestion(r"\overline{A} \cap B", "не A и B", 0b0100)
A_OR_NOT_B = EventQuestion(r"A \cup \overline{B}", "A или не B", 0b1011)
NOT_A_OR_B = EventQuestion(r"\overline{A} \cup B", "не A или B", 0b1110)
NEITHER = EventQuestion(r"\overline{A \cup B}", "ни A, ни B", 0b1000)
NOT_BOTH = EventQuestion(r"\overline{A \cap B}", "A и B не происходят одновременно", 0b1101)
EXACTLY_ONE = EventQuestion("", "произошло ровно одно из событий A и B", 0b0101)

DIAGRAM_QUESTIONS = (
    A,
    B,
    NOT_A,
    NOT_B,
    UNION,
    INTERSECTION,
    ONLY_A,
    ONLY_B,
    A_OR_NOT_B,
    NOT_A_OR_B,
    NEITHER,
    NOT_BOTH,
    EXACTLY_ONE,
)
TREE_QUESTIONS = (B, NOT_B)


def rendered_event_matches(condition: str, a: bool, b: bool) -> bool:
    """Evaluate the printed formula and words independently for one outcome."""

    match = re.search(
        r"Найдите вероятность события (?:\\\((.*?)\\\))?(?: ?«([^»]+)»)?\.$", condition,
    )
    if not match:
        raise ValueError("Missing displayed event")
    latex, words = match.groups()
    if words is None and latex in ("A", "B"):
        words = latex
    verbal = {
        "A": a,
        "B": b,
        "не A": not a,
        "не B": not b,
        "A или B": a or b,
        "A и B": a and b,
        "A и не B": a and not b,
        "не A и B": not a and b,
        "A или не B": a or not b,
        "не A или B": not a or b,
        "ни A, ни B": not (a or b),
        "A и B не происходят одновременно": not (a and b),
        "произошло ровно одно из событий A и B": a != b,
    }[words]

    def evaluate(expression: str) -> bool:
        # Split only at the root, so a bar over a group negates the entire group.
        depth = 0
        for index, char in enumerate(expression):
            depth += (char == "{") - (char == "}")
            if depth == 0 and expression.startswith(r" \cup ", index):
                left = evaluate(expression[:index])
                right = evaluate(expression[index + 6 :])
                return left or right
            if depth == 0 and expression.startswith(r" \cap ", index):
                left = evaluate(expression[:index])
                right = evaluate(expression[index + 6 :])
                return left and right
        if expression.startswith(r"\overline{") and expression.endswith("}"):
            return not evaluate(expression[len(r"\overline{") : -1])
        return {"A": a, "B": b}[expression]

    if latex is None and words != "произошло ровно одно из событий A и B":
        raise ValueError("Missing symbolic event")
    if latex is not None and evaluate(latex) != verbal:
        raise ValueError("Displayed symbolic and verbal events disagree")
    return verbal
