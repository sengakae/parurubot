from django import forms
from django.forms import formset_factory

from . import rows
from .models import SignupSheet, Tasklist


class TaskItemForm(forms.Form):
    text = forms.CharField(max_length=rows.MAX_TASK_TEXT, required=False)
    done = forms.BooleanField(required=False)


class SignupItemForm(forms.Form):
    user_id = forms.IntegerField(widget=forms.NumberInput(attrs={"readonly": True}))
    display_name = forms.CharField(max_length=100)
    plus_ones = forms.IntegerField(min_value=0)


TaskFormSet = formset_factory(TaskItemForm, can_delete=True, can_order=True, extra=1)
# Signups are made from Discord buttons, so the dashboard only edits or removes them.
SignupFormSet = formset_factory(SignupItemForm, can_delete=True, extra=0)


def _rows(formset):
    return [f.cleaned_data for f in formset.forms if f.cleaned_data]


class _ItemsForm(forms.ModelForm):
    formset_class = None

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.items = self.formset_class(
            self.data if self.is_bound else None,
            initial=self.initial_rows(),
            prefix="items",
        )

    def clean(self):
        data = super().clean()
        if not self.items.is_valid():
            raise forms.ValidationError("Fix the errors in the item list.")
        try:
            self.apply_rows(_rows(self.items))
        except ValueError as exc:
            raise forms.ValidationError(str(exc))
        return data


class TasklistForm(_ItemsForm):
    formset_class = TaskFormSet

    class Meta:
        model = Tasklist
        fields = []

    def initial_rows(self):
        return rows.tasks_to_rows(self.instance.tasks)

    def apply_rows(self, data):
        self.instance.tasks = rows.rows_to_tasks(data)


class SignupSheetForm(_ItemsForm):
    formset_class = SignupFormSet

    class Meta:
        model = SignupSheet
        fields = ["title", "cap", "closed"]

    title = forms.CharField(max_length=256)
    cap = forms.IntegerField(min_value=1, max_value=500, required=False)

    def initial_rows(self):
        return rows.signups_to_rows(self.instance.signups)

    def apply_rows(self, data):
        self.instance.signups = rows.rows_to_signups(data)
