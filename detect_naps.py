#!/usr/bin/env python3
"""
Nap Detection from Apple Health Data

Detects daytime naps from Apple Health export data using physiological signals
(heart rate drop, zero steps, low physical effort, respiratory rate changes).

Usage:
    python detect_naps.py                           # Analyze all data
    python detect_naps.py --date 2024-06-15         # Analyze specific date
    python detect_naps.py --start 2024-06-01 --end 2024-06-30  # Date range
"""

import argparse
import logging
import sys
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent))

from src.data_loader import load_health_data, get_sleep_intervals
from src.signal_processors import process_all_signals
from src.nap_detector import detect_naps
from src.confidence_scorer import score_naps
from src.output_formatter import format_results, save_results, save_csv, print_summary

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    datefmt='%H:%M:%S'
)
logger = logging.getLogger(__name__)


# Default configuration
DEFAULT_CONFIG = {
    'min_nap_duration': 15,      # minutes
    'max_nap_duration': 120,     # minutes
    'daytime_start_hour': 10,    # 10 AM
    'daytime_end_hour': 20,      # 8 PM
    'hr_drop_threshold': 5,      # bpm below baseline
    'effort_threshold': 1.5,     # kcal/hr/kg
    'confidence_threshold': 50,  # minimum to report
    'context_window': 30,        # minutes before/after
    'resample_interval': '1min',
    'steps_resample_interval': '5min',
    'timezone': 'Europe/Bucharest',  # Local timezone for display
}


def parse_args():
    """Parse command line arguments."""
    parser = argparse.ArgumentParser(
        description='Detect naps from Apple Health export data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    python detect_naps.py                           # Analyze all data
    python detect_naps.py --date 2024-06-15         # Specific date
    python detect_naps.py --start 2024-06-01 --end 2024-06-30
    python detect_naps.py --min-confidence 60       # Only high confidence
        """
    )

    parser.add_argument(
        '--xml',
        default='apple_health_export/export.xml',
        help='Path to Apple Health export.xml file'
    )
    parser.add_argument(
        '--output', '-o',
        default='detected_naps',
        help='Output file base name (without extension)'
    )
    parser.add_argument(
        '--format',
        choices=['json', 'csv', 'both'],
        default='both',
        help='Output format: json, csv, or both (default: both)'
    )
    parser.add_argument(
        '--date', '-d',
        help='Analyze specific date (YYYY-MM-DD)'
    )
    parser.add_argument(
        '--start', '-s',
        help='Start date for range (YYYY-MM-DD)'
    )
    parser.add_argument(
        '--end', '-e',
        help='End date for range (YYYY-MM-DD)'
    )
    parser.add_argument(
        '--min-duration',
        type=int,
        default=DEFAULT_CONFIG['min_nap_duration'],
        help=f"Minimum nap duration in minutes (default: {DEFAULT_CONFIG['min_nap_duration']})"
    )
    parser.add_argument(
        '--max-duration',
        type=int,
        default=DEFAULT_CONFIG['max_nap_duration'],
        help=f"Maximum nap duration in minutes (default: {DEFAULT_CONFIG['max_nap_duration']})"
    )
    parser.add_argument(
        '--min-confidence',
        type=float,
        default=DEFAULT_CONFIG['confidence_threshold'],
        help=f"Minimum confidence score to report (default: {DEFAULT_CONFIG['confidence_threshold']})"
    )
    parser.add_argument(
        '--daytime-start',
        type=int,
        default=DEFAULT_CONFIG['daytime_start_hour'],
        help=f"Start hour for daytime (default: {DEFAULT_CONFIG['daytime_start_hour']})"
    )
    parser.add_argument(
        '--daytime-end',
        type=int,
        default=DEFAULT_CONFIG['daytime_end_hour'],
        help=f"End hour for daytime (default: {DEFAULT_CONFIG['daytime_end_hour']})"
    )
    parser.add_argument(
        '--verbose', '-v',
        action='store_true',
        help='Enable verbose logging'
    )
    parser.add_argument(
        '--quiet', '-q',
        action='store_true',
        help='Suppress console output except errors'
    )

    return parser.parse_args()


def main():
    """Main entry point."""
    args = parse_args()

    # Configure logging level
    if args.verbose:
        logging.getLogger().setLevel(logging.DEBUG)
    elif args.quiet:
        logging.getLogger().setLevel(logging.ERROR)

    # Validate arguments
    if args.start and not args.end:
        logger.error("--start requires --end")
        sys.exit(1)
    if args.end and not args.start:
        logger.error("--end requires --start")
        sys.exit(1)
    if args.date and (args.start or args.end):
        logger.error("Cannot use --date with --start/--end")
        sys.exit(1)

    # Check if XML file exists
    xml_path = Path(args.xml)
    if not xml_path.exists():
        logger.error(f"XML file not found: {xml_path}")
        sys.exit(1)

    # Build configuration
    config = DEFAULT_CONFIG.copy()
    config['min_nap_duration'] = args.min_duration
    config['max_nap_duration'] = args.max_duration
    config['confidence_threshold'] = args.min_confidence
    config['daytime_start_hour'] = args.daytime_start
    config['daytime_end_hour'] = args.daytime_end

    logger.info("=" * 60)
    logger.info("NAP DETECTION FROM APPLE HEALTH DATA")
    logger.info("=" * 60)

    # Step 1: Load data
    logger.info("Step 1/5: Loading health data from XML...")
    data = load_health_data(
        str(xml_path),
        date_filter=args.date,
        start_date=args.start,
        end_date=args.end
    )

    if all(df.empty for df in data.values()):
        logger.error("No health data found for the specified date range")
        sys.exit(1)

    # Step 2: Get sleep intervals for exclusion
    logger.info("Step 2/5: Extracting known sleep intervals...")
    sleep_df = data.get('sleep')
    sleep_intervals = get_sleep_intervals(sleep_df) if sleep_df is not None and not sleep_df.empty else []
    logger.info(f"Found {len(sleep_intervals)} sleep intervals to exclude")

    # Step 3: Process signals
    logger.info("Step 3/5: Processing physiological signals...")
    aligned_df = process_all_signals(data, config)

    if aligned_df.empty:
        logger.error("No signal data available after processing")
        sys.exit(1)

    logger.info(f"Aligned data: {len(aligned_df)} time points")

    # Step 4: Detect naps
    logger.info("Step 4/5: Detecting naps...")
    candidates = detect_naps(aligned_df, sleep_intervals, config)
    logger.info(f"Found {len(candidates)} candidate naps")

    # Step 5: Score and filter naps
    logger.info("Step 5/5: Scoring naps...")
    scored_naps = score_naps(candidates, min_confidence=config['confidence_threshold'])
    logger.info(f"After confidence filtering: {len(scored_naps)} naps")

    # Format and save results
    results = format_results(
        scored_naps,
        config,
        date_filter=args.date,
        start_date=args.start,
        end_date=args.end
    )

    # Save results based on format
    output_base = args.output
    if args.format in ('json', 'both'):
        json_path = f"{output_base}.json"
        save_results(results, json_path)
        logger.info(f"JSON results saved to: {json_path}")

    if args.format in ('csv', 'both'):
        csv_path = f"{output_base}.csv"
        save_csv(results, csv_path)
        logger.info(f"CSV results saved to: {csv_path}")

    # Print summary
    if not args.quiet:
        print_summary(results)

    return 0


if __name__ == '__main__':
    sys.exit(main())
