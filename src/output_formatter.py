"""
Output formatting for nap detection results.
Generates JSON output with detection results and metadata.
"""

import json
from datetime import datetime
from typing import List, Tuple, Dict, Any, Optional
import pytz
from .nap_detector import NapCandidate
from .confidence_scorer import ConfidenceScore

# Module-level timezone setting
_timezone = pytz.timezone('Europe/Bucharest')


def set_timezone(tz_name: str):
    """Set the timezone for output formatting."""
    global _timezone
    _timezone = pytz.timezone(tz_name)


def _to_local(dt: datetime) -> datetime:
    """Convert datetime to local timezone."""
    if dt.tzinfo is not None:
        return dt.astimezone(_timezone)
    return dt


def format_timestamp(dt: datetime) -> str:
    """Format datetime for JSON output in local time."""
    local_dt = _to_local(dt)
    return local_dt.strftime('%Y-%m-%d %H:%M:%S')


def format_date(dt: datetime) -> str:
    """Format date only in local time."""
    local_dt = _to_local(dt)
    return local_dt.strftime('%Y-%m-%d')


def format_time(dt: datetime) -> str:
    """Format time only in local time."""
    local_dt = _to_local(dt)
    return local_dt.strftime('%H:%M:%S')


def format_nap(candidate: NapCandidate, score: ConfidenceScore) -> Dict[str, Any]:
    """
    Format a single nap for JSON output.

    Returns a dictionary with nap details.
    """
    return {
        'date': format_date(candidate.start),
        'start_time': format_time(candidate.start),
        'end_time': format_time(candidate.end),
        'start_timestamp': format_timestamp(candidate.start),
        'end_timestamp': format_timestamp(candidate.end),
        'duration_minutes': round(candidate.duration_minutes, 1),
        'category': score.category,
        'confidence': {
            'overall': score.overall,
            'level': score.level,
            'components': {
                'physiological_strength': score.physiological_strength,
                'temporal_pattern': score.temporal_pattern,
                'data_quality': score.data_quality,
                'context_consistency': score.context_consistency,
                'duration_typicality': score.duration_typicality,
            }
        },
        'physiological_data': {
            'hr_mean': round(candidate.hr_mean, 1) if candidate.hr_mean and not _isnan(candidate.hr_mean) else None,
            'hr_min': round(candidate.hr_min, 1) if candidate.hr_min and not _isnan(candidate.hr_min) else None,
            'hr_drop_from_baseline': round(candidate.hr_drop_from_baseline, 1) if not _isnan(candidate.hr_drop_from_baseline) else None,
            'hr_drop_from_pre': round(candidate.hr_drop_from_pre, 1) if not _isnan(candidate.hr_drop_from_pre) else None,
            'hr_recovery': round(candidate.hr_rise_to_post, 1) if not _isnan(candidate.hr_rise_to_post) else None,
            'steps_during': candidate.steps_total,
            'effort_mean': round(candidate.effort_mean, 2) if candidate.effort_mean and not _isnan(candidate.effort_mean) else None,
            'rr_mean': round(candidate.rr_mean, 1) if candidate.rr_mean and not _isnan(candidate.rr_mean) else None,
        },
        'context': {
            'pre_hr_mean': round(candidate.pre_hr_mean, 1) if not _isnan(candidate.pre_hr_mean) else None,
            'pre_steps': int(candidate.pre_steps_total),
            'post_hr_mean': round(candidate.post_hr_mean, 1) if not _isnan(candidate.post_hr_mean) else None,
            'post_steps': int(candidate.post_steps_total),
            'has_activity_before': bool(candidate.has_activity_before),
            'has_activity_after': bool(candidate.has_activity_after),
            'nap_signature': bool(candidate.nap_signature),
        }
    }


def _isnan(value) -> bool:
    """Check if value is NaN."""
    try:
        import math
        return math.isnan(value)
    except (TypeError, ValueError):
        return False


def format_results(
    scored_naps: List[Tuple[NapCandidate, ConfidenceScore]],
    config: Dict[str, Any],
    date_filter: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None
) -> Dict[str, Any]:
    """
    Format complete detection results for JSON output.

    Args:
        scored_naps: List of (NapCandidate, ConfidenceScore) tuples
        config: Detection configuration used
        date_filter: Single date filter (if used)
        start_date: Start of date range (if used)
        end_date: End of date range (if used)

    Returns:
        Dictionary ready for JSON serialization
    """
    # Determine date range
    if date_filter:
        date_range = date_filter
    elif start_date and end_date:
        date_range = f"{start_date} to {end_date}"
    elif scored_naps:
        min_date = min(nap.start for nap, _ in scored_naps)
        max_date = max(nap.end for nap, _ in scored_naps)
        date_range = f"{format_date(min_date)} to {format_date(max_date)}"
    else:
        date_range = "N/A"

    # Calculate summary statistics
    total_naps = len(scored_naps)
    high_confidence = sum(1 for _, score in scored_naps if score.level == 'HIGH')
    medium_confidence = sum(1 for _, score in scored_naps if score.level == 'MEDIUM')
    low_confidence = sum(1 for _, score in scored_naps if score.level in ('LOW', 'VERY_LOW'))

    # Category statistics
    total_actual_naps = sum(1 for _, score in scored_naps if score.category == 'NAP')
    total_rests = sum(1 for _, score in scored_naps if score.category == 'REST')
    nap_duration = sum(nap.duration_minutes for nap, score in scored_naps if score.category == 'NAP')
    rest_duration = sum(nap.duration_minutes for nap, score in scored_naps if score.category == 'REST')

    total_duration = sum(nap.duration_minutes for nap, _ in scored_naps)
    avg_duration = total_duration / total_naps if total_naps > 0 else 0
    avg_confidence = sum(score.overall for _, score in scored_naps) / total_naps if total_naps > 0 else 0

    return {
        'detection_info': {
            'generated_at': format_timestamp(datetime.now()),
            'date_range': date_range,
            'config': {
                'min_nap_duration': config.get('min_nap_duration', 15),
                'max_nap_duration': config.get('max_nap_duration', 120),
                'daytime_hours': f"{config.get('daytime_start_hour', 10)}:00 - {config.get('daytime_end_hour', 20)}:00",
                'hr_drop_threshold': config.get('hr_drop_threshold', 5),
                'effort_threshold': config.get('effort_threshold', 1.5),
                'confidence_threshold': config.get('confidence_threshold', 50),
            }
        },
        'summary': {
            'total_detections': total_naps,
            'by_category': {
                'naps': total_actual_naps,
                'rests': total_rests,
            },
            'by_confidence': {
                'high': high_confidence,
                'medium': medium_confidence,
                'low': low_confidence,
            },
            'total_nap_minutes': round(nap_duration, 1),
            'total_rest_minutes': round(rest_duration, 1),
            'total_minutes': round(total_duration, 1),
            'average_duration_minutes': round(avg_duration, 1),
            'average_confidence': round(avg_confidence, 1),
        },
        'naps': [format_nap(nap, score) for nap, score in scored_naps]
    }


def save_results(
    results: Dict[str, Any],
    output_path: str,
    indent: int = 2
) -> None:
    """
    Save results to JSON file.

    Args:
        results: Formatted results dictionary
        output_path: Path to output JSON file
        indent: JSON indentation level
    """
    with open(output_path, 'w') as f:
        json.dump(results, f, indent=indent)


def save_csv(
    results: Dict[str, Any],
    output_path: str
) -> None:
    """
    Save results to CSV file.

    Args:
        results: Formatted results dictionary
        output_path: Path to output CSV file
    """
    import csv

    with open(output_path, 'w', newline='') as f:
        writer = csv.writer(f)

        # Header
        writer.writerow([
            'date',
            'start_time',
            'end_time',
            'duration_minutes',
            'category',
            'confidence_score',
            'confidence_level',
            'hr_mean',
            'hr_drop',
            'hr_recovery',
            'steps_during',
            'nap_signature',
            'has_activity_before',
            'has_activity_after'
        ])

        # Data rows
        for nap in results['naps']:
            writer.writerow([
                nap['date'],
                nap['start_time'],
                nap['end_time'],
                nap['duration_minutes'],
                nap['category'],
                nap['confidence']['overall'],
                nap['confidence']['level'],
                nap['physiological_data']['hr_mean'],
                nap['physiological_data']['hr_drop_from_pre'],
                nap['physiological_data'].get('hr_recovery', ''),
                nap['physiological_data']['steps_during'],
                nap['context']['nap_signature'],
                nap['context']['has_activity_before'],
                nap['context']['has_activity_after']
            ])


def print_summary(results: Dict[str, Any]) -> None:
    """Print a human-readable summary to console."""
    summary = results['summary']
    info = results['detection_info']

    print("\n" + "=" * 60)
    print("NAP DETECTION RESULTS")
    print("=" * 60)
    print(f"Date Range: {info['date_range']}")
    print(f"Generated: {info['generated_at']}")
    print("-" * 60)
    print(f"Total Detections: {summary['total_detections']}")
    print(f"\nBy Category:")
    print(f"  - NAPs (high likelihood of sleep): {summary['by_category']['naps']}")
    print(f"    Total nap time: {summary['total_nap_minutes']:.0f} minutes")
    print(f"  - RESTs (resting periods): {summary['by_category']['rests']}")
    print(f"    Total rest time: {summary['total_rest_minutes']:.0f} minutes")
    print(f"\nBy Confidence:")
    print(f"  - High: {summary['by_confidence']['high']}")
    print(f"  - Medium: {summary['by_confidence']['medium']}")
    print(f"  - Low: {summary['by_confidence']['low']}")
    print(f"\nTotal Time: {summary['total_minutes']:.0f} minutes")
    print(f"Average Duration: {summary['average_duration_minutes']:.0f} minutes")
    print(f"Average Confidence: {summary['average_confidence']:.1f}%")
    print("-" * 60)

    if results['naps']:
        # Separate NAPs and RESTs
        naps = [n for n in results['naps'] if n['category'] == 'NAP']
        rests = [n for n in results['naps'] if n['category'] == 'REST']

        if naps:
            print("\nNAPs (High Likelihood of Sleep):")
            print("-" * 60)
            for i, nap in enumerate(naps, 1):
                print(f"\n{i}. {nap['date']} | {nap['start_time']} - {nap['end_time']}")
                print(f"   Duration: {nap['duration_minutes']:.0f} min | "
                      f"Confidence: {nap['confidence']['overall']:.0f}% ({nap['confidence']['level']})")
                physio = nap['physiological_data']
                if physio['hr_mean']:
                    print(f"   HR: {physio['hr_mean']:.0f} bpm (drop: {physio['hr_drop_from_pre'] or 0:.0f} bpm)")
                ctx = nap['context']
                if ctx['nap_signature']:
                    print(f"   Pattern: Active -> Sleep -> Active (classic nap signature)")

        if rests:
            print("\nRESTs (Resting Periods):")
            print("-" * 60)
            for i, rest in enumerate(rests, 1):
                print(f"\n{i}. {rest['date']} | {rest['start_time']} - {rest['end_time']}")
                print(f"   Duration: {rest['duration_minutes']:.0f} min | "
                      f"Confidence: {rest['confidence']['overall']:.0f}% ({rest['confidence']['level']})")
                physio = rest['physiological_data']
                if physio['hr_mean']:
                    print(f"   HR: {physio['hr_mean']:.0f} bpm (drop: {physio['hr_drop_from_pre'] or 0:.0f} bpm)")

    print("\n" + "=" * 60)
