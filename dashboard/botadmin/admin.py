from django import forms
from django.contrib import admin
from django.db import IntegrityError, transaction
from django.utils import timezone

from . import rules
from .forms import SignupSheetForm, TasklistForm
from .models import Memory, Quote, Reminder, SignupSheet, Tasklist


@admin.register(Quote)
class QuoteAdmin(admin.ModelAdmin):
    list_display = ("key", "value", "created_at")
    readonly_fields = ("created_at",)
    search_fields = ("key", "value")


class MemoryForm(forms.ModelForm):
    class Meta:
        model = Memory
        fields = "__all__"

    def clean(self):
        data = super().clean()
        if data.get("kind") == "name":
            dup = Memory.objects.filter(kind="name", guild_id=data.get("guild_id"), content=data.get("content"))
            if self.instance.pk:
                dup = dup.exclude(pk=self.instance.pk)
            if dup.exists():
                raise forms.ValidationError("A name memory with this guild and content already exists.")
        return data


@admin.register(Memory)
class MemoryAdmin(admin.ModelAdmin):
    form = MemoryForm
    readonly_fields = ("created_at", "updated_at")
    list_display = ("id", "kind", "name", "user_id", "content", "joke", "updated_at")
    list_filter = ("kind", "joke", "guild_id")
    search_fields = ("content", "name", "user_id")

    def save_model(self, request, obj, form, change):
        if change:
            obj.updated_at = timezone.now()
        super().save_model(request, obj, form, change)


class ReminderForm(forms.ModelForm):
    class Meta:
        model = Reminder
        fields = "__all__"

    def clean_recur_every(self):
        value = self.cleaned_data.get("recur_every")
        if not rules.valid_recurrence(value):
            raise forms.ValidationError("Use a number followed by d, w, m or y (e.g. 2w).")
        return value


    def clean_recur_tz(self):
        value = self.cleaned_data.get("recur_tz")
        if not rules.valid_zone(value):
            raise forms.ValidationError("Unknown time zone (e.g. America/Vancouver).")
        return value


@admin.register(Reminder)
class ReminderAdmin(admin.ModelAdmin):
    form = ReminderForm
    readonly_fields = ("created_at",)
    list_display = ("code", "remind_at", "user_id", "channel_id", "message", "recur_every")

    def save_model(self, request, obj, form, change):
        rules.apply_reminder_rules(obj, "remind_at" in form.changed_data)
        for attempt in range(5):
            try:
                with transaction.atomic():
                    obj.save()
                return
            except IntegrityError:
                if attempt == 4:
                    raise
                obj.code = rules.new_reminder_code()


@admin.register(Tasklist)
class TasklistAdmin(admin.ModelAdmin):
    form = TasklistForm
    fields = readonly_fields = ("channel_id", "author_id", "author_name")
    list_display = ("message_id", "channel_id", "author_name", "created_at")

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        # Only write what was edited so the bot's concurrent changes elsewhere are kept.
        obj.save(update_fields=["tasks"])


@admin.register(SignupSheet)
class SignupSheetAdmin(admin.ModelAdmin):
    form = SignupSheetForm
    fields = ("channel_id", "creator_id", "creator_name", "title", "cap", "closed")
    readonly_fields = ("channel_id", "creator_id", "creator_name")
    list_display = ("message_id", "title", "channel_id", "cap", "closed")

    def has_add_permission(self, request):
        return False

    def save_model(self, request, obj, form, change):
        obj.save(update_fields=["title", "cap", "closed", "signups"])
