"""Views for the converter app.

All transliteration goes through :mod:`converter.services`, so these views
stay focused on HTTP concerns: reading input, saving rows, picking templates.
"""

import json

from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from .forms import ConversionForm
from .models import Conversion
from .services import convert_text

RECENT_LIMIT = 8


def home(request):
    """Home page: show the form, and on POST convert + save the result."""
    result = None
    form = ConversionForm(request.POST or None)

    if request.method == "POST" and form.is_valid():
        text = form.cleaned_data["input_text"]
        data = convert_text(text)
        result = Conversion.objects.create(
            input_text=text,
            hiragana_text=data["hiragana"],
            katakana_text=data["katakana"],
            source_type=data["source_type"],
        )
        # Fresh, empty form for the next conversion.
        form = ConversionForm()

    context = {
        "form": form,
        "result": result,
        "recent": Conversion.objects.all()[:RECENT_LIMIT],
    }
    return render(request, "converter/home.html", context)


@csrf_exempt
def convert_api(request):
    """JSON API endpoint.

    POST a JSON body ``{"text": "..."}`` (or form field ``text``) and get back
    ``{id, input, hiragana, katakana, source_type}``. The result is saved to
    the database unless ``save`` is ``false``.

    CSRF-exempt so it can be called from scripts / curl without a token. This
    is fine here because the endpoint only reads text and writes a log row; do
    NOT copy this pattern for endpoints that change sensitive user state.
    """
    if request.method != "POST":
        return JsonResponse({"error": "Use POST."}, status=405)

    # Accept both JSON and regular form posts.
    text = ""
    save = True
    if request.content_type and "application/json" in request.content_type:
        try:
            payload = json.loads(request.body or "{}")
        except json.JSONDecodeError:
            return JsonResponse({"error": "Invalid JSON."}, status=400)
        text = payload.get("text", "")
        save = payload.get("save", True)
    else:
        text = request.POST.get("text", "")
        save = request.POST.get("save", "true").lower() != "false"

    if not text.strip():
        return JsonResponse({"error": "Field 'text' is required."}, status=400)

    data = convert_text(text)
    response = {
        "input": text,
        "hiragana": data["hiragana"],
        "katakana": data["katakana"],
        "source_type": data["source_type"],
        "id": None,
    }

    if save:
        conversion = Conversion.objects.create(
            input_text=text,
            hiragana_text=data["hiragana"],
            katakana_text=data["katakana"],
            source_type=data["source_type"],
        )
        response["id"] = conversion.id

    return JsonResponse(response)


def history(request):
    """Recent conversions (most recent first, capped for readability)."""
    conversions = Conversion.objects.all()[:100]
    return render(request, "converter/history.html", {"conversions": conversions})


def favorites(request):
    """Conversions the user has starred."""
    conversions = Conversion.objects.filter(is_favorite=True)
    return render(request, "converter/favorites.html", {"conversions": conversions})


@require_POST
def toggle_favorite(request, pk):
    """Flip the favorite flag on a conversion, then return where we came from."""
    conversion = get_object_or_404(Conversion, pk=pk)
    conversion.is_favorite = not conversion.is_favorite
    conversion.save(update_fields=["is_favorite", "updated_at"])
    return redirect(request.META.get("HTTP_REFERER") or reverse("home"))
