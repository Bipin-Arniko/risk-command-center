"""Utility functions for risk analytics."""

from typing import Dict, List, Tuple, Optional, Union
import pandas as pd
import numpy as np
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import plotly.express as px


def validate_weights(positions: pd.DataFrame, tolerance: float = 1e-6) -> Tuple[bool, str]:
    """
    Validate that portfolio weights sum to 1.0.
    
    Args:
        positions: DataFrame with columns [ticker, weight]
        tolerance: Tolerance for weight validation
    
    Returns:
        Tuple of (is_valid, message)
    """
    total_weight = positions['weight'].sum()
    
    if abs(total_weight - 1.0) <= tolerance:
        return True, f"Weights sum to {total_weight:.6f} (valid)"
    else:
        return False, f"Weights sum to {total_weight:.6f} (should be 1.0)"


def calculate_kpis(
    returns: pd.Series,
    benchmark_returns: Optional[pd.Series] = None,
    risk_free_rate: float = 0.02
) -> Dict[str, float]:
    """
    Calculate comprehensive KPIs for portfolio.
    
    Args:
        returns: Portfolio returns series
        benchmark_returns: Optional benchmark returns
        risk_free_rate: Annual risk-free rate
    
    Returns:
        Dictionary of KPIs
    """
    from .core import (
        calculate_volatility, calculate_sharpe, calculate_drawdown, calculate_beta
    )
    
    kpis = {}
    
    # Basic return metrics
    kpis['total_return'] = (1 + returns).prod() - 1
    kpis['annualized_return'] = (1 + kpis['total_return']) ** (252 / len(returns)) - 1
    kpis['volatility'] = calculate_volatility(returns)
    kpis['sharpe_ratio'] = calculate_sharpe(returns, risk_free_rate)
    
    # Drawdown metrics
    drawdown_df = calculate_drawdown(returns)
    kpis['max_drawdown'] = drawdown_df.loc[drawdown_df['metric'] == 'max_drawdown', 'value'].iloc[0]
    kpis['current_drawdown'] = drawdown_df.loc[drawdown_df['metric'] == 'current_drawdown', 'value'].iloc[0]
    
    # Risk metrics
    kpis['var_95'] = -np.percentile(returns, 5)
    kpis['var_99'] = -np.percentile(returns, 1)
    kpis['es_95'] = -returns[returns <= kpis['var_95']].mean()
    kpis['es_99'] = -returns[returns <= kpis['var_99']].mean()
    
    # Benchmark-relative metrics
    if benchmark_returns is not None:
        kpis['beta'] = calculate_beta(returns, benchmark_returns)
        kpis['tracking_error'] = (returns - benchmark_returns).std() * np.sqrt(252)
        kpis['information_ratio'] = (returns - benchmark_returns).mean() / (returns - benchmark_returns).std() * np.sqrt(252)
        kpis['correlation'] = returns.corr(benchmark_returns)
    
    # Additional metrics
    kpis['skewness'] = returns.skew()
    kpis['kurtosis'] = returns.kurtosis()
    kpis['calmar_ratio'] = kpis['annualized_return'] / abs(kpis['max_drawdown']) if kpis['max_drawdown'] != 0 else 0
    
    return kpis


def plot_returns(
    returns: pd.Series,
    title: str = "Portfolio Returns",
    cumulative: bool = True
) -> go.Figure:
    """
    Create returns plot.
    
    Args:
        returns: Returns series
        title: Plot title
        cumulative: Whether to show cumulative returns
    
    Returns:
        Plotly figure
    """
    if cumulative:
        y_data = (1 + returns).cumprod()
        y_label = "Cumulative Return"
    else:
        y_data = returns
        y_label = "Daily Return"
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=returns.index,
        y=y_data,
        mode='lines',
        name='Portfolio',
        line=dict(color='blue', width=2)
    ))
    
    fig.update_layout(
        title=title,
        xaxis_title="Date",
        yaxis_title=y_label,
        hovermode='x unified',
        showlegend=True
    )
    
    return fig


def plot_drawdown(
    returns: pd.Series,
    title: str = "Portfolio Drawdown"
) -> go.Figure:
    """
    Create drawdown plot.
    
    Args:
        returns: Returns series
        title: Plot title
    
    Returns:
        Plotly figure
    """
    # Calculate drawdown
    cumulative = (1 + returns).cumprod()
    running_max = cumulative.expanding().max()
    drawdown = (cumulative - running_max) / running_max
    
    fig = go.Figure()
    
    fig.add_trace(go.Scatter(
        x=returns.index,
        y=drawdown * 100,  # Convert to percentage
        mode='lines',
        name='Drawdown',
        line=dict(color='red', width=2),
        fill='tonexty'
    ))
    
    fig.update_layout(
        title=title,
        xaxis_title="Date",
        yaxis_title="Drawdown (%)",
        hovermode='x unified',
        showlegend=True
    )
    
    return fig


def plot_var_comparison(
    var_results: Dict[str, Dict[str, float]],
    title: str = "VaR & ES Comparison"
) -> go.Figure:
    """
    Create VaR and ES comparison plot.
    
    Args:
        var_results: Results from calculate_var_es
        title: Plot title
    
    Returns:
        Plotly figure
    """
    methods = list(var_results.keys())
    confidence_levels = []
    
    # Extract confidence levels
    for method in methods:
        for key in var_results[method].keys():
            if key.startswith('var_'):
                cl = int(key.split('_')[1])
                if cl not in confidence_levels:
                    confidence_levels.append(cl)
    
    confidence_levels.sort()
    
    # Prepare data for plotting
    var_data = []
    es_data = []
    
    for method in methods:
        for cl in confidence_levels:
            var_key = f'var_{cl}'
            es_key = f'es_{cl}'
            
            if var_key in var_results[method] and es_key in var_results[method]:
                var_data.append({
                    'method': method,
                    'confidence_level': cl,
                    'value': var_results[method][var_key],
                    'metric': 'VaR'
                })
                
                es_data.append({
                    'method': method,
                    'confidence_level': cl,
                    'value': var_results[method][es_key],
                    'metric': 'ES'
                })
    
    # Create DataFrame
    plot_data = pd.DataFrame(var_data + es_data)
    
    # Create plot
    fig = px.bar(
        plot_data,
        x='method',
        y='value',
        color='metric',
        barmode='group',
        facet_col='confidence_level',
        title=title
    )
    
    fig.update_layout(
        yaxis_title="Value",
        showlegend=True
    )
    
    return fig


def plot_stress_scenarios(
    scenario_results: Dict[str, Dict],
    title: str = "Stress Test Results"
) -> go.Figure:
    """
    Create stress test results plot.
    
    Args:
        scenario_results: Results from run_stress_scenarios
        title: Plot title
    
    Returns:
        Plotly figure
    """
    # Aggregate results
    aggregated = []
    
    for scenario_name, results in scenario_results.items():
        if 'impact_summary' in results:
            summary = results['impact_summary'].copy()
            summary['scenario_name'] = scenario_name
            aggregated.append(summary)
    
    if not aggregated:
        return go.Figure()
    
    plot_data = pd.concat(aggregated, ignore_index=True)
    
    # Create subplots
    fig = make_subplots(
        rows=2, cols=2,
        subplot_titles=('Portfolio Impact', 'Impact by Scenario Type', 
                       'Scenario Comparison', 'Risk Distribution'),
        specs=[[{"secondary_y": False}, {"secondary_y": False}],
               [{"secondary_y": False}, {"secondary_y": False}]]
    )
    
    # Portfolio impact
    if 'portfolio_impact' in plot_data.columns:
        fig.add_trace(
            go.Bar(x=plot_data['scenario_name'], y=plot_data['portfolio_impact'],
                   name='Portfolio Impact'),
            row=1, col=1
        )
    
    # Impact by scenario type
    if 'scenario_type' in plot_data.columns:
        type_impact = plot_data.groupby('scenario_type')['portfolio_impact'].mean()
        fig.add_trace(
            go.Bar(x=type_impact.index, y=type_impact.values,
                   name='Avg Impact by Type'),
            row=1, col=2
        )
    
    # Scenario comparison (if multiple metrics available)
    if 'impact_pct' in plot_data.columns:
        fig.add_trace(
            go.Bar(x=plot_data['scenario_name'], y=plot_data['impact_pct'],
                   name='Impact %'),
            row=2, col=1
        )
    
    # Risk distribution
    if 'portfolio_impact' in plot_data.columns:
        fig.add_trace(
            go.Histogram(x=plot_data['portfolio_impact'], nbinsx=10,
                         name='Impact Distribution'),
            row=2, col=2
        )
    
    fig.update_layout(
        title=title,
        height=800,
        showlegend=True
    )
    
    return fig


def create_kpi_table(kpis: Dict[str, float]) -> go.Figure:
    """
    Create KPI table visualization.
    
    Args:
        kpis: Dictionary of KPIs
    
    Returns:
        Plotly figure with KPI table
    """
    # Prepare data for table
    kpi_data = []
    
    for metric, value in kpis.items():
        if isinstance(value, float):
            if abs(value) < 0.01:
                formatted_value = f"{value:.4f}"
            else:
                formatted_value = f"{value:.2f}"
        else:
            formatted_value = str(value)
        
        kpi_data.append([metric.replace('_', ' ').title(), formatted_value])
    
    # Create table
    fig = go.Figure(data=[go.Table(
        header=dict(values=['Metric', 'Value'],
                   fill_color='lightblue',
                   align='left',
                   font=dict(size=14, color='black')),
        cells=dict(values=list(zip(*kpi_data)),
                  fill_color='white',
                  align='left',
                  font=dict(size=12, color='black')))
    ])
    
    fig.update_layout(
        title="Key Performance Indicators",
        height=400
    )
    
    return fig


def format_percentage(value: float, decimal_places: int = 2) -> str:
    """
    Format value as percentage.
    
    Args:
        value: Value to format
        decimal_places: Number of decimal places
    
    Returns:
        Formatted percentage string
    """
    return f"{value * 100:.{decimal_places}f}%"


def format_currency(value: float, currency: str = "USD") -> str:
    """
    Format value as currency.
    
    Args:
        value: Value to format
        currency: Currency code
    
    Returns:
        Formatted currency string
    """
    if currency == "USD":
        return f"${value:,.2f}"
    elif currency == "INR":
        return f"₹{value:,.2f}"
    else:
        return f"{value:,.2f} {currency}"


def calculate_rolling_metrics(
    returns: pd.Series,
    window: int = 252,
    metrics: Optional[List[str]] = None
) -> pd.DataFrame:
    """
    Calculate rolling risk metrics.
    
    Args:
        returns: Returns series
        window: Rolling window size
        metrics: List of metrics to calculate
    
    Returns:
        DataFrame with rolling metrics
    """
    if metrics is None:
        metrics = ['volatility', 'sharpe', 'var_95']
    
    results = []
    
    for i in range(window, len(returns)):
        window_returns = returns.iloc[i-window:i]
        
        row = {'date': returns.index[i]}
        
        if 'volatility' in metrics:
            row['volatility'] = window_returns.std() * np.sqrt(252)
        
        if 'sharpe' in metrics:
            excess_returns = window_returns - 0.02/252  # Assuming 2% risk-free rate
            if excess_returns.std() > 0:
                row['sharpe'] = (excess_returns.mean() * 252) / (excess_returns.std() * np.sqrt(252))
            else:
                row['sharpe'] = 0
        
        if 'var_95' in metrics:
            row['var_95'] = -np.percentile(window_returns, 5)
        
        results.append(row)
    
    return pd.DataFrame(results)
