import pytest
from app import add, multiply, subtract


def test_add():
    """Test addition function."""
    assert add(2, 3) == 5, "2 + 3 should equal 5"
    assert add(0, 0) == 0, "0 + 0 should equal 0"
    assert add(-1, 1) == 0, "-1 + 1 should equal 0"
    assert add(100, 200) == 300, "100 + 200 should equal 300"


def test_multiply():
    """Test multiplication function."""
    assert multiply(2, 3) == 6
    assert multiply(0, 5) == 0
    assert multiply(-2, 3) == -6


def test_subtract():
    """Test subtraction function."""
    assert subtract(5, 2) == 3
    assert subtract(0, 0) == 0
    assert subtract(10, 15) == -5


def test_edge_cases():
    """Test edge cases."""
    # Large numbers
    assert add(1000000, 2000000) == 3000000
    
    # Negative numbers
    assert add(-5, -3) == -8
    assert multiply(-4, -3) == 12
