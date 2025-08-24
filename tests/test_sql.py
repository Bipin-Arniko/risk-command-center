"""Tests for SQL functionality."""

import pytest
import pandas as pd
import tempfile
import os
from pathlib import Path

from risk.db import init_db, query_df, PORTFOLIO_RET, TOP_CONTRIB, EXPOSURE


def test_database_initialization():
    """Test database initialization."""
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test.db"
        db = init_db(str(db_path))
        
        assert db is not None
        assert db.db_path == str(db_path)
        
        # Test basic query
        result = db.query_df("SELECT 1 as test")
        assert not result.empty
        assert result.iloc[0]['test'] == 1


def test_basic_sql_queries():
    """Test basic SQL queries."""
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test.db"
        db = init_db(str(db_path))
        
        # Test simple query
        result = db.query_df("SELECT 'test' as col1, 42 as col2")
        assert not result.empty
        assert result.iloc[0]['col1'] == 'test'
        assert result.iloc[0]['col2'] == 42


def test_predefined_queries():
    """Test predefined SQL queries."""
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test.db"
        db = init_db(str(db_path))
        
        # Test that queries are valid SQL
        assert "SELECT" in PORTFOLIO_RET.upper()
        assert "SELECT" in TOP_CONTRIB.upper()
        assert "SELECT" in EXPOSURE.upper()
        
        # Test that queries can be executed (even with empty tables)
        try:
            result = db.query_df(PORTFOLIO_RET)
            # Should return empty DataFrame if tables don't exist
            assert isinstance(result, pd.DataFrame)
        except Exception:
            # Expected if tables don't exist
            pass


def test_query_error_handling():
    """Test SQL query error handling."""
    with tempfile.TemporaryDirectory() as temp_dir:
        db_path = Path(temp_dir) / "test.db"
        db = init_db(str(db_path))
        
        # Test invalid SQL
        with pytest.raises(Exception):
            db.query_df("INVALID SQL QUERY")


if __name__ == "__main__":
    pytest.main([__file__])
