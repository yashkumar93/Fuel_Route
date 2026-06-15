from django.db import models


class FuelStation(models.Model):
    """
    Model representing a diesel fuel station.
    Data is typically loaded from the fuel-prices-for-be-assessment.csv.
    """
    opis_id = models.CharField(max_length=100)
    name = models.CharField(max_length=255)
    address = models.CharField(max_length=255)
    city = models.CharField(max_length=100)
    state = models.CharField(max_length=10)
    rack_id = models.CharField(max_length=100)
    retail_price = models.FloatField()
    lat = models.FloatField(null=True, blank=True)
    lng = models.FloatField(null=True, blank=True)

    class Meta:
        db_table = 'fuel_stations'
        indexes = [
            models.Index(fields=['lat', 'lng']),
            models.Index(fields=['retail_price']),
        ]

    def __str__(self):
        return f"{self.name} - {self.city}, {self.state}"
