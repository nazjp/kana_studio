"""Django admin configuration.

The PhraseOverride admin is the important one: it's how a non-programmer adds
special-case corrections that beat the generic engine.
"""

from django.contrib import admin

from .models import Conversion, PhraseOverride, SavedPhrase, Tag


@admin.register(Conversion)
class ConversionAdmin(admin.ModelAdmin):
    list_display = (
        "input_text",
        "hiragana_text",
        "katakana_text",
        "source_type",
        "is_favorite",
        "created_at",
    )
    list_filter = ("source_type", "is_favorite", "created_at")
    search_fields = ("input_text", "hiragana_text", "katakana_text")
    list_editable = ("is_favorite",)
    ordering = ("-created_at",)
    filter_horizontal = ("tags",)


@admin.register(PhraseOverride)
class PhraseOverrideAdmin(admin.ModelAdmin):
    list_display = (
        "source_text",
        "hiragana_override",
        "katakana_override",
        "priority",
        "is_active",
        "updated_at",
    )
    list_filter = ("is_active",)
    search_fields = ("source_text", "hiragana_override", "katakana_override", "notes")
    list_editable = ("priority", "is_active")
    ordering = ("-priority", "source_text")
    fieldsets = (
        (None, {"fields": ("source_text", "is_active", "priority")}),
        ("Preferred output", {"fields": ("hiragana_override", "katakana_override")}),
        ("Extra", {"fields": ("notes",)}),
    )


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    list_display = ("name", "slug")
    search_fields = ("name",)
    prepopulated_fields = {"slug": ("name",)}
    ordering = ("name",)


@admin.register(SavedPhrase)
class SavedPhraseAdmin(admin.ModelAdmin):
    list_display = ("title", "source_text", "hiragana_text", "katakana_text", "created_at")
    search_fields = ("title", "source_text", "hiragana_text", "katakana_text", "notes")
    list_filter = ("created_at",)
    ordering = ("title",)
    filter_horizontal = ("tags",)
