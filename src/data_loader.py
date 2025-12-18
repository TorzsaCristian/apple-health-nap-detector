"""
Data loader for Apple Health export XML files.
Uses iterative parsing for memory efficiency with large files.
"""

import pandas as pd
from lxml import etree
from datetime import datetime
from typing import Dict, List, Tuple, Optional
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


# Record types we need for nap detection
RECORD_TYPES = {
    'heart_rate': 'HKQuantityTypeIdentifierHeartRate',
    'steps': 'HKQuantityTypeIdentifierStepCount',
    'respiratory_rate': 'HKQuantityTypeIdentifierRespiratoryRate',
    'physical_effort': 'HKQuantityTypeIdentifierPhysicalEffort',
    'hrv': 'HKQuantityTypeIdentifierHeartRateVariabilitySDNN',
    'sleep': 'HKCategoryTypeIdentifierSleepAnalysis',
}


def parse_timestamp(timestamp_str: str) -> datetime:
    """Parse Apple Health timestamp format: '2023-04-27 21:08:44 +0200'"""
    # Handle timezone offset format
    return datetime.strptime(timestamp_str, '%Y-%m-%d %H:%M:%S %z')


def load_health_data(
    xml_path: str,
    date_filter: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    progress_callback=None
) -> Dict[str, pd.DataFrame]:
    """
    Load health data from Apple Health export XML.

    Args:
        xml_path: Path to export.xml file
        date_filter: Single date to filter (YYYY-MM-DD)
        start_date: Start of date range (YYYY-MM-DD)
        end_date: End of date range (YYYY-MM-DD)
        progress_callback: Optional callback for progress updates

    Returns:
        Dict with DataFrames for each record type
    """
    logger.info(f"Loading health data from {xml_path}")

    # Initialize data containers
    data = {key: [] for key in RECORD_TYPES.keys()}

    # Parse date filters
    filter_start = None
    filter_end = None

    if date_filter:
        filter_start = datetime.strptime(date_filter, '%Y-%m-%d')
        filter_end = datetime.strptime(date_filter + ' 23:59:59', '%Y-%m-%d %H:%M:%S')
    elif start_date and end_date:
        filter_start = datetime.strptime(start_date, '%Y-%m-%d')
        filter_end = datetime.strptime(end_date + ' 23:59:59', '%Y-%m-%d %H:%M:%S')

    # Create reverse lookup for record types
    type_to_key = {v: k for k, v in RECORD_TYPES.items()}

    # Iterative parsing for memory efficiency
    record_count = 0
    context = etree.iterparse(xml_path, events=('end',), tag='Record')

    for event, elem in context:
        record_type = elem.get('type')

        if record_type in type_to_key:
            key = type_to_key[record_type]

            try:
                start_date_str = elem.get('startDate')
                end_date_str = elem.get('endDate')
                value = elem.get('value')

                start_dt = parse_timestamp(start_date_str)

                # Apply date filter if specified
                if filter_start and filter_end:
                    # Make filter dates timezone-aware using the record's timezone
                    start_naive = start_dt.replace(tzinfo=None)
                    if not (filter_start <= start_naive <= filter_end):
                        elem.clear()
                        continue

                # For sleep records, value is a category string
                if key == 'sleep':
                    data[key].append({
                        'start': start_dt,
                        'end': parse_timestamp(end_date_str) if end_date_str else start_dt,
                        'value': value,
                        'source': elem.get('sourceName', '')
                    })
                else:
                    # Numeric records
                    data[key].append({
                        'timestamp': start_dt,
                        'value': float(value) if value else None,
                        'source': elem.get('sourceName', '')
                    })

                record_count += 1
                if record_count % 100000 == 0:
                    logger.info(f"Processed {record_count} records...")
                    if progress_callback:
                        progress_callback(record_count)

            except (ValueError, TypeError) as e:
                # Skip malformed records
                pass

        # Clear element to free memory
        elem.clear()
        # Also clear parent references
        while elem.getprevious() is not None:
            del elem.getparent()[0]

    logger.info(f"Total records processed: {record_count}")

    # Convert to DataFrames
    dataframes = {}

    for key, records in data.items():
        if records:
            if key == 'sleep':
                df = pd.DataFrame(records)
                df['start'] = pd.to_datetime(df['start'], utc=True)
                df['end'] = pd.to_datetime(df['end'], utc=True)
            else:
                df = pd.DataFrame(records)
                df['timestamp'] = pd.to_datetime(df['timestamp'], utc=True)
                df = df.set_index('timestamp').sort_index()

            dataframes[key] = df
            logger.info(f"Loaded {len(df)} {key} records")
        else:
            dataframes[key] = pd.DataFrame()
            logger.warning(f"No {key} records found")

    return dataframes


def get_sleep_intervals(sleep_df: pd.DataFrame) -> List[Tuple[datetime, datetime]]:
    """
    Extract sleep intervals from sleep analysis data.

    Returns list of (start, end) tuples for all recorded sleep periods.
    """
    if sleep_df.empty:
        return []

    intervals = []
    for _, row in sleep_df.iterrows():
        intervals.append((row['start'], row['end']))

    # Sort by start time
    intervals.sort(key=lambda x: x[0])

    # Merge overlapping intervals
    merged = []
    for start, end in intervals:
        if merged and start <= merged[-1][1]:
            # Extend the previous interval
            merged[-1] = (merged[-1][0], max(merged[-1][1], end))
        else:
            merged.append((start, end))

    return merged


def load_data_for_date(xml_path: str, date: str) -> Dict[str, pd.DataFrame]:
    """Convenience function to load data for a specific date."""
    return load_health_data(xml_path, date_filter=date)


def load_data_for_range(xml_path: str, start: str, end: str) -> Dict[str, pd.DataFrame]:
    """Convenience function to load data for a date range."""
    return load_health_data(xml_path, start_date=start, end_date=end)


if __name__ == '__main__':
    # Test loading
    import sys

    xml_path = sys.argv[1] if len(sys.argv) > 1 else 'apple_health_export/export.xml'
    data = load_health_data(xml_path)

    for key, df in data.items():
        print(f"{key}: {len(df)} records")
        if not df.empty:
            print(f"  Date range: {df.index.min()} to {df.index.max()}" if hasattr(df, 'index') and hasattr(df.index, 'min') else "")
