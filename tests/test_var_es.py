"""Tests for VaR and ES calculations."""

import pytest
import pandas as pd
import numpy as np
from risk.core import calculate_var_es


def test_var_es_basic():
    """Test basic VaR and ES calculations."""
    # Create sample returns
    returns = pd.Series([0.01, -0.02, 0.015, -0.01, 0.005, -0.03, 0.02, -0.015])
    
    results = calculate_var_es(returns, confidence_levels=[0.95, 0.99])
    
    # Check that all methods are present
    assert 'historical' in results
    assert 'parametric' in results
    
    # Check that ES >= VaR for same confidence level
    for method in results:
        for cl in [0.95, 0.99]:
            var_key = f'var_{int(cl*100)}'
            es_key = f'es_{int(cl*100)}'
            
            if var_key in results[method] and es_key in results[method]:
                var = results[method][var_key]
                es = results[method][es_key]
                assert abs(es) >= abs(var), f"ES should be >= VaR for {method} at {cl}"


def test_var_es_confidence_levels():
    """Test that VaR at 99% >= VaR at 95%."""
    returns = pd.Series(np.random.normal(0, 0.02, 1000))
    
    results = calculate_var_es(returns, confidence_levels=[0.95, 0.99])
    
    for method in results:
        var_95 = results[method]['var_95']
        var_99 = results[method]['var_99']
        
        assert abs(var_99) >= abs(var_95), f"99% VaR should be >= 95% VaR for {method}"


def test_var_es_methods():
    """Test different VaR calculation methods."""
    returns = pd.Series(np.random.normal(0, 0.02, 1000))
    
    results = calculate_var_es(returns, methods=['historical', 'parametric', 'student_t'])
    
    # Check that all methods return results
    assert 'historical' in results
    assert 'parametric' in results
    assert 'student_t' in results
    
    # Check that results are reasonable
    for method, method_results in results.items():
        for metric, value in method_results.items():
            assert isinstance(value, (int, float)), f"Value should be numeric for {method}.{metric}"
            assert not np.isnan(value), f"Value should not be NaN for {method}.{metric}"


def test_var_es_edge_cases():
    """Test edge cases for VaR calculations."""
    # Test with single value
    single_return = pd.Series([0.01])
    results = calculate_var_es(single_return)
    
    # Test with all zeros
    zero_returns = pd.Series([0.0] * 100)
    results = calculate_var_es(zero_returns)
    
    # Test with all negative values
    negative_returns = pd.Series([-0.01] * 100)
    results = calculate_var_es(negative_returns)
    
    # All should complete without error
    assert True


if __name__ == "__main__":
    pytest.main([__file__])
