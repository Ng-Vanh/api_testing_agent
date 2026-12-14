"""Small, exact search for isolated numeric bounds in the offline generator."""

import math
from fractions import Fraction


class NoWitness(ValueError):
    """A supported necessary condition rules out every witness."""


class UnsupportedConstraint(ValueError):
    """A schema or request shape is outside the generator's supported domain."""


def numeric_outside(schema, keyword):
    """Offer the nearest lattice point or finite-domain candidates to the validator.

    A field-only impossibility is sufficient to rule out the corresponding request.
    The whole request must still be checked before accepting a candidate.
    """
    kind = schema.get("type")
    if kind not in ("integer", "number") or keyword not in ("minimum", "maximum"):
        return ()
    edge = Fraction(str(schema[keyword]))
    above = keyword == "maximum"
    finite = [schema["const"]] if "const" in schema else schema.get("enum")
    if finite is not None:
        candidates = [
            value
            for value in finite
            if type(value) in (int, float)
            and ((Fraction(str(value)) > edge) if above else (Fraction(str(value)) < edge))
        ]
        if not candidates:
            raise NoWitness(f"No value in the field's enum/const can violate {keyword}")
        return tuple(sorted(candidates, key=lambda value: abs(Fraction(str(value)) - edge)))

    opposite = "minimum" if above else "maximum"
    other = Fraction(str(schema[opposite])) if opposite in schema else None
    multiple = schema.get("multipleOf")
    lattice = kind == "integer" or multiple is not None
    step = Fraction(str(multiple)) if multiple is not None else Fraction(1, 100)
    if kind == "integer":
        step = Fraction(step.numerator) if multiple is not None else Fraction(1)
    bound = max(edge, other) if above and other is not None else edge
    if not above and other is not None:
        bound = min(edge, other)
    first = math.floor(bound / step) + 1 if above else math.ceil(bound / step) - 1
    direction = 1 if above else -1
    # Other constraints (including exclusive bounds) are handled by the validator.
    # Exhausting this list never proves infeasibility.
    return tuple(
        int(value) if kind == "integer" else float(value)
        for i in range(8 if lattice else 4)
        for value in [step * (first + direction * i)]
    )
