"""
Nap detection algorithm using multi-signal analysis.
Rule-based detection with "left and right" context analysis.
"""

import pandas as pd
import numpy as np
from typing import List, Dict, Tuple, Optional
from datetime import datetime, timedelta
from dataclasses import dataclass
import logging

logger = logging.getLogger(__name__)


@dataclass
class NapCandidate:
    """Represents a potential nap period."""
    start: datetime
    end: datetime
    duration_minutes: float

    # Physiological data during nap
    hr_mean: float
    hr_min: float
    hr_drop_from_baseline: float
    steps_total: int
    effort_mean: float
    rr_mean: Optional[float]

    # Context data (before/after)
    pre_hr_mean: float
    pre_steps_total: int
    post_hr_mean: float
    post_steps_total: int

    # Computed scores
    hr_drop_from_pre: float
    hr_rise_to_post: float
    has_activity_before: bool
    has_activity_after: bool
    nap_signature: bool  # Active -> Rest -> Active pattern


class RuleBasedNapDetector:
    """
    Rule-based nap detection using multiple physiological signals.

    Detection criteria:
    1. Heart rate drops below personal baseline
    2. Zero or minimal steps
    3. Low physical effort
    4. Duration within typical nap range
    5. Activity before and/or after (distinguishes nap from extended rest)
    """

    def __init__(self, config: Optional[Dict] = None):
        self.config = config or {}

        # Detection thresholds
        self.min_duration = self.config.get('min_nap_duration', 15)  # minutes
        self.max_duration = self.config.get('max_nap_duration', 120)  # minutes
        self.daytime_start = self.config.get('daytime_start_hour', 10)  # 10 AM
        self.daytime_end = self.config.get('daytime_end_hour', 20)  # 8 PM
        self.hr_drop_threshold = self.config.get('hr_drop_threshold', 5)  # bpm
        self.effort_threshold = self.config.get('effort_threshold', 1.5)
        self.context_window = self.config.get('context_window', 30)  # minutes

    def detect(
        self,
        aligned_df: pd.DataFrame,
        sleep_intervals: Optional[List[Tuple[datetime, datetime]]] = None
    ) -> List[NapCandidate]:
        """
        Detect naps in aligned signal data.

        Args:
            aligned_df: DataFrame with aligned signals from SignalAligner
            sleep_intervals: List of known sleep periods to exclude

        Returns:
            List of NapCandidate objects
        """
        if aligned_df.empty:
            logger.warning("Empty DataFrame provided to detector")
            return []

        # Filter to daytime hours only
        daytime_df = self._filter_daytime(aligned_df)

        if daytime_df.empty:
            logger.info("No daytime data available")
            return []

        # Step 1: Find candidate periods where all conditions are met
        candidates = self._find_candidate_periods(daytime_df)

        logger.info(f"Found {len(candidates)} initial candidate periods")

        # Step 2: Exclude periods that overlap with known sleep
        if sleep_intervals:
            candidates = self._exclude_known_sleep(candidates, sleep_intervals)
            logger.info(f"After sleep exclusion: {len(candidates)} candidates")

        # Step 3: Analyze context (before/after) for each candidate
        nap_candidates = []
        for start, end in candidates:
            candidate = self._analyze_candidate(aligned_df, start, end)
            if candidate:
                nap_candidates.append(candidate)

        logger.info(f"Final nap candidates: {len(nap_candidates)}")
        return nap_candidates

    def _filter_daytime(self, df: pd.DataFrame) -> pd.DataFrame:
        """Filter to daytime hours only."""
        mask = (df.index.hour >= self.daytime_start) & (df.index.hour < self.daytime_end)
        return df[mask]

    def _find_candidate_periods(self, df: pd.DataFrame) -> List[Tuple[datetime, datetime]]:
        """
        Find time periods that meet nap criteria.

        Criteria:
        - HR below baseline OR HR data missing (we'll check context later)
        - Zero steps or steps data missing
        - Low effort OR effort data missing
        - Duration >= min_duration
        """
        # Build condition mask
        conditions = pd.Series(True, index=df.index)

        # Heart rate condition
        if 'hr_below_baseline' in df.columns:
            # Consider missing HR as potentially a nap (will verify with other signals)
            hr_condition = df['hr_below_baseline'].fillna(True)
            conditions = conditions & hr_condition

        # Steps condition (zero steps)
        if 'inactive' in df.columns:
            steps_condition = df['inactive'].fillna(True)
            conditions = conditions & steps_condition

        # Effort condition
        if 'low_effort' in df.columns:
            effort_condition = df['low_effort'].fillna(True)
            conditions = conditions & effort_condition

        # Find sustained periods
        periods = self._find_sustained_periods(conditions, self.min_duration)

        # Filter by max duration
        filtered = [
            (start, end) for start, end in periods
            if (end - start).total_seconds() / 60 <= self.max_duration
        ]

        return filtered

    def _find_sustained_periods(
        self,
        bool_series: pd.Series,
        min_duration_minutes: int
    ) -> List[Tuple[datetime, datetime]]:
        """Find periods where condition is True for at least min_duration."""
        periods = []
        in_period = False
        period_start = None

        for timestamp, value in bool_series.items():
            if value and not in_period:
                in_period = True
                period_start = timestamp
            elif not value and in_period:
                duration = (timestamp - period_start).total_seconds() / 60
                if duration >= min_duration_minutes:
                    periods.append((period_start, timestamp))
                in_period = False

        # Handle case where period extends to end of data
        if in_period:
            duration = (bool_series.index[-1] - period_start).total_seconds() / 60
            if duration >= min_duration_minutes:
                periods.append((period_start, bool_series.index[-1]))

        # Merge adjacent periods (within 5 minutes)
        merged = self._merge_adjacent_periods(periods, max_gap_minutes=5)

        return merged

    def _merge_adjacent_periods(
        self,
        periods: List[Tuple[datetime, datetime]],
        max_gap_minutes: int = 5
    ) -> List[Tuple[datetime, datetime]]:
        """Merge periods that are close together."""
        if not periods:
            return []

        merged = [periods[0]]
        for start, end in periods[1:]:
            prev_start, prev_end = merged[-1]
            gap = (start - prev_end).total_seconds() / 60

            if gap <= max_gap_minutes:
                # Merge with previous
                merged[-1] = (prev_start, end)
            else:
                merged.append((start, end))

        return merged

    def _exclude_known_sleep(
        self,
        candidates: List[Tuple[datetime, datetime]],
        sleep_intervals: List[Tuple[datetime, datetime]]
    ) -> List[Tuple[datetime, datetime]]:
        """Remove candidates that overlap with known sleep records."""
        filtered = []

        for cand_start, cand_end in candidates:
            overlaps = False
            for sleep_start, sleep_end in sleep_intervals:
                if self._intervals_overlap(cand_start, cand_end, sleep_start, sleep_end):
                    overlaps = True
                    break

            if not overlaps:
                filtered.append((cand_start, cand_end))

        return filtered

    def _intervals_overlap(
        self,
        start1: datetime,
        end1: datetime,
        start2: datetime,
        end2: datetime
    ) -> bool:
        """Check if two time intervals overlap."""
        # Ensure timezone compatibility
        if start1.tzinfo and not start2.tzinfo:
            start2 = start2.replace(tzinfo=start1.tzinfo)
            end2 = end2.replace(tzinfo=start1.tzinfo)
        elif start2.tzinfo and not start1.tzinfo:
            start1 = start1.replace(tzinfo=start2.tzinfo)
            end1 = end1.replace(tzinfo=start2.tzinfo)

        return start1 < end2 and start2 < end1

    def _analyze_candidate(
        self,
        df: pd.DataFrame,
        start: datetime,
        end: datetime
    ) -> Optional[NapCandidate]:
        """
        Analyze a candidate period with left/right context.

        Returns NapCandidate if valid, None otherwise.
        """
        try:
            # Get candidate period data
            period = df.loc[start:end]
            if period.empty:
                return None

            # Get context periods
            context_delta = timedelta(minutes=self.context_window)
            pre_period = df.loc[start - context_delta:start]
            post_period = df.loc[end:end + context_delta]

            # Extract metrics
            duration_minutes = (end - start).total_seconds() / 60

            # Heart rate metrics
            hr_mean = period['hr_mean'].mean() if 'hr_mean' in period else np.nan
            hr_min = period['hr_mean'].min() if 'hr_mean' in period else np.nan
            hr_baseline = period['hr_baseline'].mean() if 'hr_baseline' in period else np.nan
            hr_drop_from_baseline = hr_baseline - hr_mean if not np.isnan(hr_baseline) else 0

            # Steps
            steps_total = int(period['steps'].sum()) if 'steps' in period else 0

            # Effort
            effort_mean = period['effort_mean'].mean() if 'effort_mean' in period else np.nan

            # Respiratory rate
            rr_mean = period['rr_mean'].mean() if 'rr_mean' in period else None

            # Pre-context metrics
            pre_hr_mean = pre_period['hr_mean'].mean() if 'hr_mean' in pre_period else np.nan
            pre_steps_total = int(pre_period['steps'].sum()) if 'steps' in pre_period else 0

            # Post-context metrics
            post_hr_mean = post_period['hr_mean'].mean() if 'hr_mean' in post_period else np.nan
            post_steps_total = int(post_period['steps'].sum()) if 'steps' in post_period else 0

            # Calculate comparative features
            hr_drop_from_pre = pre_hr_mean - hr_mean if not np.isnan(pre_hr_mean) else 0
            hr_rise_to_post = post_hr_mean - hr_mean if not np.isnan(post_hr_mean) else 0

            # Activity indicators
            has_activity_before = pre_steps_total > 50
            has_activity_after = post_steps_total > 50

            # Nap signature: Active -> Rest -> Active
            nap_signature = (
                (has_activity_before or has_activity_after) and
                steps_total == 0 and
                hr_drop_from_pre > 3
            )

            return NapCandidate(
                start=start,
                end=end,
                duration_minutes=duration_minutes,
                hr_mean=hr_mean,
                hr_min=hr_min,
                hr_drop_from_baseline=hr_drop_from_baseline,
                steps_total=steps_total,
                effort_mean=effort_mean,
                rr_mean=rr_mean,
                pre_hr_mean=pre_hr_mean,
                pre_steps_total=pre_steps_total,
                post_hr_mean=post_hr_mean,
                post_steps_total=post_steps_total,
                hr_drop_from_pre=hr_drop_from_pre,
                hr_rise_to_post=hr_rise_to_post,
                has_activity_before=has_activity_before,
                has_activity_after=has_activity_after,
                nap_signature=nap_signature
            )

        except Exception as e:
            logger.error(f"Error analyzing candidate {start} - {end}: {e}")
            return None


def detect_naps(
    aligned_df: pd.DataFrame,
    sleep_intervals: Optional[List[Tuple[datetime, datetime]]] = None,
    config: Optional[Dict] = None
) -> List[NapCandidate]:
    """
    Convenience function to detect naps.

    Args:
        aligned_df: Aligned signal DataFrame
        sleep_intervals: Known sleep periods to exclude
        config: Detection configuration

    Returns:
        List of detected nap candidates
    """
    detector = RuleBasedNapDetector(config)
    return detector.detect(aligned_df, sleep_intervals)
