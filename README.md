# Apple Health Nap Detection

A Python tool for detecting daytime naps from Apple Health export data. This project addresses the limitation that Apple Watch and other wearables don't export nap data by analyzing heart rate patterns, step counts, and activity context.

## Why This Exists

Apple Watch tracks sleep but doesn't export nap data to Apple Health. This tool analyzes your exported health data to detect daytime naps using:

- Heart rate drops from recent baseline
- Zero step activity during rest periods
- Context analysis (activity patterns before and after rest)
- Cross-referencing with existing sleep data to avoid duplicates

## Features

- **Rule-based detection**: Identifies naps based on physiological signals and activity patterns
- **Multi-factor confidence scoring**: Assigns confidence levels to detected naps
- **Timezone-aware output**: Displays times in your local timezone (configurable)
- **Flexible date ranges**: Analyze single days or date ranges
- **Configurable parameters**: Adjust detection sensitivity and nap duration thresholds
- **JSON output**: Structured data with confidence scores, HR data, and context

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/apple_health_nap_detection.git
cd apple_health_nap_detection
```

### 2. Set Up Python Environment

```bash
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate
pip install -r requirements.txt
```

### 3. Export Your Apple Health Data

1. Open the **Health** app on your iPhone
2. Tap your profile picture (top right)
3. Scroll down and tap **"Export All Health Data"**
4. Wait for the export to complete (this may take a few minutes)
5. Save the zip file and transfer it to your computer
6. Extract the zip file
7. Copy the `export.xml` file to the `apple_health_export/` folder in this project:

```
apple_health_nap_detection/
└── apple_health_export/
    └── export.xml    <-- Place your file here
```

**Note:** The `apple_health_export/` folder is gitignored to protect your personal health data.

### 4. Run Nap Detection

```bash
# Activate virtual environment (if not already active)
source venv/bin/activate

# Detect naps for a specific date
python detect_naps.py --date 2025-12-17

# Detect naps over a date range
python detect_naps.py --start 2025-12-01 --end 2025-12-15
```

## Usage

### Command Line Options

```bash
python detect_naps.py --help
```

| Option | Description |
|--------|-------------|
| `--date`, `-d` | Analyze a specific date (YYYY-MM-DD) |
| `--start`, `-s` | Start date for range analysis |
| `--end`, `-e` | End date for range analysis |
| `--min-duration` | Minimum nap duration in minutes (default: 15) |
| `--max-duration` | Maximum nap duration in minutes (default: 120) |
| `--min-confidence` | Minimum confidence score to report (default: 50) |
| `--daytime-start` | Start hour for daytime window (default: 10) |
| `--daytime-end` | End hour for daytime window (default: 20) |
| `--output`, `-o` | Output JSON file path (default: detected_naps.json) |
| `--verbose`, `-v` | Enable verbose logging |
| `--quiet`, `-q` | Suppress output except errors |

### Examples

```bash
# Minimum nap duration of 10 minutes
python detect_naps.py --date 2025-12-17 --min-duration 10

# Only show high confidence naps (60%+)
python detect_naps.py --date 2025-12-17 --min-confidence 60

# Analyze a full month
python detect_naps.py --start 2025-12-01 --end 2025-12-31 --min-confidence 60
```

## Configuration

Default settings can be modified in `detect_naps.py` under `DEFAULT_CONFIG`:

| Parameter | Default | Description |
|-----------|---------|-------------|
| `min_nap_duration` | 15 min | Minimum duration to consider as a nap |
| `max_nap_duration` | 120 min | Maximum duration to consider as a nap |
| `daytime_start_hour` | 10 (10 AM) | Start of daytime window |
| `daytime_end_hour` | 20 (8 PM) | End of daytime window |
| `confidence_threshold` | 50 | Minimum confidence score (0-100) |
| `timezone` | Europe/Bucharest | Timezone for output timestamps |

**Important:** Update the `timezone` setting to match your location for accurate time display.

## Project Structure

```
apple_health_nap_detection/
├── src/
│   ├── __init__.py
│   ├── data_loader.py        # Parses Apple Health XML
│   ├── signal_processors.py  # Processes HR, steps, respiratory rate
│   ├── nap_detector.py       # Rule-based detection with context analysis
│   ├── confidence_scorer.py  # Multi-factor confidence scoring
│   └── output_formatter.py   # JSON output formatting
├── apple_health_export/      # Place your export.xml here (gitignored)
├── detect_naps.py            # Main CLI entry point
├── debug_detection.py        # Debug script for troubleshooting
├── requirements.txt          # Python dependencies
└── README.md
```

## Output Format

Results are saved to `detected_naps.json`:

```json
{
  "detection_date": "2025-12-17T14:30:00+02:00",
  "timezone": "Europe/Bucharest",
  "config": { ... },
  "naps": [
    {
      "date": "2025-12-17",
      "start_time": "2025-12-17T14:30:00+02:00",
      "end_time": "2025-12-17T15:15:00+02:00",
      "duration_minutes": 45,
      "confidence_score": 85,
      "heart_rate_data": {
        "baseline_hr": 72,
        "avg_nap_hr": 58,
        "min_hr": 54,
        "hr_drop_percent": 19.4
      },
      "context": {
        "activity_before": "moderate",
        "activity_after": "high",
        "steps_during_nap": 0
      }
    }
  ],
  "summary": {
    "total_naps_detected": 1,
    "total_nap_time_minutes": 45,
    "avg_nap_duration": 45,
    "avg_confidence_score": 85
  }
}
```

## How It Works

The detection algorithm uses multiple signals:

1. **Heart Rate Analysis** - Detects significant drops from your recent baseline
2. **Step Count Analysis** - Identifies periods of zero or minimal activity
3. **Respiratory Rate** - Additional confirmation signal (if available)
4. **Context Analysis** - Examines activity patterns before and after rest
5. **Sleep Data Exclusion** - Prevents counting nighttime sleep as naps
6. **Confidence Scoring** - Filters false positives based on signal strength

## Troubleshooting

### No naps detected

- Verify `export.xml` is in the `apple_health_export/` folder
- Check that you have heart rate and step data for the selected dates
- Try lowering `--min-confidence` threshold
- Reduce `--min-duration` to catch shorter rest periods

### Slow performance

- The export.xml file can be large (1GB+) - initial parsing takes time
- Consider processing smaller date ranges
- Ensure sufficient RAM is available

### Wrong timezone

- Update `timezone` in `DEFAULT_CONFIG` to your location
- Common values: `America/New_York`, `Europe/London`, `Asia/Tokyo`, etc.

## Requirements

- Python 3.7+
- Apple Health export data with heart rate and step count records
- Dependencies: pandas, lxml, numpy, pytz

## Limitations

- Requires consistent heart rate and step data from your wearable
- Detection accuracy depends on data quality and sampling frequency
- May miss very short naps (<10 minutes) or very light rest periods
- Baseline HR calculation requires recent active periods for comparison

## License

MIT License - feel free to use and modify for your own needs.

## Contributing

Contributions are welcome! Feel free to open issues or submit pull requests.
