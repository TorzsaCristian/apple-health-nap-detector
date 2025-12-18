#!/usr/bin/env python3
"""Debug script to analyze why naps aren't being detected."""

import sys
from pathlib import Path
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))

from src.data_loader import load_health_data
from src.signal_processors import process_all_signals

# Load data for a specific date
date = sys.argv[1] if len(sys.argv) > 1 else '2025-12-10'
print(f"Analyzing data for {date}")
print("=" * 60)

data = load_health_data('apple_health_export/export.xml', date_filter=date)

# Check raw data
print("\nRaw data loaded:")
for key, df in data.items():
    print(f"  {key}: {len(df)} records")

# Process signals
config = {
    'min_nap_duration': 15,
    'max_nap_duration': 120,
    'daytime_start_hour': 10,
    'daytime_end_hour': 20,
    'hr_drop_threshold': 5,
    'effort_threshold': 1.5,
}

aligned = process_all_signals(data, config)

print(f"\nAligned DataFrame columns: {list(aligned.columns)}")
print(f"Total time points: {len(aligned)}")

# Filter to daytime
daytime = aligned[(aligned.index.hour >= 10) & (aligned.index.hour < 20)]
print(f"\nDaytime time points (10 AM - 8 PM): {len(daytime)}")

# Check condition columns
if 'hr_below_baseline' in daytime.columns:
    below_count = daytime['hr_below_baseline'].sum()
    print(f"\nHR below baseline: {below_count} / {len(daytime)} time points ({100*below_count/len(daytime):.1f}%)")

    # Show HR statistics
    if 'hr_mean' in daytime.columns:
        print(f"HR mean during daytime: {daytime['hr_mean'].mean():.1f} bpm")
        print(f"HR min during daytime: {daytime['hr_mean'].min():.1f} bpm")
        print(f"HR max during daytime: {daytime['hr_mean'].max():.1f} bpm")
    if 'hr_baseline' in daytime.columns:
        print(f"HR baseline: {daytime['hr_baseline'].mean():.1f} bpm")

if 'inactive' in daytime.columns:
    inactive_count = daytime['inactive'].sum()
    print(f"\nInactive periods (zero steps): {inactive_count} / {len(daytime)} time points ({100*inactive_count/len(daytime):.1f}%)")

if 'low_effort' in daytime.columns:
    low_effort_count = daytime['low_effort'].sum()
    print(f"\nLow effort periods: {low_effort_count} / {len(daytime)} time points ({100*low_effort_count/len(daytime):.1f}%)")
else:
    print("\nNo physical effort data available")

# Check combined conditions
print("\n" + "=" * 60)
print("Combined condition analysis:")

# Build combined condition
conditions = pd.Series(True, index=daytime.index)
condition_labels = []

if 'hr_below_baseline' in daytime.columns:
    hr_cond = daytime['hr_below_baseline'].fillna(True)
    conditions = conditions & hr_cond
    condition_labels.append('HR below baseline')

if 'inactive' in daytime.columns:
    steps_cond = daytime['inactive'].fillna(True)
    conditions = conditions & steps_cond
    condition_labels.append('Inactive (zero steps)')

if 'low_effort' in daytime.columns:
    effort_cond = daytime['low_effort'].fillna(True)
    conditions = conditions & effort_cond
    condition_labels.append('Low effort')

combined_count = conditions.sum()
print(f"\nConditions checked: {condition_labels}")
print(f"Time points meeting ALL conditions: {combined_count} / {len(daytime)} ({100*combined_count/len(daytime):.1f}%)")

# Find sustained periods (15+ minutes)
if combined_count > 0:
    print("\nLooking for sustained periods (15+ min)...")

    # Find streaks
    in_period = False
    period_start = None
    periods = []

    for timestamp, value in conditions.items():
        if value and not in_period:
            in_period = True
            period_start = timestamp
        elif not value and in_period:
            duration = (timestamp - period_start).total_seconds() / 60
            if duration >= 15:
                periods.append((period_start, timestamp, duration))
            in_period = False

    # Handle last period
    if in_period:
        duration = (conditions.index[-1] - period_start).total_seconds() / 60
        if duration >= 15:
            periods.append((period_start, conditions.index[-1], duration))

    print(f"Found {len(periods)} sustained periods >= 15 minutes")
    for start, end, duration in periods[:10]:
        print(f"  {start.strftime('%H:%M')} - {end.strftime('%H:%M')} ({duration:.0f} min)")
else:
    print("\nNo time points meet all conditions - no naps can be detected")
    print("\nSuggestion: Try relaxing the HR threshold or checking individual conditions")
