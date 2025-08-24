"""Stress testing and scenario analysis."""

from typing import Dict, List, Tuple, Optional, Union
import pandas as pd
import numpy as np
from datetime import datetime, timedelta
import warnings


def equity_shock_scenario(
    positions: pd.DataFrame,
    shock_magnitude: float = -0.20,
    affected_tickers: Optional[List[str]] = None,
    shock_type: str = "uniform"
) -> Dict[str, pd.DataFrame]:
    """
    Apply equity shock scenario to portfolio.
    
    Args:
        positions: DataFrame with columns [ticker, weight, shares]
        shock_magnitude: Shock magnitude (e.g., -0.20 for -20%)
        affected_tickers: List of tickers to shock (None for all)
        shock_type: 'uniform' or 'proportional' to weight
    
    Returns:
        Dictionary with scenario results
    """
    scenario_positions = positions.copy()
    
    if affected_tickers is None:
        affected_tickers = positions['ticker'].tolist()
    
    # Apply shock
    if shock_type == "uniform":
        # Apply same shock to all affected tickers
        mask = scenario_positions['ticker'].isin(affected_tickers)
        scenario_positions.loc[mask, 'weight'] *= (1 + shock_magnitude)
        
    elif shock_type == "proportional":
        # Apply shock proportional to weight (higher weight = higher shock)
        mask = scenario_positions['ticker'].isin(affected_tickers)
        weights = scenario_positions.loc[mask, 'weight']
        max_weight = weights.max()
        
        for ticker in affected_tickers:
            ticker_mask = scenario_positions['ticker'] == ticker
            weight = scenario_positions.loc[ticker_mask, 'weight'].iloc[0]
            proportional_shock = shock_magnitude * (weight / max_weight)
            scenario_positions.loc[ticker_mask, 'weight'] *= (1 + proportional_shock)
    
    # Renormalize weights to sum to 1
    total_weight = scenario_positions['weight'].sum()
    scenario_positions['weight'] /= total_weight
    
    # Calculate impact
    original_total = 1.0  # Assuming portfolio value = 1
    scenario_total = scenario_positions['weight'].sum()
    
    impact = {
        'scenario': 'Equity Shock',
        'shock_magnitude': shock_magnitude,
        'affected_tickers': affected_tickers,
        'portfolio_impact': scenario_total - original_total,
        'impact_pct': (scenario_total - original_total) / original_total * 100
    }
    
    return {
        'scenario_positions': scenario_positions,
        'impact_summary': pd.DataFrame([impact]),
        'scenario_type': 'equity_shock'
    }


def crash_replay_scenario(
    positions: pd.DataFrame,
    returns: pd.DataFrame,
    start_date: str = "2020-02-15",
    end_date: str = "2020-04-15"
) -> Dict[str, pd.DataFrame]:
    """
    Replay 2020 crash scenario using historical returns.
    
    Args:
        positions: DataFrame with columns [ticker, weight]
        returns: DataFrame with columns [date, ticker, ret]
        start_date: Start date for crash period
        end_date: End date for crash period
    
    Returns:
        Dictionary with crash replay results
    """
    # Filter returns for crash period
    crash_returns = returns[
        (returns['date'] >= start_date) & 
        (returns['date'] <= end_date)
    ].copy()
    
    if crash_returns.empty:
        warnings.warn(f"No returns found for period {start_date} to {end_date}")
        return {}
    
    # Calculate cumulative impact for each ticker
    crash_impact = crash_returns.groupby('ticker').agg({
        'ret': lambda x: (1 + x).prod() - 1
    }).reset_index()
    
    # Merge with positions
    crash_impact = crash_impact.merge(positions[['ticker', 'weight']], on='ticker')
    crash_impact['weighted_impact'] = crash_impact['weight'] * crash_impact['ret']
    
    # Calculate portfolio impact
    portfolio_impact = crash_impact['weighted_impact'].sum()
    
    # Create impact summary
    impact_summary = pd.DataFrame({
        'scenario': ['2020 Crash Replay'],
        'start_date': [start_date],
        'end_date': [end_date],
        'portfolio_impact': [portfolio_impact],
        'impact_pct': [portfolio_impact * 100],
        'worst_day': [crash_returns.groupby('date')['ret'].sum().min()],
        'best_day': [crash_returns.groupby('date')['ret'].sum().max()]
    })
    
    return {
        'crash_returns': crash_returns,
        'ticker_impacts': crash_impact,
        'impact_summary': impact_summary,
        'scenario_type': 'crash_replay'
    }


def factor_shock_scenario(
    positions: pd.DataFrame,
    returns: pd.DataFrame,
    benchmark_returns: pd.DataFrame,
    shock_magnitude: float = 0.25,
    shock_type: str = "beta_scaling"
) -> Dict[str, pd.DataFrame]:
    """
    Apply factor shock scenario (e.g., beta scaling).
    
    Args:
        positions: DataFrame with columns [ticker, weight]
        returns: DataFrame with columns [date, ticker, ret]
        benchmark_returns: DataFrame with columns [date, ret]
        shock_magnitude: Shock magnitude (e.g., 0.25 for +25%)
        shock_type: 'beta_scaling' or 'volatility_shock'
    
    Returns:
        Dictionary with factor shock results
    """
    # Calculate individual betas
    ticker_betas = {}
    
    for ticker in positions['ticker'].unique():
        ticker_ret = returns[returns['ticker'] == ticker].set_index('date')['ret']
        benchmark_ret = benchmark_returns.set_index('date')['ret']
        
        # Align series
        aligned_data = pd.concat([ticker_ret, benchmark_ret], axis=1).dropna()
        if len(aligned_data) > 30:  # Need sufficient data
            cov = np.cov(aligned_data.iloc[:, 0], aligned_data.iloc[:, 1])[0, 1]
            var = np.var(aligned_data.iloc[:, 1])
            beta = cov / var if var != 0 else 0
            ticker_betas[ticker] = beta
        else:
            ticker_betas[ticker] = 0
    
    # Create beta DataFrame
    beta_df = pd.DataFrame([
        {'ticker': ticker, 'beta': beta}
        for ticker, beta in ticker_betas.items()
    ])
    
    # Apply shock
    if shock_type == "beta_scaling":
        # Scale beta by shock magnitude
        beta_df['shocked_beta'] = beta_df['beta'] * (1 + shock_magnitude)
        
    elif shock_type == "volatility_shock":
        # Increase volatility by shock magnitude
        beta_df['shocked_beta'] = beta_df['beta'] * (1 + shock_magnitude)
    
    # Calculate impact on portfolio
    impact_df = beta_df.merge(positions[['ticker', 'weight']], on='ticker')
    impact_df['beta_impact'] = (impact_df['shocked_beta'] - impact_df['beta']) * impact_df['weight']
    
    # Portfolio-level impact
    portfolio_beta_change = impact_df['beta_impact'].sum()
    
    impact_summary = pd.DataFrame({
        'scenario': [f'Factor Shock ({shock_type})'],
        'shock_magnitude': [shock_magnitude],
        'portfolio_beta_change': [portfolio_beta_change],
        'avg_beta_change': [impact_df['beta_impact'].mean()],
        'max_beta_change': [impact_df['beta_impact'].max()],
        'min_beta_change': [impact_df['beta_impact'].min()]
    })
    
    return {
        'beta_analysis': beta_df,
        'impact_analysis': impact_df,
        'impact_summary': impact_summary,
        'scenario_type': 'factor_shock'
    }


def custom_shock_scenario(
    positions: pd.DataFrame,
    custom_shocks: Dict[str, float]
) -> Dict[str, pd.DataFrame]:
    """
    Apply custom shocks to specific tickers.
    
    Args:
        positions: DataFrame with columns [ticker, weight]
        custom_shocks: Dictionary of {ticker: shock_magnitude}
    
    Returns:
        Dictionary with custom shock results
    """
    scenario_positions = positions.copy()
    
    # Apply custom shocks
    for ticker, shock in custom_shocks.items():
        mask = scenario_positions['ticker'] == ticker
        if mask.any():
            scenario_positions.loc[mask, 'weight'] *= (1 + shock)
    
    # Renormalize weights
    total_weight = scenario_positions['weight'].sum()
    scenario_positions['weight'] /= total_weight
    
    # Calculate impact
    original_weights = positions.set_index('ticker')['weight']
    scenario_weights = scenario_positions.set_index('ticker')['weight']
    
    weight_changes = (scenario_weights - original_weights).fillna(0)
    
    impact_summary = pd.DataFrame({
        'ticker': weight_changes.index,
        'original_weight': original_weights,
        'scenario_weight': scenario_weights,
        'weight_change': weight_changes,
        'change_pct': (weight_changes / original_weights * 100).fillna(0)
    }).reset_index(drop=True)
    
    portfolio_impact = weight_changes.sum()
    
    summary = pd.DataFrame({
        'scenario': ['Custom Shocks'],
        'portfolio_impact': [portfolio_impact],
        'num_affected_tickers': [len(custom_shocks)],
        'max_shock': [max(custom_shocks.values())],
        'min_shock': [min(custom_shocks.values())]
    })
    
    return {
        'scenario_positions': scenario_positions,
        'ticker_impacts': impact_summary,
        'impact_summary': summary,
        'scenario_type': 'custom_shock'
    }


def run_stress_scenarios(
    positions: pd.DataFrame,
    returns: pd.DataFrame,
    benchmark_returns: Optional[pd.DataFrame] = None,
    scenarios: Optional[List[str]] = None
) -> Dict[str, Dict]:
    """
    Run multiple stress scenarios.
    
    Args:
        positions: DataFrame with columns [ticker, weight]
        returns: DataFrame with columns [date, ticker, ret]
        benchmark_returns: Optional benchmark returns
        scenarios: List of scenarios to run (default: all)
    
    Returns:
        Dictionary with results from all scenarios
    """
    if scenarios is None:
        scenarios = ['equity_shock', 'crash_replay', 'factor_shock']
    
    results = {}
    
    # Equity shock scenarios
    if 'equity_shock' in scenarios:
        results['equity_shock_20'] = equity_shock_scenario(
            positions, shock_magnitude=-0.20
        )
        results['equity_shock_10'] = equity_shock_scenario(
            positions, shock_magnitude=-0.10
        )
    
    # Crash replay scenario
    if 'crash_replay' in scenarios:
        results['crash_replay'] = crash_replay_scenario(positions, returns)
    
    # Factor shock scenarios
    if 'factor_shock' in scenarios and benchmark_returns is not None:
        results['factor_shock_25'] = factor_shock_scenario(
            positions, returns, benchmark_returns, shock_magnitude=0.25
        )
        results['factor_shock_neg25'] = factor_shock_scenario(
            positions, returns, benchmark_returns, shock_magnitude=-0.25
        )
    
    return results


def aggregate_scenario_results(scenario_results: Dict[str, Dict]) -> pd.DataFrame:
    """
    Aggregate results from multiple stress scenarios.
    
    Args:
        scenario_results: Results from run_stress_scenarios
    
    Returns:
        DataFrame with aggregated scenario impacts
    """
    aggregated_results = []
    
    for scenario_name, results in scenario_results.items():
        if 'impact_summary' in results:
            summary = results['impact_summary'].copy()
            summary['scenario_name'] = scenario_name
            summary['scenario_type'] = results.get('scenario_type', 'unknown')
            aggregated_results.append(summary)
    
    if aggregated_results:
        return pd.concat(aggregated_results, ignore_index=True)
    else:
        return pd.DataFrame()
