"""
Database tables, written as Python classes (Django "models").

One class = one table, one attribute = one column. Django turns these classes
into SQL (CREATE TABLE ...) through migrations, so we never write SQL by hand.

Relationships:
    Patient  1 ──< many  Order
    Provider 1 ──< many  Order
    Order    1 ─── 1     CarePlan

Every model gets an auto-incrementing integer `id` primary key (surrogate key)
automatically - see DEFAULT_AUTO_FIELD in config/settings.py.
"""
from django.db import models


class Patient(models.Model):
    first_name = models.CharField(max_length=100)
    last_name = models.CharField(max_length=100)
    # Stored as a string, not an integer: it's an identifier, not a number we do math on,
    # and an integer would drop leading zeros ("012345" -> 12345).
    # unique=True adds a UNIQUE constraint, so the DB itself rejects a second patient with the same MRN.
    mrn = models.CharField(max_length=6, unique=True)
    date_of_birth = models.DateField()

    def __str__(self):
        # How the object shows up in logs / the Django shell. Uses the id, not the name or MRN (PHI).
        return f"Patient {self.id}"


class Provider(models.Model):
    name = models.CharField(max_length=200)
    # One NPI = one provider, enforced by the database (brief requirement)
    npi = models.CharField(max_length=10, unique=True)

    def __str__(self):
        return f"Provider {self.npi}"


class Order(models.Model):
    # Foreign keys. Named after what they point to; Django stores them as
    # `patient_id` / `provider_id` columns in the database.
    # on_delete=PROTECT: refuse to delete a patient/provider who still has orders
    # (deleting medical history by accident would be far worse than an error).
    # related_name lets you go the other way: patient.orders.all()
    patient = models.ForeignKey(Patient, on_delete=models.PROTECT, related_name="orders")
    provider = models.ForeignKey(Provider, on_delete=models.PROTECT, related_name="orders")

    medication_name = models.CharField(max_length=200)
    primary_diagnosis = models.CharField(max_length=10)  # one ICD-10 code, e.g. "G70.00"
    # Lists are stored as JSON arrays, e.g. ["I10", "K21.9"].
    # default=list (the function, not []) gives each new row its own empty list.
    additional_diagnoses = models.JSONField(default=list, blank=True)
    medication_history = models.JSONField(default=list, blank=True)
    patient_records = models.TextField(blank=True)  # TextField = unlimited length, for long free text

    # auto_now_add: set once, automatically, when the row is created.
    # Needed for the "same patient + same medication + same day" duplicate rule.
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"Order {self.id}"


class CarePlan(models.Model):
    class Status(models.TextChoices):
        # (value stored in DB, human-readable label)
        PENDING = "pending", "Pending"            # created, nobody has started on it yet
        PROCESSING = "processing", "Processing"   # someone has picked it up and is calling the LLM
        COMPLETED = "completed", "Completed"      # content is ready
        FAILED = "failed", "Failed"               # we know it failed

    # One-to-one: each order has exactly one care plan. order.care_plan works the other way.
    # on_delete=CASCADE: a care plan has no meaning without its order, so it goes with it.
    order = models.OneToOneField(Order, on_delete=models.CASCADE, related_name="care_plan")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    content = models.TextField(blank=True)  # empty until the LLM finishes

    created_at = models.DateTimeField(auto_now_add=True)
    # auto_now: refreshed automatically on every save. Lets us find plans stuck
    # in "processing" for too long.
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"CarePlan {self.id} ({self.status})"
