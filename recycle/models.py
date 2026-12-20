from django.conf import settings
from django.db import models
from django.db.models.signals import post_save
from django.dispatch import receiver
import uuid
from django.utils import timezone


class Profile(models.Model):
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    points = models.PositiveIntegerField(default=0)

    def __str__(self):
        return f"{self.user.username}: {self.points}ポイント"


class RecycleTransaction(models.Model):
    class Material(models.TextChoices):
        PET = "pet", "ペットボトル"
        CAN = "can", "缶"
        GLASS = "glass", "ガラス"
        PAPER = "paper", "紙"
        OTHER = "other", "その他"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="recycle_transactions")
    material = models.CharField(max_length=10, choices=Material.choices)
    quantity = models.PositiveIntegerField(default=1)
    points = models.IntegerField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.user.username} - {self.material}: {self.points}ポイント"

    @property
    def display_points(self):
        if self.points > 0:
            return f"+{self.points}"
        return str(self.points)

    def save(self, *args, **kwargs):
        is_new = self.pk is None
        super().save(*args, **kwargs)
        if is_new:
            Profile.objects.filter(user=self.user).update(points=models.F("points") + self.points)


@receiver(post_save, sender=settings.AUTH_USER_MODEL)
def create_profile(sender, instance, created, **kwargs):
    if created:
        Profile.objects.create(user=instance)


class RecycleSession(models.Model):
    class Material(models.TextChoices):
        PET = "pet", "ペットボトル"
        CAN = "can", "缶"

    token = models.UUIDField(default=uuid.uuid4, unique=True, editable=False)
    material = models.CharField(max_length=10, choices=Material.choices)
    quantity = models.PositiveIntegerField(default=1)
    points = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    claimed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.PROTECT,
        related_name="claimed_recycle_sessions",
    )
    claimed_at = models.DateTimeField(null=True, blank=True)

    def is_expired(self):
        return timezone.now() >= self.expires_at

    def is_claimed(self):
        return self.claimed_at is not None


class PointRule(models.Model):
    class Material(models.TextChoices):
        PET = "pet", "ペットボトル"
        CAN = "can", "缶"

    material = models.CharField(max_length=10, choices=Material.choices, unique=True)
    points_per_item = models.PositiveIntegerField(default=0)

    class Meta:
        verbose_name = "ポイント単価"
        verbose_name_plural = "ポイント単価"

    def __str__(self):
        return f"{self.get_material_display()}: {self.points_per_item}ポイント"
