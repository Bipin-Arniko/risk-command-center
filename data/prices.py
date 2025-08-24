"""Price data management and download utilities."""

import os
import pandas as pd
import numpy as np
import yfinance as yf
from typing import List, Optional, Dict, Tuple
from datetime import datetime, timedelta
import warnings
from pathlib import Path

from risk.db import init_db, upsert_prices


class PriceDataManager:
    """Manages price data downloads and caching."""
    
    def __init__(self, cache_dir: str = "./cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(exist_ok=True)
        self.db = init_db()
    
    def download_prices(
        self,
        tickers: List[str],
        start_date: str,
        end_date: str,
        force_download: bool = False
    ) -> pd.DataFrame:
        """
        Download price data for given tickers and date range.
        
        Args:
            tickers: List of ticker symbols
            start_date: Start date (YYYY-MM-DD)
            end_date: End date (YYYY-MM-DD)
            force_download: Whether to force re-download
        
        Returns:
            DataFrame with price data
        """
        all_prices = []
        
        for ticker in tickers:
            ticker_prices = self._download_ticker_prices(
                ticker, start_date, end_date, force_download
            )
            if ticker_prices is not None and not ticker_prices.empty:
                all_prices.append(ticker_prices)
        
        if not all_prices:
            return pd.DataFrame()
        
        # Combine all ticker data
        combined_prices = pd.concat(all_prices, ignore_index=True)
        
        # Store in database
        try:
            upsert_prices(combined_prices)
        except Exception as e:
            warnings.warn(f"Failed to store prices in database: {e}")
        
        return combined_prices
    
    def _download_ticker_prices(
        self,
        ticker: str,
        start_date: str,
        end_date: str,
        force_download: bool
    ) -> Optional[pd.DataFrame]:
        """Download prices for a single ticker."""
        cache_file = self.cache_dir / f"{ticker.replace('.', '_')}_{start_date}_{end_date}.csv"
        
        # Check cache first
        if not force_download and cache_file.exists():
            try:
                cached_data = pd.read_csv(cache_file)
                cached_data['date'] = pd.to_datetime(cached_data['date'])
                return cached_data
            except Exception as e:
                warnings.warn(f"Failed to read cache for {ticker}: {e}")
        
        # Download from yfinance
        try:
            ticker_obj = yf.Ticker(ticker)
            prices = ticker_obj.history(start=start_date, end=end_date)
            
            if prices.empty:
                warnings.warn(f"No data found for {ticker}")
                return None
            
            # Reset index and rename columns
            prices = prices.reset_index()
            prices.columns = ['date', 'open', 'high', 'low', 'close', 'adj_close', 'volume']
            prices['ticker'] = ticker
            
            # Reorder columns
            prices = prices[['date', 'ticker', 'open', 'high', 'low', 'close', 'adj_close', 'volume']]
            
            # Cache the data
            try:
                prices.to_csv(cache_file, index=False)
            except Exception as e:
                warnings.warn(f"Failed to cache data for {ticker}: {e}")
            
            return prices
            
        except Exception as e:
            warnings.warn(f"Failed to download data for {ticker}: {e}")
            return None
    
    def get_cached_prices(
        self,
        tickers: List[str],
        start_date: str,
        end_date: str
    ) -> pd.DataFrame:
        """Get prices from cache if available."""
        all_prices = []
        
        for ticker in tickers:
            cache_file = self.cache_dir / f"{ticker.replace('.', '_')}_{start_date}_{end_date}.csv"
            
            if cache_file.exists():
                try:
                    cached_data = pd.read_csv(cache_file)
                    cached_data['date'] = pd.to_datetime(cached_data['date'])
                    all_prices.append(cached_data)
                except Exception as e:
                    warnings.warn(f"Failed to read cache for {ticker}: {e}")
        
        if all_prices:
            return pd.concat(all_prices, ignore_index=True)
        else:
            return pd.DataFrame()
    
    def validate_prices(self, prices: pd.DataFrame) -> Tuple[bool, List[str]]:
        """
        Validate price data quality.
        
        Args:
            prices: DataFrame with price data
        
        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        issues = []
        
        if prices.empty:
            issues.append("No price data available")
            return False, issues
        
        # Check for required columns
        required_cols = ['date', 'ticker', 'open', 'high', 'low', 'close', 'adj_close', 'volume']
        missing_cols = [col for col in required_cols if col not in prices.columns]
        if missing_cols:
            issues.append(f"Missing required columns: {missing_cols}")
        
        # Check for missing values
        for col in ['open', 'high', 'low', 'close', 'adj_close']:
            missing_count = prices[col].isnull().sum()
            if missing_count > 0:
                issues.append(f"Missing values in {col}: {missing_count}")
        
        # Check for data quality issues
        for col in ['open', 'high', 'low', 'close', 'adj_close']:
            if col in prices.columns:
                # Check for negative prices
                negative_count = (prices[col] <= 0).sum()
                if negative_count > 0:
                    issues.append(f"Negative prices in {col}: {negative_count}")
                
                # Check for extreme outliers (prices > 10000 or < 0.01)
                extreme_count = ((prices[col] > 10000) | (prices[col] < 0.01)).sum()
                if extreme_count > 0:
                    issues.append(f"Extreme prices in {col}: {extreme_count}")
        
        # Check date range
        if 'date' in prices.columns:
            dates = pd.to_datetime(prices['date'])
            if dates.min() > dates.max():
                issues.append("Invalid date range")
        
        return len(issues) == 0, issues
    
    def clean_prices(self, prices: pd.DataFrame) -> pd.DataFrame:
        """
        Clean and prepare price data.
        
        Args:
            prices: Raw price data
        
        Returns:
            Cleaned price data
        """
        cleaned = prices.copy()
        
        # Convert date to datetime
        if 'date' in cleaned.columns:
            cleaned['date'] = pd.to_datetime(cleaned['date'])
        
        # Sort by date and ticker
        cleaned = cleaned.sort_values(['ticker', 'date'])
        
        # Remove duplicates
        cleaned = cleaned.drop_duplicates(subset=['date', 'ticker'])
        
        # Forward fill missing values within each ticker
        for ticker in cleaned['ticker'].unique():
            ticker_mask = cleaned['ticker'] == ticker
            cleaned.loc[ticker_mask, ['open', 'high', 'low', 'close', 'adj_close']] = \
                cleaned.loc[ticker_mask, ['open', 'high', 'low', 'close', 'adj_close']].fillna(method='ffill')
        
        # Remove rows with still-missing values
        cleaned = cleaned.dropna(subset=['open', 'high', 'low', 'close', 'adj_close'])
        
        return cleaned
    
    def get_market_hours(self, ticker: str) -> Dict[str, str]:
        """
        Get market hours for a ticker.
        
        Args:
            ticker: Ticker symbol
        
        Returns:
            Dictionary with market hours info
        """
        try:
            ticker_obj = yf.Ticker(ticker)
            info = ticker_obj.info
            
            market_hours = {
                'timezone': info.get('timezone', 'Unknown'),
                'exchange': info.get('exchange', 'Unknown'),
                'market': info.get('market', 'Unknown')
            }
            
            return market_hours
            
        except Exception as e:
            warnings.warn(f"Failed to get market hours for {ticker}: {e}")
            return {'timezone': 'Unknown', 'exchange': 'Unknown', 'market': 'Unknown'}


def download_sample_data(
    tickers: Optional[List[str]] = None,
    start_date: str = "2018-01-01",
    end_date: str = "2024-12-31"
) -> pd.DataFrame:
    """
    Download sample price data for demonstration.
    
    Args:
        tickers: List of tickers (default: sample Indian market tickers)
        start_date: Start date
        end_date: End date
    
    Returns:
        DataFrame with price data
    """
    if tickers is None:
        tickers = [
            "NIFTYBEES.NS",
            "HDFCBANK.NS", 
            "TCS.NS",
            "RELIANCE.NS",
            "SBIN.NS",
            "INFY.NS"
        ]
    
    try:
        manager = PriceDataManager()
        prices = manager.download_prices(tickers, start_date, end_date)
        
        if not prices.empty:
            print(f"Downloaded {len(prices)} price records for {len(tickers)} tickers")
            print(f"Date range: {prices['date'].min()} to {prices['date'].max()}")
            return prices
        else:
            print("No price data downloaded")
            # Return sample data for demo purposes
            return create_sample_data(tickers, start_date, end_date)
            
    except Exception as e:
        print(f"Error downloading data: {e}")
        # Return sample data for demo purposes
        return create_sample_data(tickers, start_date, end_date)

def create_sample_data(tickers, start_date, end_date):
    """Create sample data for demonstration when download fails."""
    try:
        start_dt = pd.to_datetime(start_date)
        end_dt = pd.to_datetime(end_date)
        date_range = pd.date_range(start=start_dt, end=end_dt, freq='D')
        
        sample_data = []
        for ticker in tickers:
            for date in date_range:
                # Skip weekends
                if date.weekday() < 5:
                    base_price = 100 + hash(ticker) % 1000  # Generate different base prices
                    sample_data.append({
                        'date': date,
                        'ticker': ticker,
                        'open': base_price + np.random.normal(0, 2),
                        'high': base_price + np.random.normal(2, 3),
                        'low': base_price + np.random.normal(-2, 3),
                        'close': base_price + np.random.normal(0, 2),
                        'adj_close': base_price + np.random.normal(0, 2),
                        'volume': int(np.random.exponential(1000000))
                    })
        
        df = pd.DataFrame(sample_data)
        print(f"Created {len(df)} sample price records for {len(tickers)} tickers")
        return df
        
    except Exception as e:
        print(f"Error creating sample data: {e}")
        return pd.DataFrame()


if __name__ == "__main__":
    # Example usage
    prices = download_sample_data()
    print(prices.head())
