"""Calculator module with an intentional bug for testing."""


def divide(a: float, b: float) -> float:
    """Divide two numbers.
    
    BUG: This function will raise ZeroDivisionError when b is 0.
    The fix should handle this case gracefully.
    """
    return a / b


def calculate_average(numbers: list) -> float:
    """Calculate the average of a list of numbers.
    
    BUG: This function will raise ZeroDivisionError when the list is empty.
    The fix should return 0 for empty lists.
    """
    total = sum(numbers)
    count = len(numbers)
    return total / count


def multiply(a: float, b: float) -> float:
    """Multiply two numbers."""
    return a * b


def add(a: float, b: float) -> float:
    """Add two numbers."""
    return a + b
