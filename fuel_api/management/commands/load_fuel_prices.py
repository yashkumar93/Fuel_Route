"""
Django management command to load fuel prices from CSV into the database.
"""
import csv
from pathlib import Path
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from fuel_api.models import FuelStation
from fuel_optimizer.geo import Coordinate


CANADIAN_PROVINCE_CODES = frozenset(
    {"AB", "BC", "MB", "NB", "NL", "NS", "NT", "NU", "ON", "PE", "QC", "SK", "YT"}
)


class Command(BaseCommand):
    help = 'Load diesel fuel prices from CSV into the database'

    def add_arguments(self, parser):
        parser.add_argument(
            '--csv',
            default='fuel-prices-for-be-assessment.csv',
            help='Path to fuel prices CSV file'
        )
        parser.add_argument(
            '--cities',
            help='Path to US city coordinates CSV (e.g., uscities.csv)'
        )
        parser.add_argument(
            '--reload',
            action='store_true',
            help='Clear existing data before loading'
        )
        parser.add_argument(
            '--max-missing-coordinate-ratio',
            type=float,
            default=0.10,
            help='Exit non-zero if more than this fraction of loaded stations lacks coordinates'
        )

    def handle(self, *args, **options):
        csv_path = Path(options['csv'])
        cities_path = Path(options['cities']) if options['cities'] else None
        reload = options['reload']
        max_missing_ratio = options['max_missing_coordinate_ratio']

        if not csv_path.exists():
            raise CommandError(f'CSV file not found: {csv_path}')

        # Check existing data
        existing_count = FuelStation.objects.count()
        if existing_count and not reload:
            with_coords = FuelStation.objects.filter(
                lat__isnull=False,
                lng__isnull=False
            ).count()
            missing_coords = FuelStation.objects.filter(
                lat__isnull=True,
                lng__isnull=True
            ).count()
            self.stdout.write(
                self.style.SUCCESS(
                    f'Using existing {existing_count} fuel station rows from database'
                )
            )
            self.stdout.write(f'Stations with coordinates: {with_coords}')
            self.stdout.write(f'Stations missing coordinates: {missing_coords}')
            return

        # Clear existing data if reload
        if reload:
            FuelStation.objects.all().delete()
            self.stdout.write(self.style.WARNING('Cleared existing fuel stations'))

        # Load city coordinates if provided
        city_coordinates = {}
        if cities_path:
            city_coordinates = self._load_city_coordinates(cities_path)
            self.stdout.write(f'Loaded {len(city_coordinates)} city coordinates')

        # Load and process CSV
        stats = self._load_csv(csv_path, city_coordinates)

        # Print statistics
        self.stdout.write(
            self.style.SUCCESS(f'Loaded {stats["loaded_rows"]} fuel station rows')
        )
        self.stdout.write(f'Filtered Canadian rows: {stats["filtered_canadian_rows"]}')
        self.stdout.write(f'Dropped duplicate rows: {stats["duplicate_rows"]}')
        self.stdout.write(f'Rows matched to city coordinates: {stats["coordinate_matched_rows"]}')
        self.stdout.write(f'Rows missing city coordinates: {stats["coordinate_missing_rows"]}')

        if stats['unmatched_city_states']:
            preview = ', '.join(
                f'{city}, {state}' 
                for city, state in sorted(stats['unmatched_city_states'])[:20]
            )
            extra = len(stats['unmatched_city_states']) - 20
            suffix = f' and {extra} more' if extra > 0 else ''
            self.stdout.write(f'Unmatched city/state pairs: {preview}{suffix}')

        # Check coordinate coverage
        missing_ratio = (
            stats['coordinate_missing_rows'] / stats['loaded_rows'] 
            if stats['loaded_rows'] else 0.0
        )
        if missing_ratio > max_missing_ratio:
            raise CommandError(
                f'Too many stations are missing coordinates '
                f'({stats["coordinate_missing_rows"]}/{stats["loaded_rows"]}). '
                f'Expected ratio <= {max_missing_ratio}'
            )

        self.stdout.write(self.style.SUCCESS('Successfully loaded fuel stations'))

    def _load_city_coordinates(self, cities_path):
        """Load city coordinates from CSV."""
        coordinates = {}
        with cities_path.open(newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                city = row.get('city') or row.get('City') or row.get('city_ascii') or ''
                state = row.get('state_id') or row.get('State') or row.get('state') or ''
                lat_str = row.get('lat') or row.get('Lat') or row.get('latitude') or row.get('Latitude')
                lng_str = row.get('lng') or row.get('Lng') or row.get('lon') or row.get('Lon') or row.get('longitude') or row.get('Longitude')
                
                if city and state and lat_str and lng_str:
                    try:
                        key = (self._normalize_text(city), state.strip().upper())
                        coordinates.setdefault(key, Coordinate(lat=float(lat_str), lng=float(lng_str)))
                    except (ValueError, KeyError):
                        pass
        return coordinates

    def _load_csv(self, csv_path, city_coordinates):
        """Load fuel prices CSV and process data."""
        seen_keys = set()
        filtered_canadian = 0
        duplicate_rows = 0
        coordinate_matched = 0
        unmatched_city_states = set()
        stations_to_create = []

        with csv_path.open(newline='', encoding='utf-8-sig') as f:
            reader = csv.DictReader(f)
            for row in reader:
                state = row.get('State', '').strip().upper()

                # Filter Canadian provinces
                if state in CANADIAN_PROVINCE_CODES:
                    filtered_canadian += 1
                    continue

                # Check for duplicates
                key = (
                    row.get('OPIS Truckstop ID', '').strip(),
                    self._normalize_text(row.get('City', '')),
                    state,
                )
                if key in seen_keys:
                    duplicate_rows += 1
                    continue
                seen_keys.add(key)

                # Get coordinates
                lat = None
                lng = None
                coordinate = city_coordinates.get((self._normalize_text(row.get('City', '')), state))
                if coordinate:
                    lat = coordinate.lat
                    lng = coordinate.lng
                    coordinate_matched += 1
                else:
                    unmatched_city_states.add((row.get('City', '').strip(), state))

                # Create station object
                station = FuelStation(
                    opis_id=row.get('OPIS Truckstop ID', '').strip(),
                    name=row.get('Truckstop Name', '').strip(),
                    address=row.get('Address', '').strip(),
                    city=row.get('City', '').strip(),
                    state=state,
                    rack_id=row.get('Rack ID', '').strip(),
                    retail_price=float(row.get('Retail Price', 0) or 0),
                    lat=lat,
                    lng=lng,
                )
                stations_to_create.append(station)

        # Bulk create all stations
        if stations_to_create:
            FuelStation.objects.bulk_create(stations_to_create, batch_size=500)

        return {
            'loaded_rows': len(stations_to_create),
            'filtered_canadian_rows': filtered_canadian,
            'duplicate_rows': duplicate_rows,
            'coordinate_matched_rows': coordinate_matched,
            'coordinate_missing_rows': len(stations_to_create) - coordinate_matched,
            'unmatched_city_states': unmatched_city_states,
        }

    @staticmethod
    def _normalize_text(value):
        """Normalize text for comparison."""
        return ' '.join(value.strip().casefold().split())
