"""Forms for the converter app."""

from django import forms


class ConversionForm(forms.Form):
    """A single textarea where the user types romaji or English-like text."""

    input_text = forms.CharField(
        label="Text to convert",
        max_length=500,
        widget=forms.Textarea(
            attrs={
                "rows": 3,
                "placeholder": "e.g. konnichiwa  /  my name is wendi  /  tokyo",
                "autofocus": True,
            }
        ),
    )
