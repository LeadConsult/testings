# Goodwill Messages Validation Portal

Flask application for searching, correcting, validating and managing goodwill-message and advert records for the 20th Priestly Ordination Anniversary of Rev. Fr. Ebenezer Adewumi Akinduro.

## Included functionality

- 59 deduplicated source records in `seed_records.json`.
- Public landing page with name search only; no public contributor directory and no committee-login link.
- Partial-name search. If one published record matches, its details are displayed; if multiple records match, the visitor selects the correct name.
- Public record view with available message and attached picture/PDF, plus the WhatsApp correction option and validation control.
- Public **Validation Page** (`/validation`): displays only published records with an actual `RecordValidation` entry, in chronological source order.
- Admin-only **Page Viewer** (`/anniversary-pages`): displays every published record, whether validated or not, grouped by Full Page, Half Page, Quarter Page, Eighth Page, and Other / Size Not Stated. Records remain chronological within each group.
- Admin dashboard with publication controls, validation status, record editing and record creation.
- Editable advert placement on the record form.
- WhatsApp staging-folder scanner, manual media review/assignment, and ZIP media importer.
- Per-attachment preview/open, replace and delete controls.
- One validation per record; no contributor identity or contact details are collected by the validation action.
- SQLite by default, with optional PostgreSQL through `DATABASE_URL`.

## Data and media notes

The seed contains 59 deduplicated records. Source records with no stated owner are labelled `No name`. Where the supplied source did not contain a message, generic anniversary wording may appear; those messages are generated text, not recovered contributor submissions, and should be reviewed by the committee.

The original WhatsApp text export contained attachment filenames/placeholders, not the actual image/PDF files. To add media:

1. Copy the original image/PDF files into `WhatsApp_Images_To_Import`, preserving their filenames.
2. Sign in to the admin dashboard.
3. Click **Process WhatsApp Images folder**.
4. Review any unmatched files under **Review / assign files** and manually assign them only when ownership is clear.

Successfully linked files are copied to `static/uploads`. Once the permanent copy and database link are verified, the staging copy is removed. Unmatched files remain in the staging folder. The ZIP importer is also available from the dashboard.

## Local setup

1. Use Python 3.10 or newer.
2. Create and activate a virtual environment: `python -m venv .venv`.
3. Install dependencies: `pip install -r requirements.txt`.
4. Set a strong `SECRET_KEY`, `ADMIN_USERNAME` and `ADMIN_PASSWORD` using the environment or `.env.example` as a guide. The application does not automatically load `.env` unless the deployment environment is configured to do so.
5. Run `python app.py` and open `/admin/login` to access the committee area.

On a fresh database, SQLAlchemy creates the tables and the 59 seed records. The default first administrator is `admin` with password `1` only when no matching administrator already exists. Change this temporary credential before production use. Existing administrator accounts are not overwritten on restart.

## Existing database / update instructions

- Back up `instance/goodwill.sqlite` (or the configured database) and `static/uploads` before replacing application files.
- Do not delete the database or uploads folder when deploying an update.
- `db.create_all()` creates missing tables but does not migrate existing columns.
- `refresh_seed.py` updates the 59 source-numbered seed records and preserves attachment rows and manually added records. Run it only when intentionally applying the current seed-data changes; back up first. It marks all seeded records as published.

## WhatsApp contact

The contact endpoint uses `2349114870263` (display number: `+234 911 487 0263`). The prefilled message asks for payment receipt/proof, full name/advert name, goodwill message/advert, and picture where applicable. The detailed checklist appears on the individual search/correction page, not on the landing page.

## Security and production notes

- Public search is name-based lookup, not identity authentication. Anyone who knows a matching contributor name may be able to retrieve its published record.
- Payment receipts, phone numbers and private committee notes must not be uploaded as public attachments.
- Replace the development `SECRET_KEY`, change the default administrator password, use HTTPS, and use a production WSGI server.
- Back up the database and `static/uploads` regularly. Consider rate limiting, audit history and database migrations before production expansion.

## Navigation and access

- `/` — public landing page and name search.
- `/search?name=...` — public record lookup and correction/validation controls.
- `/validation` — public list of explicitly validated, published records only.
- `/admin/login` — committee login (entered directly; no public login link).
- `/admin` — committee dashboard after login.
- `/anniversary-pages` — admin-only Page Viewer showing all published records, validated or not.
