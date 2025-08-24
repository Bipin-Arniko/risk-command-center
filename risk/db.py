"""Database operations for Risk Command Center."""

import os
from typing import Optional, Dict, Any
import pandas as pd
import duckdb
from pathlib import Path


class RiskDatabase:
    """DuckDB database manager for risk analytics."""
    
    def __init__(self, db_path: str = "risk.db"):
        self.db_path = db_path
        self.conn = None
        self._init_connection()
    
    def _init_connection(self) -> None:
        """Initialize database connection."""
        try:
            self.conn = duckdb.connect(self.db_path)
            self._create_tables()
        except Exception as e:
            raise RuntimeError(f"Failed to initialize database: {e}")
    
    def _create_tables(self) -> None:
        """Create database tables if they don't exist."""
        create_tables_sql = """
        CREATE TABLE IF NOT EXISTS prices (
            date DATE,
            ticker VARCHAR,
            open DOUBLE,
            high DOUBLE,
            low DOUBLE,
            close DOUBLE,
            adj_close DOUBLE,
            volume BIGINT,
            PRIMARY KEY (date, ticker)
        );
        
        CREATE TABLE IF NOT EXISTS positions (
            ticker VARCHAR PRIMARY KEY,
            weight DOUBLE,
            shares INTEGER
        );
        
        CREATE TABLE IF NOT EXISTS returns (
            date DATE,
            ticker VARCHAR,
            ret DOUBLE,
            PRIMARY KEY (date, ticker)
        );
        
        CREATE TABLE IF NOT EXISTS ticker_info (
            ticker VARCHAR PRIMARY KEY,
            sector VARCHAR,
            market_cap DOUBLE,
            country VARCHAR
        );
        """
        
        try:
            self.conn.execute(create_tables_sql)
        except Exception as e:
            raise RuntimeError(f"Failed to create tables: {e}")
    
    def upsert_prices(self, df: pd.DataFrame) -> None:
        """Insert or update price data."""
        if df.empty:
            return
        
        # Ensure required columns exist
        required_cols = ['date', 'ticker', 'open', 'high', 'low', 'close', 'adj_close', 'volume']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
        
        # Convert date column to proper format
        df['date'] = pd.to_datetime(df['date']).dt.date
        
        # Upsert data
        self.conn.execute("DELETE FROM prices WHERE date = ? AND ticker = ?", 
                         [df['date'].iloc[0], df['ticker'].iloc[0]])
        self.conn.execute("INSERT INTO prices SELECT * FROM df")
    
    def upsert_positions(self, df: pd.DataFrame) -> None:
        """Insert or update position data."""
        if df.empty:
            return
        
        required_cols = ['ticker', 'weight', 'shares']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
        
        # Upsert data
        for _, row in df.iterrows():
            self.conn.execute("""
                INSERT OR REPLACE INTO positions (ticker, weight, shares) 
                VALUES (?, ?, ?)
            """, [row['ticker'], row['weight'], row['shares']])
    
    def upsert_returns(self, df: pd.DataFrame) -> None:
        """Insert or update return data."""
        if df.empty:
            return
        
        required_cols = ['date', 'ticker', 'ret']
        missing_cols = [col for col in required_cols if col not in df.columns]
        if missing_cols:
            raise ValueError(f"Missing required columns: {missing_cols}")
        
        # Convert date column to proper format
        df['date'] = pd.to_datetime(df['date']).dt.date
        
        # Upsert data
        for _, row in df.iterrows():
            self.conn.execute("""
                INSERT OR REPLACE INTO returns (date, ticker, ret) 
                VALUES (?, ?, ?)
            """, [row['date'], row['ticker'], row['ret']])
    
    def query_df(self, sql: str) -> pd.DataFrame:
        """Execute SQL query and return DataFrame."""
        try:
            return self.conn.execute(sql).df()
        except Exception as e:
            raise RuntimeError(f"Query failed: {e}")
    
    def close(self) -> None:
        """Close database connection."""
        if self.conn:
            self.conn.close()


# Global database instance
_db_instance: Optional[RiskDatabase] = None


def init_db(db_path: str = "risk.db") -> RiskDatabase:
    """Initialize database connection."""
    global _db_instance
    if _db_instance is None:
        _db_instance = RiskDatabase(db_path)
    return _db_instance


def get_db() -> RiskDatabase:
    """Get database instance."""
    if _db_instance is None:
        raise RuntimeError("Database not initialized. Call init_db() first.")
    return _db_instance


def upsert_prices(df: pd.DataFrame) -> None:
    """Insert or update price data."""
    get_db().upsert_prices(df)


def upsert_positions(df: pd.DataFrame) -> None:
    """Insert or update position data."""
    get_db().upsert_positions(df)


def upsert_returns(df: pd.DataFrame) -> None:
    """Insert or update return data."""
    get_db().upsert_returns(df)


def query_df(sql: str) -> pd.DataFrame:
    """Execute SQL query and return DataFrame."""
    return get_db().query_df(sql)


# Predefined SQL queries
PORTFOLIO_RET = """
SELECT 
    r.date,
    SUM(p.weight * r.ret) as portfolio_return,
    SUM(p.weight * r.ret * 100) as portfolio_return_pct
FROM returns r
JOIN positions p ON r.ticker = p.ticker
GROUP BY r.date
ORDER BY r.date
"""

TOP_CONTRIB = """
SELECT 
    p.ticker,
    SUM(p.weight * r.ret) as total_contribution,
    AVG(p.weight * r.ret) as avg_contribution,
    COUNT(*) as days
FROM returns r
JOIN positions p ON r.ticker = p.ticker
WHERE r.date BETWEEN ? AND ?
GROUP BY p.ticker
ORDER BY total_contribution DESC
"""

EXPOSURE = """
SELECT 
    p.ticker,
    p.weight,
    p.shares,
    COALESCE(t.sector, 'Unknown') as sector,
    COALESCE(t.market_cap, 0) as market_cap
FROM positions p
LEFT JOIN ticker_info t ON p.ticker = t.ticker
ORDER BY p.weight DESC
"""

DAILY_RETURNS = """
SELECT 
    r.date,
    r.ticker,
    r.ret,
    p.weight,
    p.weight * r.ret as weighted_return
FROM returns r
JOIN positions p ON r.ticker = p.ticker
ORDER BY r.date, p.weight DESC
"""

ROLLING_VOLATILITY = """
SELECT 
    date,
    ticker,
    AVG(ret) OVER (
        PARTITION BY ticker 
        ORDER BY date 
        ROWS BETWEEN 21 PRECEDING AND CURRENT ROW
    ) as rolling_mean,
    STDDEV(ret) OVER (
        PARTITION BY ticker 
        ORDER BY date 
        ROWS BETWEEN 21 PRECEDING AND CURRENT ROW
    ) * SQRT(252) as rolling_vol_annualized
FROM returns
WHERE date >= DATE_SUB(CURRENT_DATE, INTERVAL 100 DAY)
ORDER BY date, ticker
"""
