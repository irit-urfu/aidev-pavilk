from uuid import uuid4

from django.db import models


class Poll(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid4, editable=False)
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE)
    started_at = models.DateTimeField(auto_now_add=True)
    closed_at = models.DateTimeField(null=True)

    class Meta:
        db_table = "poll"
        ordering = ("-started_at", "-id")
        indexes = [models.Index(fields=("trip", "-started_at", "-id"), name="poll_trip_started_idx")]
        constraints = [
            models.UniqueConstraint(fields=("id", "trip"), name="poll_id_trip_unique"),
            models.UniqueConstraint(
                fields=("trip",), condition=models.Q(closed_at__isnull=True),
                name="poll_one_active_per_trip",
            ),
        ]


class PollPlace(models.Model):
    pk = models.CompositePrimaryKey("poll_id", "place_id")
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE)
    place = models.ForeignKey("places.Place", on_delete=models.CASCADE)
    trip = models.ForeignKey("trips.Trip", on_delete=models.CASCADE)

    class Meta:
        db_table = "poll_place"


class Vote(models.Model):
    pk = models.CompositePrimaryKey("poll_id", "place_id", "user_id")
    poll = models.ForeignKey(Poll, on_delete=models.CASCADE)
    place = models.ForeignKey("places.Place", on_delete=models.CASCADE)
    user = models.ForeignKey("accounts.Account", on_delete=models.CASCADE)
    choice = models.CharField(max_length=7)

    class Meta:
        db_table = "vote"
        indexes = [models.Index(fields=("user", "poll"), name="vote_user_poll_idx")]
        constraints = [
            models.CheckConstraint(condition=models.Q(choice__in=("for", "against")), name="vote_valid_choice"),
        ]
