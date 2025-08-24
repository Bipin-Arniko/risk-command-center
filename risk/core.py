"""Core risk analytics functions."""

from typing import Dict, List, Tuple, Optional, Union
import pandas as pd
import numpy as np
from scipy import stats
import warnings


def calculate_returns(prices: pd.DataFrame, method: str = "log") -> pd.DataFrame:
    """
    Calculate asset returns from price data.
    
    Args:
        prices: DataFrame with columns [date, ticker, adj_close]
        method: 'log' or 'simple' returns
    
    Returns:
        DataFrame with columns [date, ticker, ret]
    """
    if method not in ["log", "simple"]:
        raise ValueError("method must be 'log' or 'simple'")
    
    returns = prices.copy()
    returns = returns.sort_values(['ticker', 'date'])
    
    if method == "log":
        returns['ret'] = returns.groupby('ticker')['adj_close'].pct_change().apply(np.log)
    else:
        returns['ret'] = returns.groupby('ticker')['adj_close'].pct_change()
    
    return returns[['date', 'ticker', 'ret']].dropna()


def calculate_portfolio_returns(
    returns: pd.DataFrame, 
    positions: pd.DataFrame,
    benchmark_returns: Optional[pd.DataFrame] = None
) -> pd.DataFrame:
    """
    Calculate portfolio returns from asset returns and positions.
    
    Args:
        returns: DataFrame with columns [date, ticker, ret]
        positions: DataFrame with columns [ticker, weight]
        benchmark_returns: Optional benchmark returns for beta calculation
    
    Returns:
        DataFrame with portfolio returns and metrics
    """
    # Merge returns with positions
    portfolio_ret = returns.merge(positions[['ticker', 'weight']], on='ticker')
    portfolio_ret['weighted_return'] = portfolio_ret['weight'] * portfolio_ret['ret']
    
    # Calculate daily portfolio return
    portfolio_daily = portfolio_ret.groupby('date').agg({
        'weighted_return': 'sum',
        'weight': 'sum'
    }).reset_index()
    
    portfolio_daily.columns = ['date', 'portfolio_return', 'total_weight']
    
    # Validate weights sum to 1
    if abs(portfolio_daily['total_weight'].iloc[0] - 1.0) > 1e-6:
        warnings.warn("Portfolio weights do not sum to 1.0")
    
    portfolio_daily = portfolio_daily[['date', 'portfolio_return']]
    
    # Add cumulative return
    portfolio_daily['cumulative_return'] = (1 + portfolio_daily['portfolio_return']).cumprod() - 1
    
    return portfolio_daily


def calculate_var_es(
    returns: pd.Series,
    confidence_levels: List[float] = [0.95, 0.99],
    methods: List[str] = ["historical", "parametric", "student_t"]
) -> Dict[str, Dict[str, float]]:
    """
    Calculate Value at Risk (VaR) and Expected Shortfall (ES).
    
    Args:
        returns: Series of returns
        confidence_levels: List of confidence levels (e.g., [0.95, 0.99])
        methods: List of calculation methods
    
    Returns:
        Dictionary with VaR and ES for each method and confidence level
    """
    results = {}
    
    for method in methods:
        results[method] = {}
        
        for cl in confidence_levels:
            alpha = 1 - cl
            
            if method == "historical":
                # Historical VaR/ES
                var = -np.percentile(returns, alpha * 100)
                es = -returns[returns <= -var].mean()
                
            elif method == "parametric":
                # Parametric (Normal) VaR/ES
                mu, sigma = returns.mean(), returns.std()
                var = -mu + sigma * stats.norm.ppf(alpha)
                es = -mu + sigma * stats.norm.pdf(stats.norm.ppf(alpha)) / alpha
                
            elif method == "student_t":
                # Student-t VaR/ES
                df, mu, sigma = stats.t.fit(returns)
                var = -mu + sigma * stats.t.ppf(alpha, df)
                es = -mu + sigma * stats.t.pdf(stats.t.ppf(alpha, df), df) / alpha
                
            else:
                raise ValueError(f"Unknown method: {method}")
            
            results[method][f"var_{int(cl*100)}"] = var
            results[method][f"es_{int(cl*100)}"] = es
    
    return results


def calculate_rolling_var_es(
    returns: pd.Series,
    window: int = 252,
    confidence_levels: List[float] = [0.95, 0.99],
    methods: List[str] = ["historical", "parametric"]
) -> pd.DataFrame:
    """
    Calculate rolling VaR and ES.
    
    Args:
        returns: Series of returns
        window: Rolling window size (default: 252 trading days)
        confidence_levels: List of confidence levels
        methods: List of calculation methods
    
    Returns:
        DataFrame with rolling VaR and ES
    """
    results = []
    
    for i in range(window, len(returns)):
        window_returns = returns.iloc[i-window:i]
        
        for method in methods:
            for cl in confidence_levels:
                alpha = 1 - cl
                
                if method == "historical":
                    var = -np.percentile(window_returns, alpha * 100)
                    es = -window_returns[window_returns <= -var].mean()
                    
                elif method == "parametric":
                    mu, sigma = window_returns.mean(), window_returns.std()
                    var = -mu + sigma * stats.norm.ppf(alpha)
                    es = -mu + sigma * stats.norm.pdf(stats.norm.ppf(alpha)) / alpha
                
                results.append({
                    'date': returns.index[i],
                    'method': method,
                    'confidence_level': cl,
                    'var': var,
                    'es': es
                })
    
    return pd.DataFrame(results)


def calculate_beta(
    portfolio_returns: pd.Series,
    benchmark_returns: pd.Series,
    method: str = "covariance"
) -> float:
    """
    Calculate portfolio beta relative to benchmark.
    
    Args:
        portfolio_returns: Series of portfolio returns
        benchmark_returns: Series of benchmark returns
        method: 'covariance' or 'regression'
    
    Returns:
        Portfolio beta
    """
    # Align series
    aligned_data = pd.concat([portfolio_returns, benchmark_returns], axis=1).dropna()
    portfolio_aligned = aligned_data.iloc[:, 0]
    benchmark_aligned = aligned_data.iloc[:, 1]
    
    if method == "covariance":
        # Beta = Cov(portfolio, benchmark) / Var(benchmark)
        cov = np.cov(portfolio_aligned, benchmark_aligned)[0, 1]
        var = np.var(benchmark_aligned)
        beta = cov / var if var != 0 else 0
        
    elif method == "regression":
        # Beta from linear regression
        slope, _, _, _, _ = stats.linregress(benchmark_aligned, portfolio_aligned)
        beta = slope
        
    else:
        raise ValueError("method must be 'covariance' or 'regression'")
    
    return beta


def calculate_drawdown(returns: pd.Series) -> pd.DataFrame:
    """
    Calculate drawdown statistics.
    
    Args:
        returns: Series of returns
    
    Returns:
        DataFrame with drawdown metrics
    """
    # Calculate cumulative returns
    cumulative = (1 + returns).cumprod()
    
    # Calculate running maximum
    running_max = cumulative.expanding().max()
    
    # Calculate drawdown
    drawdown = (cumulative - running_max) / running_max
    
    # Find maximum drawdown
    max_drawdown = drawdown.min()
    
    # Find drawdown duration
    peak_idx = running_max.idxmax()
    trough_idx = drawdown.idxmin()
    
    if peak_idx < trough_idx:
        duration = (trough_idx - peak_idx).days
    else:
        duration = 0
    
    # Current drawdown
    current_drawdown = drawdown.iloc[-1]
    
    return pd.DataFrame({
        'metric': ['max_drawdown', 'current_drawdown', 'duration_days'],
        'value': [max_drawdown, current_drawdown, duration]
    })


def calculate_sharpe(
    returns: pd.Series,
    risk_free_rate: float = 0.02,
    periods_per_year: int = 252
) -> float:
    """
    Calculate Sharpe ratio.
    
    Args:
        returns: Series of returns
        risk_free_rate: Annual risk-free rate (default: 2%)
        periods_per_year: Number of periods per year (default: 252 for daily)
    
    Returns:
        Annualized Sharpe ratio
    """
    excess_returns = returns - risk_free_rate / periods_per_year
    
    if excess_returns.std() == 0:
        return 0
    
    sharpe = (excess_returns.mean() * periods_per_year) / (excess_returns.std() * np.sqrt(periods_per_year))
    return sharpe


def calculate_volatility(returns: pd.Series, annualize: bool = True) -> float:
    """
    Calculate volatility.
    
    Args:
        returns: Series of returns
        annualize: Whether to annualize (default: True)
    
    Returns:
        Volatility (annualized if requested)
    """
    vol = returns.std()
    
    if annualize:
        # Assuming daily returns, multiply by sqrt(252)
        vol *= np.sqrt(252)
    
    return vol


def calculate_kpis(returns: pd.Series, benchmark_returns: Optional[pd.Series] = None) -> Dict[str, float]:
    """
    Calculate key performance indicators.
    
    Args:
        returns: Series of returns
        benchmark_returns: Optional benchmark returns
    
    Returns:
        Dictionary of KPIs
    """
    kpis = {
        'volatility': calculate_volatility(returns),
        'sharpe_ratio': calculate_sharpe(returns),
        'max_drawdown': calculate_drawdown(returns)['value'].iloc[0],
        'total_return': (1 + returns).prod() - 1,
        'annualized_return': (1 + returns).prod() ** (252 / len(returns)) - 1
    }
    
    if benchmark_returns is not None:
        kpis['beta'] = calculate_beta(returns, benchmark_returns)
        kpis['tracking_error'] = (returns - benchmark_returns).std() * np.sqrt(252)
        kpis['information_ratio'] = (returns - benchmark_returns).mean() / (returns - benchmark_returns).std() * np.sqrt(252)
    
    return kpis
