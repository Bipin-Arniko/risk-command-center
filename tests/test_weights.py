"""Tests for weight validation."""

import pytest
import pandas as pd
import numpy as np
from risk.utils import validate_weights


def test_weights_sum_to_one():
    """Test that weights summing to 1.0 are valid."""
    positions = pd.DataFrame({
        'ticker': ['A', 'B', 'C'],
        'weight': [0.5, 0.3, 0.2]
    })
    
    is_valid, message = validate_weights(positions)
    assert is_valid, f"Weights should be valid: {message}"


def test_weights_not_sum_to_one():
    """Test that weights not summing to 1.0 are invalid."""
    positions = pd.DataFrame({
        'ticker': ['A', 'B', 'C'],
        'weight': [0.5, 0.3, 0.1]  # Sum = 0.9
    })
    
    is_valid, message = validate_weights(positions)
    assert not is_valid, "Weights should be invalid when not summing to 1.0"


def test_weights_within_tolerance():
    """Test weights within tolerance are valid."""
    positions = pd.DataFrame({
        'ticker': ['A', 'B', 'C'],
        'weight': [0.5, 0.3, 0.200001]  # Sum = 1.000001
    })
    
    is_valid, message = validate_weights(positions, tolerance=1e-5)
    assert is_valid, f"Weights should be valid within tolerance: {message}"


def test_weights_outside_tolerance():
    """Test weights outside tolerance are invalid."""
    positions = pd.DataFrame({
        'ticker': ['A', 'B', 'C'],
        'weight': [0.5, 0.3, 0.21]  # Sum = 1.01
    })
    
    is_valid, message = validate_weights(positions, tolerance=1e-6)
    assert not is_valid, "Weights should be invalid when outside tolerance"


def test_weights_edge_cases():
    """Test edge cases for weight validation."""
    # Single position with weight 1.0
    single_position = pd.DataFrame({
        'ticker': ['A'],
        'weight': [1.0]
    })
    
    is_valid, message = validate_weights(single_position)
    assert is_valid, f"Single position should be valid: {message}"
    
    # Empty positions
    empty_positions = pd.DataFrame(columns=['ticker', 'weight'])
    is_valid, message = validate_weights(empty_positions)
    assert not is_valid, "Empty positions should be invalid"


def test_weights_negative_values():
    """Test that negative weights are handled."""
    positions = pd.DataFrame({
        'ticker': ['A', 'B', 'C'],
        'weight': [0.5, -0.1, 0.6]  # Sum = 1.0 but negative weight
    })
    
    # This should still pass weight sum validation
    is_valid, message = validate_weights(positions)
    assert is_valid, f"Weight sum should be valid: {message}"


if __name__ == "__main__":
    pytest.main([__file__])
