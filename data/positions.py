"""Portfolio positions management and validation."""

import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple, Union
from pathlib import Path
import warnings

from risk.db import init_db, upsert_positions
from risk.utils import validate_weights


class PositionManager:
    """Manages portfolio positions and validation."""
    
    def __init__(self):
        self.db = init_db()
    
    def load_positions(self, file_path: str) -> pd.DataFrame:
        """
        Load positions from CSV file.
        
        Args:
            file_path: Path to CSV file
        
        Returns:
            DataFrame with positions
        """
        try:
            positions = pd.read_csv(file_path)
            
            # Validate required columns
            required_cols = ['ticker', 'weight']
            missing_cols = [col for col in required_cols if col not in positions.columns]
            if missing_cols:
                raise ValueError(f"Missing required columns: {missing_cols}")
            
            # Validate weights
            is_valid, message = validate_weights(positions)
            if not is_valid:
                warnings.warn(f"Weight validation failed: {message}")
            
            # Store in database
            try:
                upsert_positions(positions)
            except Exception as e:
                warnings.warn(f"Failed to store positions in database: {e}")
            
            return positions
            
        except Exception as e:
            raise RuntimeError(f"Failed to load positions from {file_path}: {e}")
    
    def create_sample_positions(self) -> pd.DataFrame:
        """
        Create sample positions for demonstration.
        
        Returns:
            DataFrame with sample positions
        """
        sample_positions = pd.DataFrame({
            'ticker': [
                'NIFTYBEES.NS',
                'HDFCBANK.NS',
                'TCS.NS',
                'RELIANCE.NS',
                'SBIN.NS',
                'INFY.NS'
            ],
            'weight': [0.20, 0.25, 0.20, 0.15, 0.10, 0.10],
            'shares': [1000, 500, 300, 200, 400, 250],
            'sector': ['ETF', 'Banking', 'Technology', 'Energy', 'Banking', 'Technology'],
            'market_cap': [1000000, 5000000, 8000000, 12000000, 3000000, 6000000]
        })
        
        return sample_positions
    
    def validate_positions(self, positions: pd.DataFrame) -> Tuple[bool, List[str]]:
        """
        Comprehensive validation of positions.
        
        Args:
            positions: DataFrame with positions
        
        Returns:
            Tuple of (is_valid, list_of_issues)
        """
        issues = []
        
        if positions.empty:
            issues.append("No positions data available")
            return False, issues
        
        # Check required columns
        required_cols = ['ticker', 'weight']
        missing_cols = [col for col in required_cols if col not in positions.columns]
        if missing_cols:
            issues.append(f"Missing required columns: {missing_cols}")
        
        # Validate weights
        if 'weight' in positions.columns:
            # Check for missing weights
            missing_weights = positions['weight'].isnull().sum()
            if missing_weights > 0:
                issues.append(f"Missing weights: {missing_weights}")
            
            # Check for negative weights
            negative_weights = (positions['weight'] < 0).sum()
            if negative_weights > 0:
                issues.append(f"Negative weights: {negative_weights}")
            
            # Check weight sum
            total_weight = positions['weight'].sum()
            if abs(total_weight - 1.0) > 1e-6:
                issues.append(f"Weights sum to {total_weight:.6f} (should be 1.0)")
        
        # Validate tickers
        if 'ticker' in positions.columns:
            # Check for missing tickers
            missing_tickers = positions['ticker'].isnull().sum()
            if missing_tickers > 0:
                issues.append(f"Missing tickers: {missing_tickers}")
            
            # Check for duplicate tickers
            duplicate_tickers = positions['ticker'].duplicated().sum()
            if duplicate_tickers > 0:
                issues.append(f"Duplicate tickers: {duplicate_tickers}")
        
        # Validate shares if present
        if 'shares' in positions.columns:
            # Check for missing shares
            missing_shares = positions['shares'].isnull().sum()
            if missing_shares > 0:
                issues.append(f"Missing shares: {missing_shares}")
            
            # Check for negative shares
            negative_shares = (positions['shares'] < 0).sum()
            if negative_shares > 0:
                issues.append(f"Negative shares: {negative_shares}")
        
        return len(issues) == 0, issues
    
    def calculate_position_metrics(self, positions: pd.DataFrame) -> Dict[str, float]:
        """
        Calculate position-level metrics.
        
        Args:
            positions: DataFrame with positions
        
        Returns:
            Dictionary with position metrics
        """
        metrics = {}
        
        if positions.empty:
            return metrics
        
        # Basic metrics
        metrics['num_positions'] = len(positions)
        metrics['total_weight'] = positions['weight'].sum()
        
        # Concentration metrics
        metrics['herfindahl_index'] = (positions['weight'] ** 2).sum()
        metrics['max_weight'] = positions['weight'].max()
        metrics['min_weight'] = positions['weight'].min()
        metrics['weight_std'] = positions['weight'].std()
        
        # Sector concentration (if available)
        if 'sector' in positions.columns:
            sector_weights = positions.groupby('sector')['weight'].sum()
            metrics['num_sectors'] = len(sector_weights)
            metrics['max_sector_weight'] = sector_weights.max()
            metrics['sector_concentration'] = (sector_weights ** 2).sum()
        
        # Market cap metrics (if available)
        if 'market_cap' in positions.columns:
            metrics['total_market_cap'] = positions['market_cap'].sum()
            metrics['avg_market_cap'] = positions['market_cap'].mean()
            metrics['market_cap_weighted_avg'] = (positions['weight'] * positions['market_cap']).sum()
        
        return metrics
    
    def rebalance_positions(
        self,
        positions: pd.DataFrame,
        target_weights: Optional[Dict[str, float]] = None,
        method: str = "equal_weight"
    ) -> pd.DataFrame:
        """
        Rebalance positions to target weights.
        
        Args:
            positions: Current positions
            target_weights: Target weights for specific tickers
            method: Rebalancing method ('equal_weight', 'market_cap', 'custom')
        
        Returns:
            DataFrame with rebalanced positions
        """
        rebalanced = positions.copy()
        
        if method == "equal_weight":
            # Equal weight allocation
            n_positions = len(rebalanced)
            rebalanced['weight'] = 1.0 / n_positions
            
        elif method == "market_cap" and 'market_cap' in rebalanced.columns:
            # Market cap weighted
            total_market_cap = rebalanced['market_cap'].sum()
            rebalanced['weight'] = rebalanced['market_cap'] / total_market_cap
            
        elif method == "custom" and target_weights:
            # Custom target weights
            for ticker, weight in target_weights.items():
                mask = rebalanced['ticker'] == ticker
                if mask.any():
                    rebalanced.loc[mask, 'weight'] = weight
            
            # Renormalize remaining weights
            remaining_tickers = ~rebalanced['ticker'].isin(target_weights.keys())
            if remaining_tickers.any():
                remaining_weight = 1.0 - sum(target_weights.values())
                n_remaining = remaining_tickers.sum()
                if n_remaining > 0:
                    rebalanced.loc[remaining_tickers, 'weight'] = remaining_weight / n_remaining
        
        # Ensure weights sum to 1
        total_weight = rebalanced['weight'].sum()
        rebalanced['weight'] /= total_weight
        
        return rebalanced
    
    def add_position(
        self,
        positions: pd.DataFrame,
        ticker: str,
        weight: float,
        shares: Optional[int] = None,
        sector: Optional[str] = None,
        market_cap: Optional[float] = None
    ) -> pd.DataFrame:
        """
        Add a new position to the portfolio.
        
        Args:
            positions: Current positions
            ticker: New ticker symbol
            weight: Weight for new position
            shares: Number of shares (optional)
            sector: Sector classification (optional)
            market_cap: Market capitalization (optional)
        
        Returns:
            DataFrame with new position added
        """
        new_position = pd.DataFrame({
            'ticker': [ticker],
            'weight': [weight],
            'shares': [shares] if shares is not None else [None],
            'sector': [sector] if sector is not None else [None],
            'market_cap': [market_cap] if market_cap is not None else [None]
        })
        
        # Add new position
        updated_positions = pd.concat([positions, new_position], ignore_index=True)
        
        # Renormalize weights to sum to 1
        total_weight = updated_positions['weight'].sum()
        updated_positions['weight'] /= total_weight
        
        return updated_positions
    
    def remove_position(
        self,
        positions: pd.DataFrame,
        ticker: str
    ) -> pd.DataFrame:
        """
        Remove a position from the portfolio.
        
        Args:
            positions: Current positions
            ticker: Ticker to remove
        
        Returns:
            DataFrame with position removed
        """
        # Remove the position
        updated_positions = positions[positions['ticker'] != ticker].copy()
        
        # Renormalize weights to sum to 1
        total_weight = updated_positions['weight'].sum()
        if total_weight > 0:
            updated_positions['weight'] /= total_weight
        
        return updated_positions
    
    def export_positions(
        self,
        positions: pd.DataFrame,
        file_path: str,
        format: str = "csv"
    ) -> None:
        """
        Export positions to file.
        
        Args:
            positions: Positions to export
            file_path: Output file path
            format: Export format ('csv', 'excel')
        """
        if format.lower() == "csv":
            positions.to_csv(file_path, index=False)
        elif format.lower() == "excel":
            positions.to_excel(file_path, index=False)
        else:
            raise ValueError("format must be 'csv' or 'excel'")


def load_sample_positions() -> pd.DataFrame:
    """Load sample positions for demonstration."""
    manager = PositionManager()
    return manager.create_sample_positions()


def validate_sample_positions() -> Tuple[bool, List[str]]:
    """Validate sample positions."""
    manager = PositionManager()
    positions = manager.create_sample_positions()
    return manager.validate_positions(positions)


if __name__ == "__main__":
    # Example usage
    manager = PositionManager()
    
    # Create sample positions
    positions = manager.create_sample_positions()
    print("Sample positions:")
    print(positions)
    
    # Validate positions
    is_valid, issues = manager.validate_positions(positions)
    print(f"\nValidation: {'PASS' if is_valid else 'FAIL'}")
    if issues:
        for issue in issues:
            print(f"  - {issue}")
    
    # Calculate metrics
    metrics = manager.calculate_position_metrics(positions)
    print(f"\nPosition metrics:")
    for metric, value in metrics.items():
        print(f"  {metric}: {value}")
