# English / Romaji → Kana Studio

A small but real Django project that converts **romaji** or **English-like
phonetic** text into **hiragana** and **katakana**. It saves a history of
conversions, lets you favorite them, exposes a JSON API, and gives admins a way
to define custom phrase overrides.

It's built as a **learning project**: production-shaped (Docker, Gunicorn,
WhiteNoise, tests) but deliberately small and readable, using plain Django
templates — no frontend framework.

```
"my name is wendi"  ->  まいねむいすうぇんでぃ / マイネムイスウェンディ
"tokyo"             ->  とうきょう          / トウキョウ
"gakkou"            ->  がっこう            / ガッコウ
```

---

## What it does

- Home page with a textarea and a **Convert** button.
- Outputs **both** hiragana and katakana.
- Saves every conversion to the database (**history**).
- Mark any conversion as a **favorite**.
- **Admin-defined overrides**: define preferred hiragana/katakana for specific
  source text; overrides are applied *before* the generic engine.
- A **JSON API** endpoint for programmatic use.

The tool is a *phonetic transliteration / study aid* — not a full
English→Japanese translator.

---

## Project structure

```
kana_studio/
├── manage.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── docker-compose.yml
├── entrypoint.sh
├── kana_project/            # the "project" package (settings & wiring)
│   ├── settings.py
│   ├── urls.py              # project routes -> delegates to the app
│   ├── wsgi.py              # Gunicorn entry point
│   └── asgi.py
└── converter/               # the "app" package (all the real work)
    ├── models.py            # Conversion, PhraseOverride, Tag, SavedPhrase
    ├── views.py             # HTTP layer only
    ├── urls.py              # app routes
    ├── admin.py             # admin registrations
    ├── forms.py             # the conversion input form
    ├── tests.py             # engine + view/API tests
    ├── migrations/
    ├── services/            # business logic, kept out of views
    │   ├── transliterator.py       # the pure engine (no Django imports)
    │   └── conversion_service.py   # bridges the DB overrides + engine
    ├── templates/converter/ # base, home, history, favorites
    └── static/converter/    # styles.css
```

---

## How MVT appears in this project

Django's pattern is **Model–View–Template** (its take on MVC):

- **Model** — `converter/models.py`. `Conversion`, `PhraseOverride`, `Tag`,
  and `SavedPhrase` describe the database tables.
- **View** — `converter/views.py`. Views handle the request/response cycle:
  read the form, call the service, pick a template, return JSON. They contain
  *no* transliteration logic.
- **Template** — `converter/templates/converter/*.html`. These render the HTML.
  `base.html` holds the shared layout; the others extend it.

The URL routing (`kana_project/urls.py` → `converter/urls.py`) maps paths to
views, and the **service layer** (`converter/services/`) sits behind the views
holding the actual conversion logic.

If you come from PHP or Go: think of `urls.py` as your router, `views.py` as
your controllers/handlers, `models.py` as your ORM structs, and the `services/`
package as a plain domain layer you'd write in any language.

---

## Why transliteration logic is separated from views

`services/transliterator.py` has **no Django imports at all**. That means:

- It can be **unit-tested in isolation** (see `tests.py`), with no database or
  HTTP request needed.
- It can be **reused** — from a management command, a different view, a script.
- The views stay thin and easy to read: they deal with HTTP, not with kana
  tables.

`services/conversion_service.py` is the thin bridge: it builds the override map
from the database and hands it to the pure engine. Views only ever call
`convert_text()`.

---

## Run locally (without Docker)

Requires Python 3.10+.

```bash
# 1. (optional) create a virtual environment
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate

# 2. install dependencies
pip install -r requirements.txt

# 3. set up the database
python manage.py migrate

# 4. run the dev server
python manage.py runserver
```

Open http://127.0.0.1:8000/.

Run the tests:

```bash
python manage.py test
```

---

## Run with Docker

The image runs `migrate`, `collectstatic`, then serves with **Gunicorn**.

Using Docker directly:

```bash
docker build -t kana-studio .
docker run --rm -p 8000:8000 kana-studio
```

Or with Docker Compose (recommended — it also persists the database):

```bash
docker compose up --build
```

Then open http://127.0.0.1:8000/.

Run the test suite inside the container:

```bash
docker compose run --rm web python manage.py test
```

---

## Create a superuser (for the admin)

Locally:

```bash
python manage.py createsuperuser
```

With Docker Compose (the `-it` flags give you an interactive prompt for
username/password):

```bash
docker compose run --rm -it web python manage.py createsuperuser
```

Then log in at http://127.0.0.1:8000/admin/.

> **Tip:** Run each command on its own line. If you paste a line that includes
> `# comment` in the middle (not at the end), Docker Compose may treat `#` as a
> service name and print `no such service: #`.

---

## Using the admin for PhraseOverride

Overrides let you correct the engine for specific inputs.

1. Go to `/admin/` and open **Phrase overrides**.
2. Click **Add phrase override** and fill in:
   - **Source text** — the input to match (case-insensitive), e.g. `tokyo`.
   - **Hiragana override** / **Katakana override** — your preferred output.
     If you fill in only one, the other is derived automatically.
   - **Priority** — higher wins if two active overrides share the same source.
   - **Is active** — uncheck to disable without deleting.
   - **Notes** — free text for yourself.
3. Save. The next time that source text is converted, your override is used and
   the result's type shows as **Override**.

Resolution order in the engine is:
**1. database overrides → 2. built-in special phrases → 3. generic rules.**

---

## Sample API usage

`POST /api/convert/` accepts JSON (or form-encoded) and returns JSON. It is
CSRF-exempt so it works from scripts.

```bash
curl -X POST http://127.0.0.1:8000/api/convert/ \
     -H "Content-Type: application/json" \
     -d '{"text": "my name is wendi"}'
```

Response:

```json
{
  "input": "my name is wendi",
  "hiragana": "まいねむいすうぇんでぃ",
  "katakana": "マイネムイスウェンディ",
  "source_type": "english_like",
  "id": 2
}
```

Pass `"save": false` to convert without writing a history row (`id` will be
`null`).

### Routes

| Path                        | What it does                          |
|-----------------------------|---------------------------------------|
| `/`                         | Home page: convert + recent history   |
| `/api/convert/`             | JSON conversion endpoint (POST)       |
| `/history/`                 | All recent conversions                |
| `/favorites/`               | Favorited conversions                 |
| `/favorite/<id>/toggle/`    | Toggle a favorite (POST)              |
| `/admin/`                   | Django admin                          |

---

## How the transliteration works

`services/transliterator.py`:

- **`romaji_to_hiragana`** does greedy longest-match against a romaji→kana
  table, supporting digraphs (`kya`, `shu`, `cho`, `tsu`, `shi`, `chi`, `fu`…),
  the small tsu っ for doubled consonants (`gakkou` → `がっこう`,
  `matcha` → `まっちゃ`), and `ん` for `n` before a consonant or end
  (`kanpai` → `かんぱい`).
- **`hira_to_kata` / `kata_to_hira`** convert between the scripts with a simple
  Unicode offset, so both outputs always stay in sync.
- **`transliterate`** ties it together with the override-first strategy and a
  small English-word dictionary for English-like input.

It's intentionally heuristic. English pronunciation isn't perfectly derivable
from spelling, so English-like conversion leans on a small dictionary plus the
romaji rules as a fallback — good enough for a study tool, and easy to extend.

---

## Ideas for future extension

- Grow `ENGLISH_WORDS` / `SPECIAL_PHRASES`, or load them from the database.
- Add romaji output (kana → romaji) as a third card.
- Wire up the `Tag` model in the UI to filter history by tag.
- Add pagination to the history page.
- Add a "copy to clipboard" button on the output cards.
- Swap SQLite for PostgreSQL via `DATABASES` + environment variables.
- Add a management command to bulk-import overrides from a CSV.
- Add rate limiting / authentication to the JSON API.
