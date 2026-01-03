# Dark Overlap Calculator

Calculate overlapping darkness periods between your location and DX targets for optimal ham radio operations.

## Features

- **Two overlap periods per day**: Morning (2+ hours) and Evening (minutes)
- **Grid square support**: Enter Maidenhead grid squares or lat/lon coordinates
- **Flexible date ranges**: 7, 10, 14 days, or custom ranges
- **Persistent settings**: Save your home location
- **Export results**: Save calculations to text files
- **Country presets**: Quick selection of 15+ countries

## Installation

### Windows

1. **Clone or download** to `C:\ffgreyline`

2. **Create virtual environment**:
   ```cmd
   cd C:\ffgreyline
   python -m venv venv
   ```

3. **Activate virtual environment**:
   ```cmd
   venv\Scripts\activate
   ```

4. **Install dependencies**:
   ```cmd
   pip install -r requirements.txt
   ```

5. **Run the application**:
   ```cmd
   python dark_overlap_pro_gui.py
   ```

### Linux/Mac

1. **Clone or download** to your preferred directory

2. **Create virtual environment**:
   ```bash
   python3 -m venv venv
   ```

3. **Activate virtual environment**:
   ```bash
   source venv/bin/activate
   ```

4. **Install dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

5. **Run the application**:
   ```bash
   python dark_overlap_pro_gui.py
   ```

## Quick Start

1. **First Run**: Go to Settings tab and configure your home location (name, grid square or lat/lon)
2. **Calculate**: Switch to Calculate tab, select target location or enter grid square
3. **Set Date Range**: Use quick buttons or enter custom dates
4. **Calculate**: Click "Calculate Overlaps" to see results
5. **Export**: Save results to file for logging

## Understanding the Results

### Morning Overlap (Blue)
- Occurs around 10:45-13:00 UTC
- Duration: ~120 minutes
- Target's sunset while you're still dark from previous night
- Best for long-path propagation

### Evening Overlap (Green)
- Occurs around 23:00-23:30 UTC
- Duration: ~15 minutes (decreases over time)
- Your sunset while target is still dark
- Good for short-path operations

## Grid Square Examples

- **North America**: EM50bw (Lucedale, MS), FN20 (New York)
- **Europe**: JO42 (Germany), IO91 (London)
- **Asia**: PM95 (Cambodia), QM05 (Japan)
- **Oceania**: QF22 (Sydney)

## Configuration File

Settings are saved to: `~/.dark_overlap_config.json` (or `%USERPROFILE%\.dark_overlap_config.json` on Windows)

You can manually edit this file if needed:
```json
{
  "home_name": "Lucedale, MS",
  "home_lat": 30.925,
  "home_lon": -88.59,
  "home_grid": "EM50bw",
  "default_days": 10
}
```

## For DX Operations

Use the overlap periods to plan:
- **Nets and skeds**: Schedule when both stations are dark
- **Contest planning**: Know optimal times for specific DX entities
- **Band planning**: Different bands work better during different overlap periods
- **Propagation analysis**: Combine with propagation tools for best results

## License

Free to use for amateur radio operations.

## Author

73 de N4LR