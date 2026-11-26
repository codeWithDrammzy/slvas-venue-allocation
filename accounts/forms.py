from django import forms
from django.contrib.auth.forms import PasswordChangeForm


class StyledFormMixin:
    """Apply the shared Section 6 control classes to every widget."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            widget = field.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", "form-checkbox")
            elif isinstance(widget, forms.CheckboxSelectMultiple):
                widget.attrs.setdefault("class", "form-checkbox-list")
            else:
                widget.attrs.setdefault("class", "form-input")


class StyledPasswordChangeForm(StyledFormMixin, PasswordChangeForm):
    """Built-in password change form with the shared SLVAS control styles."""
