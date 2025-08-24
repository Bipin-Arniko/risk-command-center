"""Risk Command Center - Portfolio Risk Analytics."""

__version__ = "0.1.0"
__author__ = "Risk Command Center Team"

from .core import (
    calculate_portfolio_returns,
    calculate_var_es,
    calculate_beta,
    calculate_drawdown,
    calculate_sharpe,
)
from .distributions import (
    fit_distributions,
    monte_carlo_simulation,
    plot_distributions,
)
from .stress import (
    run_stress_scenarios,
    equity_shock_scenario,
    crash_replay_scenario,
    factor_shock_scenario,
)
from .db import (
    init_db,
    upsert_prices,
    upsert_positions,
    upsert_returns,
    query_df,
)
from .utils import (
    validate_weights,
    calculate_kpis,
    plot_returns,
    plot_drawdown,
)

__all__ = [
    "calculate_portfolio_returns",
    "calculate_var_es",
    "calculate_beta",
    "calculate_drawdown",
    "calculate_sharpe",
    "fit_distributions",
    "monte_carlo_simulation",
    "plot_distributions",
    "run_stress_scenarios",
    "equity_shock_scenario",
    "crash_replay_scenario",
    "factor_shock_scenario",
    "init_db",
    "upsert_prices",
    "upsert_positions",
    "upsert_returns",
    "query_df",
    "validate_weights",
    "calculate_kpis",
    "plot_returns",
    "plot_drawdown",
]
