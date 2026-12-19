from django.db import models
from django.db.models.functions import Now


class Quote(models.Model):
    key = models.TextField(unique=True)
    value = models.TextField()
    created_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())

    class Meta:
        managed = False
        db_table = "quotes"

    def __str__(self):
        return self.key


class Reminder(models.Model):
    user_id = models.BigIntegerField()
    channel_id = models.BigIntegerField()
    message = models.TextField()
    remind_at = models.DateTimeField()
    created_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())
    recur_every = models.TextField(null=True, blank=True)
    recur_anchor = models.DateTimeField(null=True, blank=True)
    code = models.TextField(null=True, blank=True)
    recur_tz = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "reminders"

    def __str__(self):
        return f"{self.code or self.pk}: {self.message[:40]}"


class Tasklist(models.Model):
    message_id = models.BigIntegerField(primary_key=True)
    channel_id = models.BigIntegerField()
    author_id = models.BigIntegerField()
    author_name = models.TextField()
    tasks = models.JSONField()
    created_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())

    class Meta:
        managed = False
        db_table = "tasklists"


class SignupSheet(models.Model):
    message_id = models.BigIntegerField(primary_key=True)
    channel_id = models.BigIntegerField()
    creator_id = models.BigIntegerField()
    creator_name = models.TextField()
    title = models.TextField()
    cap = models.IntegerField(null=True, blank=True)
    signups = models.JSONField(default=dict)
    guest_counts = models.JSONField(default=dict)
    created_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())
    closed = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = "signup_sheets"


class Memory(models.Model):
    guild_id = models.BigIntegerField()
    user_id = models.BigIntegerField(null=True, blank=True)
    name = models.TextField(null=True, blank=True)
    kind = models.TextField()
    content = models.TextField()
    joke = models.BooleanField(default=False)
    added_by = models.BigIntegerField()
    source_message_id = models.BigIntegerField(null=True, blank=True)
    created_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())
    updated_at = models.DateTimeField(null=True, blank=True, editable=False, db_default=Now())

    class Meta:
        managed = False
        db_table = "memories"
        verbose_name_plural = "memories"
