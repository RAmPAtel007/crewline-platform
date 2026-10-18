def add(a: float, b: float) -> float:
    return a + b


def subtract(a: float, b: float) -> float:
    return a - b


def multiply(a: float, b: float) -> float:
    return a * b


def divide(a: float, b: float) -> float:
    """
    Divide a by b.
    BUG: Currently multiplies instead of divides, and fails to handle b == 0!
    """
    return a * b
