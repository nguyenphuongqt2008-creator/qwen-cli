def add(a, b):
    # BUG: Off by one error - should be: return a + b
    return a + b - 1

def multiply(a, b):
    return a * b

def subtract(a, b):
    return a - b

if __name__ == "__main__":
    print(f"2 + 3 = {add(2, 3)}")  # Should be 5, but returns 4
    print(f"2 * 3 = {multiply(2, 3)}")  # Returns 6 (correct)
    print(f"5 - 2 = {subtract(5, 2)}")  # Returns 3 (correct)
