"""Database models for the Kana Studio app.

Four models, roughly in order of importance:

* :class:`Conversion`     — one saved transliteration (the app's log/history).
* :class:`PhraseOverride` — admin-defined corrections applied *before* the
  generic engine runs.
* :class:`Tag`            — simple labels, wired to the two content models.
* :class:`SavedPhrase`    — hand-curated phrases worth keeping around.
"""

from django.db import models
from django.utils.text import slugify


class SourceType(models.TextChoices):
    """Where a conversion's kana came from."""

    ROMAJI = "romaji", "Romaji"
    ENGLISH_LIKE = "english_like", "English-like"
    OVERRIDE = "override", "Override"
    UNKNOWN = "unknown", "Unknown"


class Tag(models.Model):
    """A short label that can be attached to conversions and saved phrases."""

    name = models.CharField(max_length=50, unique=True)
    slug = models.SlugField(max_length=60, unique=True, blank=True)

    class Meta:
        ordering = ["name"]

    def save(self, *args, **kwargs):
        # Auto-fill the slug from the name if it wasn't provided.
        if not self.slug:
            self.slug = slugify(self.name)
        super().save(*args, **kwargs)

    def __str__(self) -> str:
        return self.name


class Conversion(models.Model):
    """A single transliteration result, saved for history and favorites."""

    input_text = models.CharField(max_length=500)
    hiragana_text = models.CharField(max_length=500, blank=True)
    katakana_text = models.CharField(max_length=500, blank=True)
    is_favorite = models.BooleanField(default=False)
    source_type = models.CharField(
        max_length=20,
        choices=SourceType.choices,
        default=SourceType.UNKNOWN,
    )
    tags = models.ManyToManyField(Tag, blank=True, related_name="conversions")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"{self.input_text} -> {self.katakana_text}"


class PhraseOverride(models.Model):
    """An admin-defined correction, checked before the generic engine.

    ``priority`` breaks ties when two active overrides share the same source
    text: the higher number wins.
    """

    source_text = models.CharField(max_length=500, db_index=True)
    hiragana_override = models.CharField(max_length=500, blank=True)
    katakana_override = models.CharField(max_length=500, blank=True)
    notes = models.TextField(blank=True)
    is_active = models.BooleanField(default=True)
    priority = models.IntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-priority", "source_text"]

    def __str__(self) -> str:
        return f"Override: {self.source_text}"


class SavedPhrase(models.Model):
    """A curated phrase kept for reference / study."""

    title = models.CharField(max_length=200)
    source_text = models.CharField(max_length=500)
    hiragana_text = models.CharField(max_length=500, blank=True)
    katakana_text = models.CharField(max_length=500, blank=True)
    notes = models.TextField(blank=True)
    tags = models.ManyToManyField(Tag, blank=True, related_name="saved_phrases")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["title"]

    def __str__(self) -> str:
        return self.title
