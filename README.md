# Goodwill Messages Validation Portal — populated Flask MVP

## Included
- **59 deduplicated records** extracted from the supplied WhatsApp export and the chronological extraction document.
- Seven repeated/superseded source entries consolidated into their original records.
- Public exact-full-name search (not partial search) to reduce exposure of other contributors' records.
- Matching public result displays the full name, available goodwill message and any matched picture/artwork.
- WhatsApp complaint link to **2347046296761**, with a prefilled checklist for full name, complete message, explanation and payment proof where applicable.
- Private committee dashboard to edit, hide/publish records and add missing records.
- WhatsApp media ZIP importer that matches original media filenames to the attachment references in the extracted data.
- SQLite database by default; optional PostgreSQL through `DATABASE_URL`.

## Records and publication status
The 59 records are automatically seeded when the application first starts with an empty database. 34 records have message text in the extracted document; 31 are initially published because they have both an identified owner and message text. Incomplete or unidentified records remain in the private dashboard, hidden until the committee reviews them.

The importer preserves source numbers, placement/payment notes, business details, attachment filename references and extraction notes for committee review. It does not invent missing message text or assign ambiguous media.

## Actual pictures are still required
The WhatsApp text export contains attachment filenames and "Media omitted" placeholders, not the actual image/PDF bytes. The actual media files were not present in the available source files when this package was built.

To add them:
1. In WhatsApp, export or collect the original chat media files.
2. Put the original files in a ZIP archive, preserving their original filenames.
3. Sign in to the committee dashboard and choose **Import WhatsApp pictures**.
4. Upload the ZIP. The importer links files only where the exact filename is referenced by a record.
5. Review the matched images before publishing the related records.

Files without an exact filename match are reported as unmatched. If a filename is absent or the export only says "Media omitted", the committee must manually upload and associate the image with the correct record.

## Local setup
1. Python 3.10+.
2. `python -m venv .venv` and activate it.
3. `pip install -r requirements.txt`
4. Set environment variables using `.env.example` as a guide:
   - `SECRET_KEY` (long random value)
   - `ADMIN_USERNAME`
   - `ADMIN_PASSWORD` (strong password)
5. Run `python app.py`; open `/admin/login` to manage records.

The database tables and initial 59 records are created automatically on first startup. The first administrator is created from the environment variables on first startup.

## Existing hosting / WSGI
- Upload this project folder to your hosting account.
- Create a Python application using the hosting control panel.
- Install `requirements.txt` in its virtual environment.
- Set `SECRET_KEY`, `ADMIN_USERNAME`, and `ADMIN_PASSWORD` in the hosting environment.
- Set the WSGI entry point to import `app` from `wsgi.py`.
- Ensure `instance/` and `static/uploads/` are writable and backed up.
- Enable HTTPS. Do not use Flask's development server in production.

## Privacy
This is name-only lookup, not identity authentication. Anyone who knows a contributor's exact full name may be able to retrieve that published record. The public search supports partial-name typing and suggestions. If an exact name matches more than one published record, no record is shown and the visitor is directed to the committee for manual verification.

Publish only content approved for public display. Never upload payment receipts, phone numbers or private committee notes as public images. Payment receipts should be sent to the committee through WhatsApp, not placed in the public media gallery.

## Current limitations
- The source export did not contain actual image files, so images must still be supplied in a ZIP or uploaded manually.
- Payment reconciliation and complaint tracking are handled manually through WhatsApp.
- Add rate limiting, audit history and database migrations before expanding to multiple administrators or high-traffic production use.
- Back up both `instance/goodwill.sqlite` and `static/uploads/`.

## Updated page viewer and WhatsApp folder processing
- All 59 seed records are now marked published.
- Records whose owner was not stated are labelled **No name**.
- Empty source messages receive a generic anniversary greeting. These are generated wording, not recovered original submissions; review them before treating them as contributor-authored.
- Public **View anniversary pages** opens a numbered, scrollable chronological viewer with name, message, placement information and attached pictures/PDFs.
- Paste image files into `WhatsApp_Images_To_Import` with their original filenames. Sign in to the committee dashboard and click **Process WhatsApp Images folder** to match exact filenames against extracted references.
- For an existing database, run `python refresh_seed.py` once after deploying this version. It updates the 59 seeded records and preserves attachment rows. Back up the database first.


## Default administrator login
On a fresh database, the application automatically creates an administrator account with username `admin` and password `1`. The password is stored as a Werkzeug password hash, not as plain text. Existing admin accounts are not overwritten on restart. Change this temporary password before production use. To choose another initial login, set `ADMIN_USERNAME` and `ADMIN_PASSWORD` before the first startup.

## Anniversary page viewer
The public anniversary viewer separates Full Pages, Half Pages, Quarter Pages, Eighth Pages, and Other / Size Not Stated into vertical sections. Entries remain in chronological source order within each section and are separated by horizontal rules.


## Attachment review and editing (updated)

- The admin dashboard includes **Review / assign files**. After copying all WhatsApp media into `WhatsApp_Images_To_Import`, click **Process WhatsApp Images folder**. The scanner sorts filenames alphabetically, matches filenames after Unicode/mojibake normalization, and links only records whose source notes support a confident match.
- Files with uncertain ownership are intentionally not auto-linked. Open **Review / assign files** to preview each remaining image/PDF and select the correct contributor record manually. This prevents one WhatsApp image from being incorrectly attached to multiple nearby messages.
- On `/admin/<record-id>/edit`, existing image attachments display as previews and PDFs have open links. Each attachment has its own **Replace attachment** and **Delete attachment** controls. Uploading a new file in the main form adds an additional attachment; it does not silently replace an existing one.
- The three files reported in the previous scan are expected to resolve as follows after updating the application and scanning again: the PDF filename with the garbled apostrophe should now match record 7 after filename normalization; `IMG-20261127-WA0002.jpg` and `IMG-20261210-WA0037.jpg` remain for manual assignment because the source extraction records their ownership as uncertain. Review those two previews and select the correct records rather than relying on sequence alone.
- Keep a backup of the database and `static/uploads` before replacing the application files.


## Latest privacy and media-storage behaviour
- `/anniversary-pages` now requires an authenticated administrator session; unauthenticated visitors are redirected to committee login. The navigation link is shown only to signed-in administrators.
- The WhatsApp staging folder is a temporary import location. After a file is successfully linked and its permanent copy is verified in `static/uploads`, the staging copy is deleted to avoid storing two copies on the server. Unmatched files remain in `WhatsApp_Images_To_Import` for manual review.
- When a staging file corresponds to an existing attachment row but its permanent file is missing, folder processing restores the missing permanent file using the staged original before removing the staging copy. This helps repair the 404 image links without deleting attachment records.
- Back up `instance/goodwill.sqlite` and `static/uploads` before deployment.
