"""Distribution fitting and Monte Carlo simulation."""

from typing import Dict, List, Tuple, Optional, Union
import pandas as pd
import numpy as np
from scipy import stats
import plotly.graph_objects as go
from plotly.subplots import make_subplots


def fit_distributions(returns: pd.Series) -> Dict[str, Dict[str, float]]:
    """
    Fit normal and Student-t distributions to returns data.
    
    Args:
        returns: Series of returns
    
    Returns:
        Dictionary with fitted parameters for each distribution
    """
    results = {}
    
    # Fit normal distribution
    mu_norm, sigma_norm = returns.mean(), returns.std()
    results['normal'] = {
        'mu': mu_norm,
        'sigma': sigma_norm,
        'log_likelihood': np.sum(stats.norm.logpdf(returns, mu_norm, sigma_norm)),
        'aic': 2 * 2 - 2 * np.sum(stats.norm.logpdf(returns, mu_norm, sigma_norm))
    }
    
    # Fit Student-t distribution
    df_t, mu_t, sigma_t = stats.t.fit(returns)
    results['student_t'] = {
        'df': df_t,
        'mu': mu_t,
        'sigma': sigma_t,
        'log_likelihood': np.sum(stats.t.logpdf(returns, df_t, mu_t, sigma_t)),
        'aic': 2 * 3 - 2 * np.sum(stats.t.logpdf(returns, df_t, mu_t, sigma_t))
    }
    
    # Fit generalized error distribution (GED)
    try:
        shape_ged, mu_ged, sigma_ged = stats.genextreme.fit(returns)
        results['ged'] = {
            'shape': shape_ged,
            'mu': mu_ged,
            'sigma': sigma_ged,
            'log_likelihood': np.sum(stats.genextreme.logpdf(returns, shape_ged, mu_ged, sigma_ged)),
            'aic': 2 * 3 - 2 * np.sum(stats.genextreme.logpdf(returns, shape_ged, mu_ged, sigma_ged))
        }
    except:
        results['ged'] = {'error': 'Failed to fit GED'}
    
    return results


def monte_carlo_simulation(
    returns: pd.Series,
    n_simulations: int = 10000,
    n_days: int = 252,
    distribution: str = "student_t",
    seed: Optional[int] = None
) -> Dict[str, np.ndarray]:
    """
    Run Monte Carlo simulation for portfolio returns.
    
    Args:
        returns: Historical returns series
        n_simulations: Number of simulation paths
        n_days: Number of days to simulate
        distribution: Distribution to use ('normal', 'student_t', 'historical')
        seed: Random seed for reproducibility
    
    Returns:
        Dictionary with simulation results
    """
    if seed is not None:
        np.random.seed(seed)
    
    if distribution == "historical":
        # Bootstrap from historical data
        simulated_returns = np.random.choice(returns, size=(n_simulations, n_days))
        
    elif distribution == "normal":
        # Normal distribution
        mu, sigma = returns.mean(), returns.std()
        simulated_returns = np.random.normal(mu, sigma, size=(n_simulations, n_days))
        
    elif distribution == "student_t":
        # Student-t distribution
        df, mu, sigma = stats.t.fit(returns)
        simulated_returns = stats.t.rvs(df, mu, sigma, size=(n_simulations, n_days))
        
    else:
        raise ValueError("distribution must be 'normal', 'student_t', or 'historical'")
    
    # Calculate cumulative returns
    cumulative_returns = np.cumprod(1 + simulated_returns, axis=1)
    
    # Calculate portfolio values (assuming $1000 initial investment)
    initial_value = 1000
    portfolio_values = initial_value * cumulative_returns
    
    # Calculate daily P&L
    daily_pnl = np.diff(portfolio_values, axis=1)
    
    # Calculate VaR and ES for each simulation
    var_95 = np.percentile(daily_pnl, 5, axis=1)
    var_99 = np.percentile(daily_pnl, 1, axis=1)
    es_95 = np.array([daily_pnl[i, daily_pnl[i, :] <= var_95[i]].mean() 
                      for i in range(n_simulations)])
    es_99 = np.array([daily_pnl[i, daily_pnl[i, :] <= var_99[i]].mean() 
                      for i in range(n_simulations)])
    
    return {
        'simulated_returns': simulated_returns,
        'cumulative_returns': cumulative_returns,
        'portfolio_values': portfolio_values,
        'daily_pnl': daily_pnl,
        'var_95': var_95,
        'var_99': var_99,
        'es_95': es_95,
        'es_99': es_99,
        'final_values': portfolio_values[:, -1]
    }


def calculate_simulation_var_es(simulation_results: Dict[str, np.ndarray]) -> Dict[str, float]:
    """
    Calculate VaR and ES from Monte Carlo simulation results.
    
    Args:
        simulation_results: Results from monte_carlo_simulation
    
    Returns:
        Dictionary with VaR and ES estimates
    """
    daily_pnl = simulation_results['daily_pnl']
    
    # Flatten daily P&L across all simulations
    flat_pnl = daily_pnl.flatten()
    
    # Calculate VaR and ES
    var_95 = -np.percentile(flat_pnl, 95)
    var_99 = -np.percentile(flat_pnl, 99)
    
    es_95 = -flat_pnl[flat_pnl <= -var_95].mean()
    es_99 = -flat_pnl[flat_pnl <= -var_99].mean()
    
    return {
        'var_95': var_95,
        'var_99': var_99,
        'es_95': es_95,
        'es_99': es_99,
        'mean_pnl': flat_pnl.mean(),
        'std_pnl': flat_pnl.std()
    }


def plot_distributions(
    returns: pd.Series,
    fitted_params: Dict[str, Dict[str, float]],
    n_bins: int = 50
) -> go.Figure:
    """
    Create distribution comparison plots.
    
    Args:
        returns: Historical returns
        fitted_params: Fitted distribution parameters
        n_bins: Number of histogram bins
    
    Returns:
        Plotly figure with distribution plots
    """
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Returns Distribution', 'Q-Q Plot', 'Cumulative Distribution', 'Tail Analysis'),
        specs=[[{"secondary_y": False}, {"secondary_y": False}],
               [{"secondary_y": False}, {"secondary_y": False}]]
    )
    
    # Histogram of returns
    fig.add_trace(
        go.Histogram(x=returns, nbinsx=n_bins, name='Historical', opacity=0.7),
        row=1, col=1
    )
    
    # Add fitted distributions
    x_range = np.linspace(returns.min(), returns.max(), 1000)
    
    if 'normal' in fitted_params:
        normal_pdf = stats.norm.pdf(x_range, 
                                   fitted_params['normal']['mu'], 
                                   fitted_params['normal']['sigma'])
        fig.add_trace(
            go.Scatter(x=x_range, y=normal_pdf, name='Normal Fit', line=dict(color='red')),
            row=1, col=1
        )
    
    if 'student_t' in fitted_params:
        t_pdf = stats.t.pdf(x_range, 
                           fitted_params['student_t']['df'],
                           fitted_params['student_t']['mu'], 
                           fitted_params['student_t']['sigma'])
        fig.add_trace(
            go.Scatter(x=x_range, y=t_pdf, name='Student-t Fit', line=dict(color='green')),
            row=1, col=1
        )
    
    # Q-Q plot
    theoretical_quantiles = stats.probplot(returns, dist="norm", plot=None)
    fig.add_trace(
        go.Scatter(x=theoretical_quantiles[0], y=theoretical_quantiles[1], 
                   mode='markers', name='Q-Q Plot', marker=dict(color='blue')),
        row=1, col=2
    )
    
    # Add 45-degree line
    min_val = min(theoretical_quantiles[0].min(), theoretical_quantiles[1].min())
    max_val = max(theoretical_quantiles[0].max(), theoretical_quantiles[1].max())
    fig.add_trace(
        go.Scatter(x=[min_val, max_val], y=[min_val, max_val], 
                   mode='lines', name='45° Line', line=dict(color='red', dash='dash')),
        row=1, col=2
    )
    
    # Cumulative distribution
    sorted_returns = np.sort(returns)
    empirical_cdf = np.arange(1, len(sorted_returns) + 1) / len(sorted_returns)
    
    fig.add_trace(
        go.Scatter(x=sorted_returns, y=empirical_cdf, name='Empirical CDF', 
                   line=dict(color='blue')),
        row=2, col=1
    )
    
    if 'normal' in fitted_params:
        normal_cdf = stats.norm.cdf(x_range, 
                                   fitted_params['normal']['mu'], 
                                   fitted_params['normal']['sigma'])
        fig.add_trace(
            go.Scatter(x=x_range, y=normal_cdf, name='Normal CDF', 
                       line=dict(color='red', dash='dash')),
            row=2, col=1
        )
    
    # Tail analysis (focus on left tail)
    left_tail = returns[returns < returns.quantile(0.1)]
    if len(left_tail) > 0:
        fig.add_trace(
            go.Histogram(x=left_tail, nbinsx=20, name='Left Tail (10%)', 
                         opacity=0.7, marker_color='red'),
            row=2, col=2
        )
    
    fig.update_layout(
        title='Distribution Analysis',
        height=800,
        showlegend=True
    )
    
    return fig


def plot_simulation_results(simulation_results: Dict[str, np.ndarray]) -> go.Figure:
    """
    Plot Monte Carlo simulation results.
    
    Args:
        simulation_results: Results from monte_carlo_simulation
    
    Returns:
        Plotly figure with simulation plots
    """
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Portfolio Value Paths', 'Final Value Distribution', 
                       'Daily P&L Distribution', 'VaR vs ES Comparison'),
        specs=[[{"secondary_y": False}, {"secondary_y": False}],
               [{"secondary_y": False}, {"secondary_y": False}]]
    )
    
    # Portfolio value paths (show first 100 paths)
    n_paths_to_show = min(100, simulation_results['portfolio_values'].shape[0])
    for i in range(n_paths_to_show):
        fig.add_trace(
            go.Scatter(y=simulation_results['portfolio_values'][i, :], 
                       mode='lines', opacity=0.3, showlegend=False),
            row=1, col=1
        )
    
    # Add mean path
    mean_path = simulation_results['portfolio_values'].mean(axis=0)
    fig.add_trace(
        go.Scatter(y=mean_path, mode='lines', name='Mean Path', 
                   line=dict(color='red', width=3)),
        row=1, col=1
    )
    
    # Final value distribution
    fig.add_trace(
        go.Histogram(x=simulation_results['final_values'], nbinsx=50, name='Final Values'),
        row=1, col=2
    )
    
    # Daily P&L distribution
    flat_pnl = simulation_results['daily_pnl'].flatten()
    fig.add_trace(
        go.Histogram(x=flat_pnl, nbinsx=50, name='Daily P&L'),
        row=2, col=1
    )
    
    # VaR vs ES comparison
    var_95 = simulation_results['var_95']
    es_95 = simulation_results['es_95']
    
    fig.add_trace(
        go.Scatter(x=var_95, y=es_95, mode='markers', name='VaR vs ES (95%)',
                   marker=dict(color='blue', opacity=0.6)),
        row=2, col=2
    )
    
    # Add 45-degree line
    min_val = min(var_95.min(), es_95.min())
    max_val = max(var_95.max(), es_95.max())
    fig.add_trace(
        go.Scatter(x=[min_val, max_val], y=[min_val, max_val], 
                   mode='lines', name='45° Line', line=dict(color='red', dash='dash')),
        row=2, col=2
    )
    
    fig.update_layout(
        title='Monte Carlo Simulation Results',
        height=800,
        showlegend=True
    )
    
    return fig
