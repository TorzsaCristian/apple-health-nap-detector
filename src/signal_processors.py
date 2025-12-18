"""
Signal processors for Apple Health data.
Handles resampling, cleaning, and feature extraction for each signal type.
"""

import pandas as pd
import numpy as np
from typing import Dict, Optional
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)


class HeartRateProcessor:
    """Process heart rate data for nap detection."""

    def __init__(self, resample_interval: str = '1min'):
        self.resample_interval = resample_interval

    def process(self, hr_df: pd.DataFrame) -> pd.DataFrame:
        """
        Process heart rate data.

        Returns DataFrame with columns:
        - hr_mean: Mean HR in interval
        - hr_std: HR standard deviation
        - hr_min: Minimum HR
        - hr_max: Maximum HR
        - hr_baseline: Daily resting baseline (10th percentile)
        - hr_below_baseline: Boolean if HR is below baseline
        """
        if hr_df.empty:
            return pd.DataFrame()

        # Resample to regular intervals
        resampled = hr_df['value'].resample(self.resample_interval).agg(
            hr_mean='mean',
            hr_std='std',
            hr_min='min',
            hr_max='max',
            hr_count='count'
        )

        # Drop intervals with no data
        resampled = resampled.dropna(subset=['hr_mean'])

        # Calculate baseline from PRECEDING period (not daily)
        # This detects relative HR drops which are more indicative of naps
        resampled['date'] = resampled.index.date
        resampled['hour'] = resampled.index.hour

        # Calculate rolling baseline from preceding 60 minutes
        # (shifted so we compare to BEFORE, not including current period)
        resampled['hr_baseline'] = resampled['hr_mean'].shift(1).rolling('60min', min_periods=10).mean()

        # Also calculate 30-min rolling mean for current period
        resampled['hr_current_30min'] = resampled['hr_mean'].rolling('30min', min_periods=5).mean()

        # Fill missing baselines with daily 25th percentile (more realistic daytime resting)
        daytime_mask = (resampled['hour'] >= 10) & (resampled['hour'] <= 20)
        daily_baselines = resampled[daytime_mask].groupby('date')['hr_mean'].quantile(0.25)
        fallback_baseline = resampled['date'].map(daily_baselines)
        resampled['hr_baseline'] = resampled['hr_baseline'].fillna(fallback_baseline)

        # Calculate deviation from baseline (how much HR dropped from recent average)
        resampled['hr_deviation'] = resampled['hr_mean'] - resampled['hr_baseline']

        # Calculate rolling statistics for trend detection
        resampled['hr_rolling_mean_15min'] = resampled['hr_mean'].rolling('15min').mean()
        resampled['hr_rolling_std_15min'] = resampled['hr_mean'].rolling('15min').std()

        # HR is "low" if ANY of these conditions are met:
        # 1. At least 8 bpm below recent 60-min average (detects drops)
        # 2. In bottom 20% of day's HR (detects sustained low HR)
        # 3. Below absolute threshold of 80 bpm with low variance (detects stable resting)
        daily_20th_percentile = resampled['hr_mean'].quantile(0.20)
        hr_stable = resampled['hr_rolling_std_15min'] < 5  # Low variance = stable

        resampled['hr_below_baseline'] = (
            (resampled['hr_deviation'] < -8) |  # Drop from recent average
            (resampled['hr_mean'] < daily_20th_percentile) |  # Bottom 20% of day
            ((resampled['hr_mean'] < 80) & hr_stable)  # Absolute low + stable
        )

        # Clean up temporary columns
        resampled = resampled.drop(columns=['date', 'hour'])

        logger.info(f"Processed {len(resampled)} heart rate intervals")
        return resampled


class StepCountProcessor:
    """Process step count data for nap detection."""

    def __init__(self, resample_interval: str = '5min'):
        self.resample_interval = resample_interval

    def process(self, steps_df: pd.DataFrame) -> pd.DataFrame:
        """
        Process step count data.

        Returns DataFrame with columns:
        - steps: Total steps in interval
        - inactive: Boolean if zero steps
        - inactivity_streak: Consecutive inactive intervals
        """
        if steps_df.empty:
            return pd.DataFrame()

        # Resample to regular intervals, summing steps
        resampled = steps_df['value'].resample(self.resample_interval).sum()
        resampled = resampled.fillna(0).to_frame(name='steps')

        # Mark inactive intervals
        resampled['inactive'] = resampled['steps'] == 0

        # Calculate inactivity streaks
        resampled['inactivity_streak'] = self._calculate_streaks(resampled['inactive'])

        logger.info(f"Processed {len(resampled)} step count intervals")
        return resampled

    def _calculate_streaks(self, bool_series: pd.Series) -> pd.Series:
        """Calculate consecutive True values."""
        # Create groups where consecutive True values are in same group
        groups = (~bool_series).cumsum()
        # Count consecutive Trues within each group
        streaks = bool_series.groupby(groups).cumsum()
        return streaks


class PhysicalEffortProcessor:
    """Process physical effort data for nap detection."""

    def __init__(self, resample_interval: str = '1min', effort_threshold: float = 1.5):
        self.resample_interval = resample_interval
        self.effort_threshold = effort_threshold

    def process(self, effort_df: pd.DataFrame) -> pd.DataFrame:
        """
        Process physical effort data.

        Returns DataFrame with columns:
        - effort_mean: Mean effort in interval
        - effort_std: Effort standard deviation
        - low_effort: Boolean if effort is below threshold
        """
        if effort_df.empty:
            return pd.DataFrame()

        # Resample to regular intervals
        resampled = effort_df['value'].resample(self.resample_interval).agg(
            effort_mean='mean',
            effort_std='std',
            effort_min='min',
            effort_count='count'
        )

        # Drop intervals with no data
        resampled = resampled.dropna(subset=['effort_mean'])

        # Flag low effort periods (near-basal metabolic rate)
        resampled['low_effort'] = resampled['effort_mean'] < self.effort_threshold

        # Calculate rolling average for sustained low effort detection
        resampled['effort_rolling_mean_15min'] = resampled['effort_mean'].rolling('15min').mean()
        resampled['sustained_low_effort'] = resampled['effort_rolling_mean_15min'] < self.effort_threshold

        logger.info(f"Processed {len(resampled)} physical effort intervals")
        return resampled


class RespiratoryRateProcessor:
    """Process respiratory rate data for nap detection."""

    def __init__(self, resample_interval: str = '1min', max_fill_gap: int = 30):
        self.resample_interval = resample_interval
        self.max_fill_gap = max_fill_gap  # minutes

    def process(self, rr_df: pd.DataFrame) -> pd.DataFrame:
        """
        Process respiratory rate data.

        Returns DataFrame with columns:
        - rr_mean: Mean respiratory rate
        - rr_stable: Boolean if RR is stable (low variance)
        - low_rr: Boolean if RR is below sleep threshold
        """
        if rr_df.empty:
            return pd.DataFrame()

        # Resample to regular intervals
        resampled = rr_df['value'].resample(self.resample_interval).mean()

        # Forward fill sparse data (up to max_fill_gap minutes)
        resampled = resampled.ffill(limit=self.max_fill_gap)

        resampled = resampled.to_frame(name='rr_mean')

        # Calculate rolling statistics
        resampled['rr_rolling_std_30min'] = resampled['rr_mean'].rolling('30min').std()
        resampled['rr_stable'] = resampled['rr_rolling_std_30min'] < 2  # Low variance

        # Flag low respiratory rate (sleep-like)
        resampled['low_rr'] = resampled['rr_mean'] < 16  # breaths/min

        logger.info(f"Processed {len(resampled)} respiratory rate intervals")
        return resampled


class SignalAligner:
    """Align multiple signals to a common time index."""

    def __init__(self, base_interval: str = '1min'):
        self.base_interval = base_interval

    def align(
        self,
        hr_df: pd.DataFrame,
        steps_df: pd.DataFrame,
        effort_df: pd.DataFrame,
        rr_df: pd.DataFrame
    ) -> pd.DataFrame:
        """
        Align all signals to a common time index.

        Returns single DataFrame with all signals aligned.
        """
        # Find overall time range
        all_dfs = [df for df in [hr_df, steps_df, effort_df, rr_df] if not df.empty]

        if not all_dfs:
            return pd.DataFrame()

        min_time = min(df.index.min() for df in all_dfs)
        max_time = max(df.index.max() for df in all_dfs)

        # Create master index
        master_index = pd.date_range(min_time, max_time, freq=self.base_interval)

        # Initialize aligned DataFrame
        aligned = pd.DataFrame(index=master_index)

        # Merge heart rate data
        if not hr_df.empty:
            for col in hr_df.columns:
                aligned[col] = hr_df[col].reindex(master_index, method='nearest', tolerance=pd.Timedelta('2min'))

        # Merge step data (resample to match if needed)
        if not steps_df.empty:
            # Steps are already 5-min aggregated, expand to 1-min
            steps_1min = steps_df.reindex(master_index, method='ffill')
            # Divide by 5 to approximate per-minute rate
            for col in steps_df.columns:
                aligned[col] = steps_1min[col]

        # Merge effort data
        if not effort_df.empty:
            for col in effort_df.columns:
                aligned[col] = effort_df[col].reindex(master_index, method='nearest', tolerance=pd.Timedelta('2min'))

        # Merge respiratory rate data
        if not rr_df.empty:
            for col in rr_df.columns:
                aligned[col] = rr_df[col].reindex(master_index, method='ffill', limit=30)

        logger.info(f"Aligned {len(aligned)} time points with {len(aligned.columns)} columns")
        return aligned


def process_all_signals(data: Dict[str, pd.DataFrame], config: Optional[Dict] = None) -> pd.DataFrame:
    """
    Process and align all signals from raw health data.

    Args:
        data: Dict with raw DataFrames from data_loader
        config: Optional configuration dict

    Returns:
        Aligned DataFrame with all processed signals
    """
    config = config or {}

    # Initialize processors
    hr_processor = HeartRateProcessor(
        resample_interval=config.get('resample_interval', '1min')
    )
    steps_processor = StepCountProcessor(
        resample_interval=config.get('steps_resample_interval', '5min')
    )
    effort_processor = PhysicalEffortProcessor(
        resample_interval=config.get('resample_interval', '1min'),
        effort_threshold=config.get('effort_threshold', 1.5)
    )
    rr_processor = RespiratoryRateProcessor(
        resample_interval=config.get('resample_interval', '1min')
    )

    # Process each signal
    hr_processed = hr_processor.process(data.get('heart_rate', pd.DataFrame()))
    steps_processed = steps_processor.process(data.get('steps', pd.DataFrame()))
    effort_processed = effort_processor.process(data.get('physical_effort', pd.DataFrame()))
    rr_processed = rr_processor.process(data.get('respiratory_rate', pd.DataFrame()))

    # Align all signals
    aligner = SignalAligner(base_interval=config.get('resample_interval', '1min'))
    aligned = aligner.align(hr_processed, steps_processed, effort_processed, rr_processed)

    return aligned
