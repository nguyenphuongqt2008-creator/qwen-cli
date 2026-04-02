"""Tests for calculator module."""

import pytest
from calculator import divide, calculate_average, multiply, add


class TestDivide:
    def test_divide_normal(self):
        """Test normal division."""
        assert divide(10, 2) == 5.0
        assert divide(7, 2) == 3.5

    def test_divide_by_zero(self):
        """Test division by zero - THIS TEST WILL FAIL with current implementation."""
        # This should not raise an exception
        result = divide(10, 0)
        assert result == 0.0  # Expected behavior: return 0 when dividing by zero


class TestCalculateAverage:
    def test_average_normal(self):
        """Test average of normal list."""
        assert calculate_average([1, 2, 3, 4]) == 2.5
        assert calculate_average([10, 20]) == 15.0

    def test_average_empty_list(self):
        """Test average of empty list - THIS TEST WILL FAIL with current implementation."""
        # This should not raise an exception
        result = calculate_average([])
        assert result == 0.0  # Expected behavior: return 0 for empty list


class TestMultiply:
    def test_multiply_normal(self):
        """Test normal multiplication."""
        assert multiply(3, 4) == 12
        assert multiply(-2, 5) == -10


class TestAdd:
    def test_add_normal(self):
        """Test normal addition."""
        assert add(5, 3) == 8
        assert add(-1, 1) == 0
