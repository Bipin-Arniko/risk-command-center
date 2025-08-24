"""Risk reporting and memo generation."""

import argparse
import pandas as pd
import numpy as np
from typing import Dict, List, Optional, Tuple
from datetime import datetime
from pathlib import Path
import warnings

from reportlab.lib.pagesizes import letter, A4
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

from risk.db import init_db, query_df
from risk.core import calculate_var_es, calculate_kpis, calculate_drawdown
from risk.distributions import fit_distributions, monte_carlo_simulation
from risk.stress import run_stress_scenarios
from risk.utils import plot_var_comparison, plot_stress_scenarios, create_kpi_table
from data.prices import download_sample_data
from data.positions import load_sample_positions


class RiskReportGenerator:
    """Generates comprehensive risk reports and memos."""
    
    def __init__(self, output_dir: str = "./reports"):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(exist_ok=True)
        self.db = init_db()
        
        # Initialize styles
        self.styles = getSampleStyleSheet()
        self._setup_custom_styles()
    
    def _setup_custom_styles(self):
        """Setup custom paragraph styles."""
        self.styles.add(ParagraphStyle(
            name='CustomTitle',
            parent=self.styles['Heading1'],
            fontSize=16,
            spaceAfter=30,
            alignment=TA_CENTER,
            textColor=colors.darkblue
        ))
        
        self.styles.add(ParagraphStyle(
            name='SectionHeader',
            parent=self.styles['Heading2'],
            fontSize=14,
            spaceAfter=20,
            spaceBefore=20,
            textColor=colors.darkblue
        ))
        
        self.styles.add(ParagraphStyle(
            name='SubSectionHeader',
            parent=self.styles['Heading3'],
            fontSize=12,
            spaceAfter=15,
            spaceBefore=15,
            textColor=colors.darkblue
        ))
    
    def generate_risk_memo(
        self,
        positions: pd.DataFrame,
        tickers: List[str],
        start_date: str,
        end_date: str,
        benchmark_ticker: Optional[str] = None
    ) -> str:
        """
        Generate comprehensive risk memo.
        
        Args:
            positions: Portfolio positions
            tickers: List of tickers
            start_date: Analysis start date
            end_date: Analysis end date
            benchmark_ticker: Optional benchmark ticker
        
        Returns:
            Path to generated PDF file
        """
        # Download data
        print("Downloading market data...")
        prices = download_sample_data(tickers, start_date, end_date)
        
        if prices.empty:
            raise RuntimeError("No price data available for analysis")
        
        # Calculate returns
        from risk.core import calculate_returns, calculate_portfolio_returns
        
        returns = calculate_returns(prices)
        portfolio_returns = calculate_portfolio_returns(returns, positions)
        
        # Get benchmark returns if specified
        benchmark_returns = None
        if benchmark_ticker:
            benchmark_prices = download_sample_data([benchmark_ticker], start_date, end_date)
            if not benchmark_prices.empty:
                benchmark_returns = calculate_returns(benchmark_prices)
                benchmark_returns = benchmark_returns.set_index('date')['ret']
        
        # Calculate KPIs
        print("Calculating risk metrics...")
        portfolio_ret_series = portfolio_returns.set_index('date')['portfolio_return']
        kpis = calculate_kpis(portfolio_ret_series, benchmark_returns)
        
        # Calculate VaR/ES
        var_results = calculate_var_es(portfolio_ret_series)
        
        # Run stress scenarios
        print("Running stress scenarios...")
        stress_results = run_stress_scenarios(positions, returns, benchmark_returns)
        
        # Generate PDF
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        pdf_filename = f"risk_memo_{timestamp}.pdf"
        pdf_path = self.output_dir / pdf_filename
        
        print(f"Generating PDF report: {pdf_path}")
        self._create_pdf_memo(
            pdf_path, positions, kpis, var_results, stress_results,
            start_date, end_date, benchmark_ticker
        )
        
        # Generate CSV snapshot
        csv_filename = f"risk_snapshot_{timestamp}.csv"
        csv_path = self.output_dir / csv_filename
        
        print(f"Generating CSV snapshot: {csv_path}")
        self._create_csv_snapshot(
            csv_path, positions, kpis, var_results, stress_results
        )
        
        return str(pdf_path)
    
    def _create_pdf_memo(
        self,
        pdf_path: Path,
        positions: pd.DataFrame,
        kpis: Dict[str, float],
        var_results: Dict[str, Dict[str, float]],
        stress_results: Dict[str, Dict],
        start_date: str,
        end_date: str,
        benchmark_ticker: Optional[str]
    ):
        """Create PDF risk memo."""
        doc = SimpleDocTemplate(str(pdf_path), pagesize=A4)
        story = []
        
        # Title
        story.append(Paragraph("Risk Command Center", self.styles['CustomTitle']))
        story.append(Paragraph("Portfolio Risk Analysis Memo", self.styles['CustomTitle']))
        story.append(Spacer(1, 20))
        
        # Executive Summary
        story.append(Paragraph("Executive Summary", self.styles['SectionHeader']))
        story.append(Paragraph(
            f"This memo presents a comprehensive risk analysis for the portfolio covering "
            f"the period from {start_date} to {end_date}. The analysis includes key risk "
            f"metrics, Value at Risk (VaR) estimates, and stress testing results.",
            self.styles['Normal']
        ))
        story.append(Spacer(1, 20))
        
        # Portfolio Overview
        story.append(Paragraph("Portfolio Overview", self.styles['SectionHeader']))
        
        # Positions table
        pos_data = [['Ticker', 'Weight', 'Sector']]
        for _, row in positions.iterrows():
            sector = row.get('sector', 'N/A')
            pos_data.append([
                row['ticker'],
                f"{row['weight']:.1%}",
                sector
            ])
        
        pos_table = Table(pos_data)
        pos_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(pos_table)
        story.append(Spacer(1, 20))
        
        # Key Performance Indicators
        story.append(Paragraph("Key Performance Indicators", self.styles['SectionHeader']))
        
        kpi_data = [['Metric', 'Value']]
        key_metrics = ['volatility', 'sharpe_ratio', 'max_drawdown', 'total_return']
        
        for metric in key_metrics:
            if metric in kpis:
                value = kpis[metric]
                if metric in ['volatility', 'total_return']:
                    formatted_value = f"{value:.2%}"
                elif metric == 'sharpe_ratio':
                    formatted_value = f"{value:.2f}"
                elif metric == 'max_drawdown':
                    formatted_value = f"{value:.2%}"
                else:
                    formatted_value = str(value)
                
                kpi_data.append([metric.replace('_', ' ').title(), formatted_value])
        
        kpi_table = Table(kpi_data)
        kpi_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(kpi_table)
        story.append(Spacer(1, 20))
        
        # VaR Analysis
        story.append(Paragraph("Value at Risk Analysis", self.styles['SectionHeader']))
        
        var_data = [['Method', '95% VaR', '99% VaR', '95% ES', '99% ES']]
        
        for method, results in var_results.items():
            var_95 = results.get('var_95', 'N/A')
            var_99 = results.get('var_99', 'N/A')
            es_95 = results.get('es_95', 'N/A')
            es_99 = results.get('es_99', 'N/A')
            
            if isinstance(var_95, (int, float)):
                var_95 = f"{var_95:.2%}"
            if isinstance(var_99, (int, float)):
                var_99 = f"{var_99:.2%}"
            if isinstance(es_95, (int, float)):
                es_95 = f"{es_95:.2%}"
            if isinstance(es_99, (int, float)):
                es_99 = f"{es_99:.2%}"
            
            var_data.append([method.title(), var_95, var_99, es_95, es_99])
        
        var_table = Table(var_data)
        var_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 12),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
            ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
            ('GRID', (0, 0), (-1, -1), 1, colors.black)
        ]))
        
        story.append(var_table)
        story.append(Spacer(1, 20))
        
        # Stress Testing Results
        story.append(Paragraph("Stress Testing Results", self.styles['SectionHeader']))
        
        if stress_results:
            stress_data = [['Scenario', 'Portfolio Impact', 'Impact %']]
            
            for scenario_name, results in stress_results.items():
                if 'impact_summary' in results:
                    summary = results['impact_summary']
                    if not summary.empty:
                        impact = summary.iloc[0]
                        scenario = impact.get('scenario', scenario_name)
                        portfolio_impact = impact.get('portfolio_impact', 'N/A')
                        impact_pct = impact.get('impact_pct', 'N/A')
                        
                        if isinstance(portfolio_impact, (int, float)):
                            portfolio_impact = f"{portfolio_impact:.2%}"
                        if isinstance(impact_pct, (int, float)):
                            impact_pct = f"{impact_pct:.2f}%"
                        
                        stress_data.append([scenario, portfolio_impact, impact_pct])
            
            if len(stress_data) > 1:  # More than just header
                stress_table = Table(stress_data)
                stress_table.setStyle(TableStyle([
                    ('BACKGROUND', (0, 0), (-1, 0), colors.grey),
                    ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                    ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
                    ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                    ('FONTSIZE', (0, 0), (-1, 0), 12),
                    ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                    ('BACKGROUND', (0, 1), (-1, -1), colors.beige),
                    ('GRID', (0, 0), (-1, -1), 1, colors.black)
                ]))
                
                story.append(stress_table)
            else:
                story.append(Paragraph("No stress testing results available.", self.styles['Normal']))
        else:
            story.append(Paragraph("No stress testing results available.", self.styles['Normal'])
        
        story.append(Spacer(1, 20))
        
        # Limitations and Assumptions
        story.append(Paragraph("Limitations and Assumptions", self.styles['SectionHeader'])
        story.append(Paragraph(
            "This analysis is based on historical data and makes several assumptions:",
            self.styles['Normal']
        ))
        
        limitations = [
            "• Returns are assumed to be stationary over the analysis period",
            "• VaR calculations assume normal or Student-t distributions",
            "• Stress scenarios are simplified representations of market events",
            "• No transaction costs or liquidity constraints are considered",
            "• Portfolio rebalancing is assumed to be costless"
        ]
        
        for limitation in limitations:
            story.append(Paragraph(limitation, self.styles['Normal']))
        
        story.append(Spacer(1, 20))
        
        # Footer
        story.append(Paragraph(
            f"Report generated on {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
            self.styles['Normal']
        ))
        
        # Build PDF
        doc.build(story)
    
    def _create_csv_snapshot(
        self,
        csv_path: Path,
        positions: pd.DataFrame,
        kpis: Dict[str, float],
        var_results: Dict[str, Dict[str, float]],
        stress_results: Dict[str, Dict]
    ):
        """Create CSV snapshot of risk metrics."""
        # Prepare data for CSV
        snapshot_data = {}
        
        # Portfolio positions
        snapshot_data['positions'] = positions.copy()
        
        # KPIs
        kpi_df = pd.DataFrame([kpis]).T.reset_index()
        kpi_df.columns = ['metric', 'value']
        snapshot_data['kpis'] = kpi_df
        
        # VaR results
        var_data = []
        for method, results in var_results.items():
            for metric, value in results.items():
                var_data.append({
                    'method': method,
                    'metric': metric,
                    'value': value
                })
        snapshot_data['var_results'] = pd.DataFrame(var_data)
        
        # Stress results
        stress_data = []
        for scenario_name, results in stress_results.items():
            if 'impact_summary' in results:
                summary = results['impact_summary']
                if not summary.empty:
                    summary['scenario_name'] = scenario_name
                    stress_data.append(summary)
        
        if stress_data:
            snapshot_data['stress_results'] = pd.concat(stress_data, ignore_index=True)
        
        # Combine all data into a single CSV
        with open(csv_path, 'w') as f:
            # Write positions
            f.write("=== PORTFOLIO POSITIONS ===\n")
            positions.to_csv(f, index=False)
            f.write("\n\n")
            
            # Write KPIs
            f.write("=== KEY PERFORMANCE INDICATORS ===\n")
            kpi_df.to_csv(f, index=False)
            f.write("\n\n")
            
            # Write VaR results
            f.write("=== VAR & ES RESULTS ===\n")
            if var_data:
                pd.DataFrame(var_data).to_csv(f, index=False)
            f.write("\n\n")
            
            # Write stress results
            f.write("=== STRESS TESTING RESULTS ===\n")
            if stress_data:
                pd.concat(stress_data, ignore_index=True).to_csv(f, index=False)
            f.write("\n\n")


def main():
    """Command line interface for report generation."""
    parser = argparse.ArgumentParser(description="Generate risk analysis report")
    parser.add_argument("--positions", required=True, help="Path to positions CSV file")
    parser.add_argument("--tickers", required=True, help="Comma-separated list of tickers")
    parser.add_argument("--start", required=True, help="Start date (YYYY-MM-DD)")
    parser.add_argument("--end", required=True, help="End date (YYYY-MM-DD)")
    parser.add_argument("--benchmark", help="Benchmark ticker (optional)")
    parser.add_argument("--output-dir", default="./reports", help="Output directory")
    
    args = parser.parse_args()
    
    # Parse tickers
    tickers = [t.strip() for t in args.tickers.split(",")]
    
    # Load positions
    positions = pd.read_csv(args.positions)
    
    # Generate report
    generator = RiskReportGenerator(args.output_dir)
    
    try:
        pdf_path = generator.generate_risk_memo(
            positions, tickers, args.start, args.end, args.benchmark
        )
        print(f"Risk memo generated successfully: {pdf_path}")
    except Exception as e:
        print(f"Error generating report: {e}")
        return 1
    
    return 0


if __name__ == "__main__":
    exit(main())
