from django.db import models


class FixedPlace(models.Model):
    pk = models.CompositePrimaryKey("trip_id", "place_id")
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE, related_name="fixed_places")
    place = models.ForeignKey("places.Place", on_delete=models.CASCADE)

    class Meta:
        db_table = "fixed_place"
