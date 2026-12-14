from uuid import uuid4

from django.db import models


class Place(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE)
    author = models.ForeignKey("accounts.Account", on_delete=models.PROTECT)
    title = models.CharField(max_length=100)
    description = models.CharField(max_length=2000, null=True)
    price = models.PositiveIntegerField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "place"
        ordering = ("created_at", "id")
        indexes = [models.Index(fields=("trip", "created_at", "id"), name="place_trip_created_idx")]
        constraints = [
            models.UniqueConstraint(fields=("id", "trip"), name="place_id_trip_unique"),
            models.CheckConstraint(condition=models.Q(price__lte=10000000), name="place_price_range"),
        ]
