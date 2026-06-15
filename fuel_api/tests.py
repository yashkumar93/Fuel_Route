from django.test import TestCase
from django.urls import reverse

from fuel_optimizer.geo import Coordinate

from .models import FuelStation
from .views import _cheapest_stations_near


class FuelApiTests(TestCase):
    def test_api_root_lists_available_endpoints(self):
        response = self.client.get(reverse('fuel_api:api_root'))

        self.assertEqual(response.status_code, 200)
        self.assertIn('health', response.json())
        self.assertIn('optimize_route', response.json())

    def test_health_reports_station_counts(self):
        FuelStation.objects.create(
            opis_id='1',
            name='Station A',
            address='Exit 1',
            city='Los Angeles',
            state='CA',
            rack_id='10',
            retail_price=4.25,
            lat=34.0522,
            lng=-118.2437,
        )
        FuelStation.objects.create(
            opis_id='2',
            name='Station B',
            address='Exit 2',
            city='Bakersfield',
            state='CA',
            rack_id='20',
            retail_price=4.10,
        )

        response = self.client.get(reverse('fuel_api:health'))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                'ok': True,
                'stations': 2,
                'stations_with_coordinates': 1,
                'stations_missing_coordinates': 1,
            },
        )

    def test_cheapest_station_lookup_uses_django_model(self):
        FuelStation.objects.create(
            opis_id='1',
            name='Expensive',
            address='',
            city='',
            state='CA',
            rack_id='',
            retail_price=5.00,
            lat=34.0,
            lng=-118.0,
        )
        FuelStation.objects.create(
            opis_id='2',
            name='Cheap',
            address='',
            city='',
            state='CA',
            rack_id='',
            retail_price=3.00,
            lat=34.01,
            lng=-118.0,
        )

        stations = _cheapest_stations_near(Coordinate(34.0, -118.0), 30)

        self.assertEqual([station.name for station in stations], ['Cheap', 'Expensive'])
