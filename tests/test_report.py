"""Tests for reporting functionality."""

import pytest
import pandas as pd
import tempfile
import os
from pathlib import Path

from reporting.report import RiskReportGenerator


def test_report_generator_initialization():
    """Test RiskReportGenerator initialization."""
    with tempfile.TemporaryDirectory() as temp_dir:
        generator = RiskReportGenerator(temp_dir)
        assert generator.output_dir == Path(temp_dir)
        assert generator.output_dir.exists()


def test_create_csv_snapshot():
    """Test CSV snapshot creation."""
    with tempfile.TemporaryDirectory() as temp_dir:
        generator = RiskReportGenerator(temp_dir)
        
        # Sample data
        positions = pd.DataFrame({
            'ticker': ['A', 'B'],
            'weight': [0.6, 0.4]
        })
        
        kpis = {'volatility': 0.15, 'sharpe_ratio': 1.2}
        var_results = {'historical': {'var_95': -0.02, 'es_95': -0.025}}
        stress_results = {}
        
        csv_path = Path(temp_dir) / "test_snapshot.csv"
        generator._create_csv_snapshot(
            csv_path, positions, kpis, var_results, stress_results
        )
        
        assert csv_path.exists()
        assert csv_path.stat().st_size > 0


def test_report_generation_smoke():
    """Smoke test for report generation."""
    with tempfile.TemporaryDirectory() as temp_dir:
        generator = RiskReportGenerator(temp_dir)
        
        # Sample data
        positions = pd.DataFrame({
            'ticker': ['A', 'B'],
            'weight': [0.6, 0.4]
        })
        
        tickers = ['A', 'B']
        start_date = "2020-01-01"
        end_date = "2020-12-31"
        
        try:
            # This might fail due to missing data, but should not crash
            pdf_path = generator.generate_risk_memo(
                positions, tickers, start_date, end_date
            )
            # If successful, check file exists
            if pdf_path:
                assert Path(pdf_path).exists()
        except Exception as e:
            # Expected to fail in test environment, but should fail gracefully
            assert "No price data" in str(e) or "Failed to download" in str(e)


if __name__ == "__main__":
    pytest.main([__file__])
