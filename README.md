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
- **NAP vs REST categorization**: Distinguishes high-likelihood sleep (NAP) from lighter resting periods (REST)
- **Multi-factor confidence scoring**: Assigns confidence levels (HIGH/MEDIUM/LOW) to detected periods
- **Nap signature detection**: Identifies classic "Active → Sleep → Active" patterns
- **Timezone-aware output**: Displays times in your local timezone (configurable)
- **Flexible date ranges**: Analyze single days or date ranges
- **Configurable parameters**: Adjust detection sensitivity and nap duration thresholds
- **Dual output formats**: JSON for detailed data, CSV for easy spreadsheet viewing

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
| `--output`, `-o` | Output file base name without extension (default: detected_naps) |
| `--format` | Output format: `json`, `csv`, or `both` (default: both) |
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

By default, results are saved in both JSON and CSV formats.

### JSON Output (`detected_naps.json`)

```json
{
  "detection_info": {
    "generated_at": "2025-12-17 14:30:00",
    "date_range": "2025-12-17",
    "config": { ... }
  },
  "summary": {
    "total_detections": 3,
    "by_category": { "naps": 2, "rests": 1 },
    "by_confidence": { "high": 2, "medium": 1, "low": 0 },
    "total_nap_minutes": 78.0,
    "total_rest_minutes": 30.0
  },
  "naps": [
    {
      "date": "2025-12-17",
      "start_time": "18:09:00",
      "end_time": "18:58:00",
      "duration_minutes": 49.0,
      "category": "NAP",
      "confidence": {
        "overall": 82.4,
        "level": "HIGH",
        "components": { ... }
      },
      "physiological_data": {
        "hr_mean": 72.5,
        "hr_drop_from_pre": 12.7,
        "steps_during": 0
      },
      "context": {
        "nap_signature": true,
        "has_activity_before": false,
        "has_activity_after": true
      }
    }
  ]
}
```

### CSV Output (`detected_naps.csv`)

Easy to open in Excel or Google Sheets:

```csv
date,start_time,end_time,duration_minutes,category,confidence_score,confidence_level,hr_mean,hr_drop,steps_during,nap_signature,has_activity_before,has_activity_after
2025-12-17,18:09:00,18:58:00,49.0,NAP,82.4,HIGH,72.5,12.7,0,True,False,True
2025-12-17,15:00:00,15:30:00,30.0,REST,68.2,MEDIUM,75.5,7.2,32,False,False,True
```

## NAP vs REST Categories

Detections are categorized as either **NAP** (high likelihood of actual sleep) or **REST** (resting period):

### NAP Criteria (6 total)
1. **Nap signature**: Activity before AND after the rest period
2. **HR drop > 10 bpm**: Significant heart rate decrease from pre-period
3. **HR recovery > 5 bpm**: Heart rate rises after waking up
4. **Duration 20-90 min**: Typical nap length
5. **Time 12:00-17:00**: Prime afternoon nap hours
6. **Stable low HR**: Sustained low heart rate with low variance

### Classification Threshold
- **With good HR recovery** (≥5 bpm rise after): requires **≥3 criteria** → NAP
- **Without HR recovery** (<5 bpm rise): requires **≥4 criteria** → NAP
- Fewer criteria met → REST

This dynamic threshold reduces false positives by requiring stronger evidence when the typical "waking up" signal (HR recovery) is absent.

### REST
- Meets basic detection thresholds but doesn't meet NAP criteria threshold
- Still valuable for body battery calculations and recovery tracking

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
