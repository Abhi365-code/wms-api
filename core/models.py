# Created your models here.

from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q


class User(AbstractUser):
    class Role(models.TextChoices):
        ADMIN = 'admin', 'Admin'
        AUDITOR = 'auditor', 'Auditor'
        TECHNICIAN = 'technician', 'Technician'

    role = models.CharField(max_length=20, choices=Role.choices, default=Role.AUDITOR)


class Location(models.Model):
    code = models.CharField(max_length=2, unique=True)   # "A1" .. "E5"
    is_transfer = models.BooleanField(default=False)     # True only for A1

    def __str__(self):
        return self.code


class Pallet(models.Model):
    pallet_number = models.CharField(max_length=50)
    barcode = models.CharField(max_length=100)
    item_name = models.CharField(max_length=200)
    quantity = models.PositiveIntegerField()
    location = models.OneToOneField(
        Location, null=True, blank=True, on_delete=models.SET_NULL, related_name='pallet'
    )
    is_active = models.BooleanField(default=True)        # False after unload
    loaded_at = models.DateTimeField(auto_now_add=True)
    unloaded_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=['pallet_number'], condition=Q(is_active=True),
                name='unique_active_pallet_number'),
            models.UniqueConstraint(
                fields=['barcode'], condition=Q(is_active=True),
                name='unique_active_barcode'),
        ]


class Shuttle(models.Model):
    identifier = models.CharField(max_length=50, unique=True)
    status = models.CharField(max_length=30, default='idle')
    battery_percent = models.PositiveSmallIntegerField(default=100)


class OccupancySnapshot(models.Model):
    """End-of-day occupancy count, used for the 7-day dashboard chart."""
    date = models.DateField(unique=True)
    occupied = models.PositiveSmallIntegerField()
    free = models.PositiveSmallIntegerField()


class MovementLog(models.Model):
    """Audit trail: who loaded or unloaded which pallet, and when."""
    class Action(models.TextChoices):
        LOAD = 'load', 'Load'
        UNLOAD = 'unload', 'Unload'

    pallet = models.ForeignKey(Pallet, on_delete=models.CASCADE, related_name='movements')
    action = models.CharField(max_length=10, choices=Action.choices)
    location_code = models.CharField(max_length=2)
    performed_by = models.ForeignKey(
        User, null=True, blank=True, on_delete=models.SET_NULL, related_name='movements'
    )
    timestamp = models.DateTimeField(auto_now_add=True)


   