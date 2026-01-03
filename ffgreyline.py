#!/usr/bin/env python3
"""
Dark Overlap Calculator - Professional Flet GUI
Calculate overlapping dark periods between two locations with customizable settings
"""

import flet as ft
import math
import json
import os
from datetime import datetime, timedelta, timezone

# Maidenhead Grid Square Converter
class GridSquare:
    """Convert between lat/lon and Maidenhead grid squares"""
    
    @staticmethod
    def to_latlon(grid):
        """Convert grid square to lat/lon (center of square)"""
        grid = grid.upper()
        if len(grid) < 4:
            return None, None
        
        lon = (ord(grid[0]) - ord('A')) * 20 - 180
        lat = (ord(grid[1]) - ord('A')) * 10 - 90
        lon += (ord(grid[2]) - ord('0')) * 2
        lat += (ord(grid[3]) - ord('0')) * 1
        
        if len(grid) >= 6:
            lon += (ord(grid[4]) - ord('A')) * 5/60
            lat += (ord(grid[5]) - ord('A')) * 2.5/60
        else:
            lon += 1  # Center of square
            lat += 0.5
        
        return lat, lon
    
    @staticmethod
    def from_latlon(lat, lon):
        """Convert lat/lon to 6-character grid square"""
        adj_lat = lat + 90
        adj_lon = lon + 180
        
        field_lon = chr(int(adj_lon / 20) + ord('A'))
        field_lat = chr(int(adj_lat / 10) + ord('A'))
        
        square_lon = str(int((adj_lon % 20) / 2))
        square_lat = str(int((adj_lat % 10) / 1))
        
        subsq_lon = chr(int((adj_lon - int(adj_lon / 2) * 2) / (5/60)) + ord('A'))
        subsq_lat = chr(int((adj_lat - int(adj_lat / 1) * 1) / (2.5/60)) + ord('A'))
        
        return f"{field_lon}{field_lat}{square_lon}{square_lat}{subsq_lon}{subsq_lat}"


class DarkOverlapCalculator:
    """Core calculation engine for sunrise/sunset and overlaps"""
    
    @staticmethod
    def julian_day(date):
        """Calculate Julian Day Number"""
        a = (14 - date.month) // 12
        y = date.year + 4800 - a
        m = date.month + 12 * a - 3
        jdn = date.day + (153 * m + 2) // 5 + 365 * y + y // 4 - y // 100 + y // 400 - 32045
        return jdn + (date.hour - 12) / 24

    @staticmethod
    def calculate_sunrise_sunset(date, lat, lon):
        """Calculate sunrise and sunset times in UTC"""
        jd = DarkOverlapCalculator.julian_day(date)
        n = jd - 2451545.0 + 0.0008
        j_star = n - lon / 360
        
        m = (357.5291 + 0.98560028 * j_star) % 360
        c = 1.9148 * math.sin(math.radians(m)) + 0.0200 * math.sin(math.radians(2 * m)) + 0.0003 * math.sin(math.radians(3 * m))
        lambda_sun = (m + c + 180 + 102.9372) % 360
        j_transit = 2451545.0 + j_star + 0.0053 * math.sin(math.radians(m)) - 0.0069 * math.sin(math.radians(2 * lambda_sun))
        
        declination = math.asin(math.sin(math.radians(lambda_sun)) * math.sin(math.radians(23.44)))
        
        lat_rad = math.radians(lat)
        cos_omega = (math.cos(math.radians(90.833)) - math.sin(lat_rad) * math.sin(declination)) / (math.cos(lat_rad) * math.cos(declination))
        
        if cos_omega > 1 or cos_omega < -1:
            return None, None
        
        omega = math.degrees(math.acos(cos_omega))
        
        j_rise = j_transit - omega / 360
        j_set = j_transit + omega / 360
        
        def jd_to_datetime(jd):
            jd = jd + 0.5
            z = int(jd)
            f = jd - z
            
            if z < 2299161:
                a = z
            else:
                alpha = int((z - 1867216.25) / 36524.25)
                a = z + 1 + alpha - alpha // 4
            
            b = a + 1524
            c = int((b - 122.1) / 365.25)
            d = int(365.25 * c)
            e = int((b - d) / 30.6001)
            
            day = b - d - int(30.6001 * e) + f
            month = e - 1 if e < 14 else e - 13
            year = c - 4716 if month > 2 else c - 4715
            
            hours = (day - int(day)) * 24
            minutes = (hours - int(hours)) * 60
            seconds = (minutes - int(minutes)) * 60
            
            return datetime(int(year), int(month), int(day), int(hours), int(minutes), int(seconds), tzinfo=timezone.utc)
        
        sunrise = jd_to_datetime(j_rise)
        sunset = jd_to_datetime(j_set)
        
        return sunrise, sunset


class DarkOverlapApp:
    """Flet GUI Application"""
    
    def __init__(self, page: ft.Page):
        self.page = page
        self.page.title = "FFGreyline - Dark Overlap Calculator"
        self.page.theme_mode = ft.ThemeMode.DARK
        self.page.padding = 20
        # Use new window properties
        if hasattr(self.page, 'window'):
            self.page.window.width = 1600
            self.page.window.height = 750
        else:
            # Fallback for older Flet versions
            self.page.window_width = 1600
            self.page.window_height = 750
        
        # Config file
        self.config_file = os.path.expanduser("~/.dark_overlap_config.json")
        self.config = self.load_config()
        
        # Preset locations
        self.country_presets = {
            "United States": {"lat": 39.8283, "lon": -98.5795},
            "Cambodia": {"lat": 11.562, "lon": 104.916},
            "Japan": {"lat": 36.2048, "lon": 138.2529},
            "United Kingdom": {"lat": 55.3781, "lon": -3.4360},
            "Germany": {"lat": 51.1657, "lon": 10.4515},
            "Australia": {"lat": -25.2744, "lon": 133.7751},
            "Brazil": {"lat": -14.2350, "lon": -51.9253},
            "Russia": {"lat": 61.5240, "lon": 105.3188},
            "China": {"lat": 35.8617, "lon": 104.1954},
            "India": {"lat": 20.5937, "lon": 78.9629},
            "Canada": {"lat": 56.1304, "lon": -106.3468},
            "Mexico": {"lat": 23.6345, "lon": -102.5528},
            "France": {"lat": 46.2276, "lon": 2.2137},
            "Italy": {"lat": 41.8719, "lon": 12.5674},
            "Spain": {"lat": 40.4637, "lon": -3.7492},
        }
        
        self.calc = DarkOverlapCalculator()
        self.grid_converter = GridSquare()
        self.results_data = []
        
        self.setup_ui()

    def load_config(self):
        """Load configuration from file"""
        default_config = {
            "home_name": "Lucedale, MS",
            "home_lat": 30.925,
            "home_lon": -88.590,
            "home_grid": "EM50bw",
            "default_days": 10
        }
        
        if os.path.exists(self.config_file):
            try:
                with open(self.config_file, 'r') as f:
                    loaded = json.load(f)
                    default_config.update(loaded)
            except:
                pass
        
        return default_config

    def save_config(self):
        """Save configuration to file"""
        try:
            with open(self.config_file, 'w') as f:
                json.dump(self.config, f, indent=2)
            return True
        except:
            return False

    def setup_ui(self):
        """Setup the user interface"""
        
        # Create content
        self.calc_content = self.create_calculate_tab()
        self.settings_content = self.create_settings_tab()
        
        # Navigation buttons with cool icons
        self.calc_button = ft.ElevatedButton(
            content=ft.Row([
                ft.Icon(name=ft.icons.DARK_MODE if hasattr(ft.icons, 'DARK_MODE') else ft.icons.BRIGHTNESS_3, size=20),
                ft.Text("Calculate", size=16),
            ], tight=True, spacing=8),
            on_click=lambda _: self.show_tab(0),
            style=ft.ButtonStyle(bgcolor=ft.colors.BLUE_700),
            width=180,
            height=50,
        )
        self.settings_button = ft.ElevatedButton(
            content=ft.Row([
                ft.Icon(name=ft.icons.SETTINGS, size=20),
                ft.Text("Settings", size=16),
            ], tight=True, spacing=8),
            on_click=lambda _: self.show_tab(1),
            style=ft.ButtonStyle(bgcolor=ft.colors.BLUE_GREY_700),
            width=180,
            height=50,
        )
        
        nav_bar = ft.Row([
            self.calc_button,
            self.settings_button,
        ], spacing=10)
        
        # Content container
        self.content_container = ft.Container(
            content=self.calc_content,
            expand=True,
        )
        
        # Main layout
        self.page.add(
            ft.Column([
                ft.Container(nav_bar, padding=10, bgcolor=ft.colors.BLUE_GREY_900),
                self.content_container,
            ], expand=True, spacing=0)
        )
        
        # Attach event handlers AFTER controls are added to page
        self.attach_calculate_handlers()
        self.attach_settings_handlers()
    
    def show_tab(self, index):
        """Switch between tabs"""
        if index == 0:
            self.content_container.content = self.calc_content
            self.calc_button.style = ft.ButtonStyle(bgcolor=ft.colors.BLUE_700)
            self.settings_button.style = ft.ButtonStyle(bgcolor=ft.colors.BLUE_GREY_700)
        else:
            self.content_container.content = self.settings_content
            self.calc_button.style = ft.ButtonStyle(bgcolor=ft.colors.BLUE_GREY_700)
            self.settings_button.style = ft.ButtonStyle(bgcolor=ft.colors.BLUE_700)
        self.content_container.update()
        self.page.update()

    def create_calculate_tab(self):
        """Create the main calculation tab"""
        
        # Title - spider integrated into header as one centered unit
        title = ft.Container(
            content=ft.Row([
                ft.Icon(name=ft.icons.NIGHTLIGHT_ROUND if hasattr(ft.icons, 'NIGHTLIGHT_ROUND') else ft.icons.BRIGHTNESS_3, size=32, color=ft.colors.AMBER_400),
                ft.Column([
                    ft.Text("FFGreyline  Dark Overlap Calculator", size=24, weight=ft.FontWeight.BOLD, color=ft.colors.BLUE_400),
                    ft.Text("Find simultaneous darkness periods for DX operations • In honor of K2FF", 
                           size=12, color=ft.colors.GREY_400),
                ], spacing=2),
                ft.Image(
                    src="k2ff_spider.png",
                    width=90,
                    height=60,
                    fit=ft.ImageFit.CONTAIN,
                    tooltip="K2FF - The DX Spider",
                ),
            ], spacing=15, alignment=ft.MainAxisAlignment.CENTER),
            padding=10,
            margin=ft.margin.only(bottom=10),
        )
        
        # Location 1 (Home/User Location)
        self.loc1_name = ft.TextField(
            label="Your Location Name",
            value=self.config.get('home_name', 'Lucedale, MS'),
            width=300,
            read_only=True,
            bgcolor=ft.colors.BLUE_GREY_900
        )
        
        self.loc1_grid = ft.TextField(
            label="Your Grid Square",
            value=self.config.get('home_grid', 'EM50bw'),
            width=200,
            read_only=True,
            bgcolor=ft.colors.BLUE_GREY_900
        )
        
        self.loc1_coords = ft.Text(
            f"📍 {self.config.get('home_lat', 30.925):.4f}°, {self.config.get('home_lon', -88.590):.4f}°",
            size=12,
            color=ft.colors.GREY_500
        )
        
        # Location 2 (Target Location)
        self.loc2_preset = ft.Dropdown(
            label="Target Country/Region",
            hint_text="Select a country...",
            options=[ft.dropdown.Option(key) for key in sorted(self.country_presets.keys())],
            width=300,
        )
        
        self.loc2_grid = ft.TextField(
            label="Or Enter Grid Square",
            hint_text="e.g., JO42ab, PM95, QF22",
            width=200,
        )
        
        self.loc2_name = ft.TextField(
            label="Target Name (optional)",
            hint_text="Auto-filled from country/grid",
            width=300
        )
        
        self.loc2_lat = ft.TextField(
            label="Latitude",
            hint_text="Auto-filled",
            value="",
            width=150,
            keyboard_type=ft.KeyboardType.NUMBER,
            read_only=True,
            bgcolor=ft.colors.GREY_900
        )
        
        self.loc2_lon = ft.TextField(
            label="Longitude",
            hint_text="Auto-filled",
            value="",
            width=150,
            keyboard_type=ft.KeyboardType.NUMBER,
            read_only=True,
            bgcolor=ft.colors.GREY_900
        )
        
        # Date Range
        today = datetime.now()
        default_end = today + timedelta(days=self.config.get('default_days', 10))
        
        self.start_date = ft.TextField(
            label="Start Date",
            value=today.strftime("%Y-%m-%d"),
            width=150,
            hint_text="YYYY-MM-DD"
        )
        
        self.end_date = ft.TextField(
            label="End Date",
            value=default_end.strftime("%Y-%m-%d"),
            width=150,
            hint_text="YYYY-MM-DD"
        )
        
        quick_buttons = ft.Row([
            ft.ElevatedButton(
                content=ft.Row([ft.Icon(name=ft.icons.TODAY, size=16), ft.Text("+7d")], tight=True, spacing=5),
                on_click=lambda _: self.set_quick_range(7), 
                height=40
            ),
            ft.ElevatedButton(
                content=ft.Row([ft.Icon(name=ft.icons.TODAY, size=16), ft.Text("+10d")], tight=True, spacing=5),
                on_click=lambda _: self.set_quick_range(10), 
                height=40
            ),
            ft.ElevatedButton(
                content=ft.Row([ft.Icon(name=ft.icons.TODAY, size=16), ft.Text("+14d")], tight=True, spacing=5),
                on_click=lambda _: self.set_quick_range(14), 
                height=40
            ),
            ft.ElevatedButton(
                content=ft.Row([ft.Icon(name=ft.icons.CALENDAR_MONTH, size=16), ft.Text("Month")], tight=True, spacing=5),
                on_click=lambda _: self.set_month_range(), 
                height=40
            ),
        ], spacing=10)
        
        # Calculate Button
        calc_button = ft.ElevatedButton(
            content=ft.Row([
                ft.Icon(name=ft.icons.PLAY_ARROW, size=20),
                ft.Text("Calculate Overlaps", size=16),
            ], tight=True, spacing=8),
            on_click=self.calculate,
            style=ft.ButtonStyle(
                color=ft.colors.WHITE,
                bgcolor=ft.colors.BLUE_700,
            ),
            height=50,
            width=220
        )
        
        # Export Button
        export_button = ft.ElevatedButton(
            content=ft.Row([
                ft.Icon(name=ft.icons.SAVE_ALT, size=20),
                ft.Text("Export Results", size=16),
            ], tight=True, spacing=8),
            on_click=self.export_results,
            style=ft.ButtonStyle(
                color=ft.colors.WHITE,
                bgcolor=ft.colors.GREEN_700,
            ),
            height=50,
            width=220
        )
        
        # Status
        self.status_text = ft.Text("", size=14, weight=ft.FontWeight.BOLD)
        
        # Results Container
        self.results_container = ft.Column(
            spacing=5,
            scroll=ft.ScrollMode.AUTO,
            height=400,
        )
        
        # Layout - uniform box heights and better width distribution
        return ft.Container(
            content=ft.Column([
                title,
                
                # Top row: Home and Target locations - SAME HEIGHT, proper widths
                ft.Row([
                    # Home Location (left) - narrower
                    ft.Container(
                        content=ft.Column([
                            ft.Row([
                                ft.Icon(name=ft.icons.HOME, size=20, color=ft.colors.BLUE_300),
                                ft.Text("Your Location", size=16, weight=ft.FontWeight.BOLD, color=ft.colors.BLUE_300),
                            ], spacing=8),
                            ft.Text("Configure in Settings tab", size=11, color=ft.colors.GREY_500, italic=True),
                            ft.Row([
                                self.loc1_name,
                                self.loc1_grid,
                            ], spacing=10),
                            self.loc1_coords,
                        ], spacing=6),  # Reduced from 8 to 6
                        padding=15,
                        bgcolor=ft.colors.BLUE_GREY_900,
                        border_radius=10,
                        width=550,  # Fixed width to match Date Range below
                        height=180,
                    ),
                    
                    # Target Location (right) - narrower to match Calculate/Export
                    ft.Container(
                        content=ft.Column([
                            ft.Row([
                                ft.Icon(name=ft.icons.LOCATION_ON, size=20, color=ft.colors.GREEN_300),
                                ft.Text("Target Location (DX)", size=16, weight=ft.FontWeight.BOLD, color=ft.colors.GREEN_300),
                            ], spacing=8),
                            ft.Text("Select country OR grid square", size=11, color=ft.colors.GREY_500, italic=True),
                            ft.Row([self.loc2_preset, self.loc2_grid], spacing=10, wrap=True),
                            ft.Row([self.loc2_lat, self.loc2_lon], spacing=10),
                        ], spacing=8),
                        padding=15,
                        bgcolor=ft.colors.BLUE_GREY_900,
                        border_radius=10,
                        width=550,  # Fixed width to match Actions below
                        height=180,
                    ),
                ], spacing=15),
                
                # Bottom row: Date Range and Actions - SAME HEIGHT, match widths above
                ft.Row([
                    # Date Range (left) - same width as Home Location
                    ft.Container(
                        content=ft.Column([
                            ft.Row([
                                ft.Icon(name=ft.icons.DATE_RANGE, size=20, color=ft.colors.AMBER_300),
                                ft.Text("Date Range", size=16, weight=ft.FontWeight.BOLD, color=ft.colors.AMBER_300),
                            ], spacing=8),
                            ft.Row([self.start_date, self.end_date], spacing=10),
                            quick_buttons,
                        ], spacing=8),
                        padding=15,
                        bgcolor=ft.colors.BLUE_GREY_900,
                        border_radius=10,
                        width=550,  # Matches Home Location above
                        height=140,
                    ),
                    
                    # Action Buttons (right) - same width as Target Location
                    ft.Container(
                        content=ft.Column([
                            calc_button,
                            export_button,
                        ], spacing=10, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                        padding=15,
                        bgcolor=ft.colors.BLUE_GREY_900,
                        border_radius=10,
                        width=550,  # Matches Target Location above
                        height=140,
                    ),
                ], spacing=15),
                
                # Status
                ft.Container(
                    content=self.status_text,
                    alignment=ft.alignment.center,
                ),
                
                # Results
                ft.Divider(height=5, color=ft.colors.BLUE_700),
                ft.Row([
                    ft.Icon(name=ft.icons.TABLE_CHART, size=18, color=ft.colors.AMBER_400),
                    ft.Text("Results", size=16, weight=ft.FontWeight.BOLD, color=ft.colors.AMBER_400),
                ], spacing=8),
                self.results_container,
                
            ], spacing=12, scroll=ft.ScrollMode.AUTO),
            padding=15,
        )
    
    def attach_calculate_handlers(self):
        """Attach event handlers after UI is created - needed for Flet compatibility"""
        self.loc2_preset.on_change = self.on_target_preset_change
        self.loc2_grid.on_change = self.on_target_grid_change

    def create_settings_tab(self):
        """Create the settings tab"""
        
        # Settings fields
        self.settings_name = ft.TextField(
            label="Home Location Name",
            value=self.config.get('home_name', 'Lucedale, MS'),
            width=300
        )
        
        self.settings_grid = ft.TextField(
            label="Home Grid Square",
            value=self.config.get('home_grid', 'EM50bw'),
            width=200,
        )
        
        self.settings_lat = ft.TextField(
            label="Latitude",
            value=str(self.config.get('home_lat', 30.925)),
            width=200,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        
        self.settings_lon = ft.TextField(
            label="Longitude",
            value=str(self.config.get('home_lon', -88.590)),
            width=200,
            keyboard_type=ft.KeyboardType.NUMBER,
        )
        
        self.settings_days = ft.TextField(
            label="Default Days Range",
            value=str(self.config.get('default_days', 10)),
            width=150,
            keyboard_type=ft.KeyboardType.NUMBER
        )
        
        # Save button
        save_button = ft.ElevatedButton(
            content=ft.Row([
                ft.Icon(name=ft.icons.SAVE, size=20),
                ft.Text("Save Settings", size=16),
            ], tight=True, spacing=8),
            on_click=self.save_settings,
            style=ft.ButtonStyle(
                color=ft.colors.WHITE,
                bgcolor=ft.colors.BLUE_700,
            ),
            height=50,
            width=220
        )
        
        self.settings_status = ft.Text("", size=14)
        
        return ft.Container(
            content=ft.Column([
                ft.Text("⚙️ Settings", size=28, weight=ft.FontWeight.BOLD, color=ft.colors.BLUE_400),
                ft.Text("Configure your home location and preferences", size=14, color=ft.colors.GREY_400),
                ft.Divider(height=30),
                
                ft.Container(
                    content=ft.Column([
                        ft.Text("Home Location", size=20, weight=ft.FontWeight.BOLD, color=ft.colors.AMBER_300),
                        self.settings_name,
                        ft.Row([
                            ft.Column([
                                ft.Text("Option 1: Enter Grid Square", size=14, color=ft.colors.GREY_400),
                                self.settings_grid,
                            ]),
                            ft.Column([
                                ft.Text("Option 2: Enter Coordinates", size=14, color=ft.colors.GREY_400),
                                ft.Row([self.settings_lat, self.settings_lon], spacing=10),
                            ]),
                        ], spacing=30),
                    ]),
                    padding=15,
                    bgcolor=ft.colors.BLUE_GREY_900,
                    border_radius=10,
                ),
                
                ft.Container(
                    content=ft.Column([
                        ft.Text("Preferences", size=20, weight=ft.FontWeight.BOLD, color=ft.colors.AMBER_300),
                        self.settings_days,
                        ft.Text("Default number of days for date range calculations", size=12, color=ft.colors.GREY_500),
                    ]),
                    padding=15,
                    bgcolor=ft.colors.BLUE_GREY_900,
                    border_radius=10,
                ),
                
                save_button,
                self.settings_status,
                
            ], spacing=20),
            padding=20,
        )
    
    def attach_settings_handlers(self):
        """Attach event handlers for settings tab - needed for Flet compatibility"""
        self.settings_grid.on_change = self.on_settings_grid_change
        self.settings_lat.on_change = self.on_settings_latlon_change
        self.settings_lon.on_change = self.on_settings_latlon_change

    def on_settings_grid_change(self, e):
        """Update lat/lon when grid square changes in settings"""
        grid = e.control.value.strip()
        if len(grid) >= 4:
            lat, lon = self.grid_converter.to_latlon(grid)
            if lat and lon:
                self.settings_lat.value = f"{lat:.4f}"
                self.settings_lon.value = f"{lon:.4f}"
                self.page.update()

    def on_settings_latlon_change(self, e):
        """Update grid square when lat/lon changes in settings"""
        try:
            lat = float(self.settings_lat.value)
            lon = float(self.settings_lon.value)
            grid = self.grid_converter.from_latlon(lat, lon)
            self.settings_grid.value = grid
            self.page.update()
        except:
            pass

    def on_target_preset_change(self, e):
        """Handle target country preset selection"""
        print(f"DEBUG: on_target_preset_change called with value: {e.control.value}")  # Debug
        country = e.control.value
        if country in self.country_presets:
            coords = self.country_presets[country]
            self.loc2_lat.value = str(coords['lat'])
            self.loc2_lon.value = str(coords['lon'])
            self.loc2_name.value = country  # Auto-fill name
            grid = self.grid_converter.from_latlon(coords['lat'], coords['lon'])
            self.loc2_grid.value = grid
            
            print(f"DEBUG: Set lat={self.loc2_lat.value}, lon={self.loc2_lon.value}, grid={grid}")  # Debug
            
            # Show confirmation
            self.status_text.value = f"✓ Selected {country} at {grid}"
            self.status_text.color = ft.colors.GREEN_400
            
            self.page.update()
        else:
            print(f"DEBUG: Country {country} not found in presets")  # Debug

    def on_target_grid_change(self, e):
        """Handle target grid square input"""
        grid = e.control.value.strip().upper()
        if len(grid) >= 4:
            lat, lon = self.grid_converter.to_latlon(grid)
            if lat and lon:
                self.loc2_lat.value = f"{lat:.4f}"
                self.loc2_lon.value = f"{lon:.4f}"
                if not self.loc2_name.value:  # Auto-fill if empty
                    self.loc2_name.value = grid
                self.loc2_preset.value = None
                
                # Show confirmation
                self.status_text.value = f"✓ Grid square {grid} → {lat:.4f}°, {lon:.4f}°"
                self.status_text.color = ft.colors.GREEN_400
                
                self.page.update()

    def set_quick_range(self, days):
        """Set quick date range"""
        today = datetime.now()
        end = today + timedelta(days=days)
        self.start_date.value = today.strftime("%Y-%m-%d")
        self.end_date.value = end.strftime("%Y-%m-%d")
        self.page.update()

    def set_month_range(self):
        """Set date range to current month"""
        today = datetime.now()
        start = datetime(today.year, today.month, 1)
        if today.month == 12:
            end = datetime(today.year + 1, 1, 1) - timedelta(days=1)
        else:
            end = datetime(today.year, today.month + 1, 1) - timedelta(days=1)
        
        self.start_date.value = start.strftime("%Y-%m-%d")
        self.end_date.value = end.strftime("%Y-%m-%d")
        self.page.update()

    def save_settings(self, e):
        """Save settings to config file"""
        try:
            self.config['home_name'] = self.settings_name.value
            self.config['home_grid'] = self.settings_grid.value
            self.config['home_lat'] = float(self.settings_lat.value)
            self.config['home_lon'] = float(self.settings_lon.value)
            self.config['default_days'] = int(self.settings_days.value)
            
            if self.save_config():
                # Update main tab
                self.loc1_name.value = self.config['home_name']
                self.loc1_grid.value = self.config['home_grid']
                self.loc1_coords.value = f"📍 {self.config['home_lat']:.4f}°, {self.config['home_lon']:.4f}°"
                
                self.settings_status.value = f"✓ Settings saved! Home: {self.config['home_name']} ({self.config['home_grid']})"
                self.settings_status.color = ft.colors.GREEN_400
            else:
                self.settings_status.value = "❌ Failed to save settings"
                self.settings_status.color = ft.colors.RED_400
        except Exception as ex:
            self.settings_status.value = f"❌ Error: {str(ex)}"
            self.settings_status.color = ft.colors.RED_400
        
        self.page.update()

    def calculate(self, e):
        """Calculate overlaps and display results"""
        try:
            # Validate inputs
            if not self.loc2_lat.value or not self.loc2_lon.value or self.loc2_lat.value == "" or self.loc2_lon.value == "":
                self.status_text.value = "❌ Please select a country OR enter a grid square in Target Location"
                self.status_text.color = ft.colors.RED_400
                self.page.update()
                return
            
            # Get locations
            loc1_name = self.config['home_name']
            loc1_lat = self.config['home_lat']
            loc1_lon = self.config['home_lon']
            
            # Use whatever name is available - preset, grid, or custom
            loc2_name = self.loc2_name.value or self.loc2_preset.value or self.loc2_grid.value or "Target"
            loc2_lat = float(self.loc2_lat.value)
            loc2_lon = float(self.loc2_lon.value)
            
            # Parse dates
            start = datetime.strptime(self.start_date.value, "%Y-%m-%d")
            end = datetime.strptime(self.end_date.value, "%Y-%m-%d")
            
            if end < start:
                self.status_text.value = "❌ End date must be after start date"
                self.status_text.color = ft.colors.RED_400
                self.page.update()
                return
            
            # Calculate sun times for date range
            sun_times = {}
            current = start - timedelta(days=1)  # Need day before for overlaps
            while current <= end + timedelta(days=1):  # Need day after too
                date_key = current.strftime('%Y-%m-%d')
                date_calc = datetime(current.year, current.month, current.day, 12, 0, 0, tzinfo=timezone.utc)
                
                loc1_sunrise, loc1_sunset = self.calc.calculate_sunrise_sunset(date_calc, loc1_lat, loc1_lon)
                loc2_sunrise, loc2_sunset = self.calc.calculate_sunrise_sunset(date_calc, loc2_lat, loc2_lon)
                
                sun_times[date_key] = {
                    'loc1_sunrise': loc1_sunrise,
                    'loc1_sunset': loc1_sunset,
                    'loc2_sunrise': loc2_sunrise,
                    'loc2_sunset': loc2_sunset
                }
                current += timedelta(days=1)
            
            # Calculate overlaps
            self.results_data = []
            total_overlaps = 0
            total_minutes = 0
            
            current = start
            while current <= end:
                current_date_str = current.strftime('%Y-%m-%d')
                next_date_str = (current + timedelta(days=1)).strftime('%Y-%m-%d')
                prev_date_str = (current - timedelta(days=1)).strftime('%Y-%m-%d')
                
                yesterday = sun_times[prev_date_str]
                today = sun_times[current_date_str]
                tomorrow = sun_times[next_date_str]
                
                # Loc1 dark periods
                loc1_dark_yesterday_start = yesterday['loc1_sunset']
                loc1_dark_yesterday_end = today['loc1_sunrise']
                loc1_dark_today_start = today['loc1_sunset']
                loc1_dark_today_end = tomorrow['loc1_sunrise']
                
                # Loc2 dark period
                loc2_dark_today_start = today['loc2_sunset']
                loc2_dark_today_end = tomorrow['loc2_sunrise']
                
                overlaps = []
                
                # Morning overlap
                overlap1_start = max(loc1_dark_yesterday_start, loc2_dark_today_start)
                overlap1_end = min(loc1_dark_yesterday_end, loc2_dark_today_end)
                
                if overlap1_start < overlap1_end:
                    duration = int((overlap1_end - overlap1_start).total_seconds() / 60)
                    overlaps.append({
                        'start': overlap1_start,
                        'end': overlap1_end,
                        'duration': duration,
                        'type': 'Morning'
                    })
                    total_minutes += duration
                
                # Evening overlap
                overlap2_start = max(loc1_dark_today_start, loc2_dark_today_start)
                overlap2_end = min(loc1_dark_today_end, loc2_dark_today_end)
                
                if overlap2_start < overlap2_end:
                    duration = int((overlap2_end - overlap2_start).total_seconds() / 60)
                    overlaps.append({
                        'start': overlap2_start,
                        'end': overlap2_end,
                        'duration': duration,
                        'type': 'Evening'
                    })
                    total_minutes += duration
                
                if overlaps:
                    total_overlaps += len(overlaps)
                
                self.results_data.append({
                    'date': current_date_str,
                    'overlaps': overlaps
                })
                
                current += timedelta(days=1)
            
            # Display results
            self.display_results(loc1_name, loc2_name, total_overlaps, total_minutes)
            
            days_calculated = (end - start).days + 1
            self.status_text.value = f"✓ Found {total_overlaps} overlap periods across {days_calculated} days ({total_minutes/60:.1f} hours total)"
            self.status_text.color = ft.colors.GREEN_400
            
        except Exception as ex:
            self.status_text.value = f"❌ Error: {str(ex)}"
            self.status_text.color = ft.colors.RED_400
        
        self.page.update()

    def display_results(self, loc1_name, loc2_name, total_overlaps, total_minutes):
        """Display results in table"""
        self.results_container.controls.clear()
        
        # Summary
        summary = ft.Container(
            content=ft.Row([
                ft.Column([
                    ft.Text(f"📍 {loc1_name}", size=14, color=ft.colors.BLUE_300, weight=ft.FontWeight.BOLD),
                    ft.Text(f"🎯 {loc2_name}", size=14, color=ft.colors.GREEN_300, weight=ft.FontWeight.BOLD),
                ]),
                ft.VerticalDivider(width=20),
                ft.Column([
                    ft.Text(f"Total Overlaps: {total_overlaps}", size=14, color=ft.colors.AMBER_400),
                    ft.Text(f"Total Duration: {total_minutes} min ({total_minutes/60:.1f} hrs)", size=14, color=ft.colors.AMBER_400),
                ]),
            ]),
            padding=15,
            bgcolor=ft.colors.BLUE_GREY_800,
            border_radius=10,
        )
        self.results_container.controls.append(summary)
        
        # Table header
        header = ft.Container(
            content=ft.Row([
                ft.Container(ft.Text("Date", weight=ft.FontWeight.BOLD, size=13), width=100),
                ft.Container(ft.Text("Type", weight=ft.FontWeight.BOLD, size=13), width=80),
                ft.Container(ft.Text("Start (UTC)", weight=ft.FontWeight.BOLD, size=13), width=130),
                ft.Container(ft.Text("End (UTC)", weight=ft.FontWeight.BOLD, size=13), width=130),
                ft.Container(ft.Text("Duration", weight=ft.FontWeight.BOLD, size=13), width=100),
            ]),
            bgcolor=ft.colors.BLUE_GREY_700,
            padding=10,
            border_radius=5,
        )
        self.results_container.controls.append(header)
        
        # Results rows
        for result in self.results_data:
            if result['overlaps']:
                for overlap in result['overlaps']:
                    row_color = ft.colors.BLUE_900 if overlap['type'] == 'Morning' else ft.colors.GREEN_900
                    
                    row = ft.Container(
                        content=ft.Row([
                            ft.Container(ft.Text(result['date'], size=12), width=100),
                            ft.Container(ft.Text(overlap['type'], size=12), width=80),
                            ft.Container(ft.Text(overlap['start'].strftime("%H:%M"), size=12), width=130),
                            ft.Container(ft.Text(overlap['end'].strftime("%H:%M"), size=12), width=130),
                            ft.Container(ft.Text(f"{overlap['duration']} min", size=12), width=100),
                        ]),
                        bgcolor=row_color,
                        padding=8,
                        border_radius=5,
                    )
                    self.results_container.controls.append(row)

    def export_results(self, e):
        """Export results to text file"""
        if not self.results_data:
            self.status_text.value = "❌ No results to export. Calculate first."
            self.status_text.color = ft.colors.RED_400
            self.page.update()
            return
        
        try:
            filename = f"dark_overlap_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt"
            
            with open(filename, 'w') as f:
                f.write("=" * 100 + "\n")
                f.write("DARK OVERLAP CALCULATOR - RESULTS\n")
                f.write(f"Generated: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
                f.write("=" * 100 + "\n\n")
                
                f.write(f"Home Location: {self.config['home_name']} ({self.config['home_grid']})\n")
                f.write(f"Target Location: {self.loc2_name.value or 'Target'}\n\n")
                
                f.write(f"{'Date':<12} {'Type':<10} {'Start (UTC)':<15} {'End (UTC)':<15} {'Duration':<12}\n")
                f.write("-" * 80 + "\n")
                
                for result in self.results_data:
                    if result['overlaps']:
                        for overlap in result['overlaps']:
                            f.write(f"{result['date']:<12} {overlap['type']:<10} {overlap['start'].strftime('%H:%M'):<15} {overlap['end'].strftime('%H:%M'):<15} {overlap['duration']} min\n")
                    else:
                        f.write(f"{result['date']:<12} {'NO OVERLAP':<10}\n")
            
            self.status_text.value = f"✓ Exported to {filename}"
            self.status_text.color = ft.colors.GREEN_400
            
        except Exception as ex:
            self.status_text.value = f"❌ Export error: {str(ex)}"
            self.status_text.color = ft.colors.RED_400
        
        self.page.update()


def main(page: ft.Page):
    app = DarkOverlapApp(page)


if __name__ == "__main__":
    ft.app(target=main)