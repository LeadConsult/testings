import os, secrets, re, zipfile, unicodedata, shutil
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote
from flask import Flask, render_template, request, redirect, url_for, flash, send_from_directory
from flask_sqlalchemy import SQLAlchemy
from flask_login import LoginManager, UserMixin, login_user, logout_user, login_required, current_user
from flask_wtf import FlaskForm, CSRFProtect
from flask_wtf.file import FileField, FileAllowed
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename
from wtforms import StringField, PasswordField, TextAreaField, SelectField, SubmitField
from wtforms.validators import DataRequired, Length, Optional

db = SQLAlchemy()
login = LoginManager()
csrf = CSRFProtect()
ROOT = Path(__file__).resolve().parent
UPLOADS = ROOT / "static" / "uploads"
WHATSAPP_FOLDER = ROOT / "WhatsApp_Images_To_Import"
UPLOADS.mkdir(parents=True, exist_ok=True)
WHATSAPP_FOLDER.mkdir(parents=True, exist_ok=True)
ALLOWED_MEDIA = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    password_hash = db.Column(db.String(255), nullable=False)
    def set_password(self, value):
        self.password_hash = generate_password_hash(value)
    def check_password(self, value):
        return check_password_hash(self.password_hash, value)

class Record(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    source_number = db.Column(db.Integer, unique=True)
    full_name = db.Column(db.String(180), nullable=False, index=True)
    message = db.Column(db.Text, nullable=False, default="")
    date_time = db.Column(db.String(100))
    placement_info = db.Column(db.String(500))
    attachment_reference = db.Column(db.Text)
    business_details = db.Column(db.Text)
    admin_notes = db.Column(db.Text)
    published = db.Column(db.Boolean, nullable=False, default=False)
    attachments = db.relationship("RecordAttachment", backref="record", cascade="all, delete-orphan")
    validation = db.relationship("RecordValidation", backref="record", uselist=False, cascade="all, delete-orphan")

class RecordValidation(db.Model):
    """One public confirmation per record; no contributor personal data is collected."""
    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("record.id"), nullable=False, unique=True)
    validated_at = db.Column(db.DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

class RecordAttachment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    record_id = db.Column(db.Integer, db.ForeignKey("record.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    file_type = db.Column(db.String(20), nullable=False)

class LoginForm(FlaskForm):
    username = StringField("Username", validators=[DataRequired(), Length(max=80)])
    password = PasswordField("Password", validators=[DataRequired()])
    submit = SubmitField("Sign in")

class RecordForm(FlaskForm):
    full_name = StringField("Full name", validators=[DataRequired(), Length(max=180)])
    message = TextAreaField("Goodwill message", validators=[Optional()])
    placement = SelectField("Advert placement", choices=[("Full Page", "Full Page"), ("Half Page", "Half Page"), ("Quarter Page", "Quarter Page"), ("Eighth Page", "Eighth Page"), ("Other / Size Not Stated", "Other / Size Not Stated")], validators=[DataRequired()])
    image = FileField("Add picture / artwork", validators=[Optional(), FileAllowed(["jpg", "jpeg", "png", "webp", "pdf"])])
    image_note = StringField("Attachment note (optional)", validators=[Optional(), Length(max=255)])
    submit = SubmitField("Save record")

class MediaZipForm(FlaskForm):
    archive = FileField("WhatsApp media ZIP", validators=[DataRequired(), FileAllowed(["zip"], "Upload a ZIP archive.")])
    submit = SubmitField("Match and import media")

def placement_category(value):
    placement = (value or "").lower().replace("⅛", "1/8")
    if "full page" in placement:
        return "Full Page"
    if "half page" in placement:
        return "Half Page"
    if "quarter page" in placement:
        return "Quarter Page"
    if "1/8 page" in placement or "eighth page" in placement:
        return "Eighth Page"
    return "Other / Size Not Stated"

def save_upload(file_storage):
    original = secure_filename(file_storage.filename or "")
    if not original:
        return None
    ext = Path(original).suffix.lower()
    if ext not in ALLOWED_MEDIA:
        return None
    filename = f"{secrets.token_hex(16)}{ext}"
    file_storage.save(UPLOADS / filename)
    return filename

def extract_referenced_filenames(reference_text):
    if not reference_text:
        return []
    # Capture filenames even when preceded by words such as "and" in a note.
    pattern = r"([A-Za-z0-9][A-Za-z0-9_().’'! -]*?\.(?:jpg|jpeg|png|webp|pdf))"
    found = []
    for match in re.findall(pattern, reference_text, flags=re.IGNORECASE):
        name = Path(match.strip().strip('"“”')).name
        name = re.sub(r"^(?:and|or)\s+", "", name, flags=re.IGNORECASE)
        name = re.sub(r"\s*\([^)]*\)\s*$", "", name).strip()
        if name and name not in found:
            found.append(name)
    return found

def normalize_filename(value):
    """Normalize Unicode and common UTF-8/Windows-1252 mojibake for filename matching."""
    value = unicodedata.normalize("NFKC", str(value or "")).strip().strip('"“”')
    # Repair the common case where UTF-8 bytes were decoded as Windows-1252/Latin-1.
    for encoding in ("cp1252", "latin-1"):
        try:
            repaired = value.encode(encoding).decode("utf-8")
            if repaired:
                value = repaired
                break
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
    return re.sub(r"[^a-z0-9]", "", value.casefold())

def record_filename_matches(record, original):
    refs = extract_referenced_filenames(record.attachment_reference)
    target = normalize_filename(original)
    if not any(normalize_filename(ref) == target for ref in refs):
        return False
    # Do not auto-assign files where the extraction explicitly records uncertain ownership.
    uncertainty = ("not explicit", "not fully clear", "not confirmed", "exact ownership",
                   "precise image-to-owner", "exact mapping", "ownership is unclear",
                   "association is not confirmed")
    note = (record.attachment_reference or "").casefold()
    return not any(flag in note for flag in uncertainty)

def attach_file_to_record(path, original, record):
    ext = Path(original).suffix.lower()
    stored = f"{secrets.token_hex(16)}{ext}"
    shutil.copy2(path, UPLOADS / stored)
    db.session.add(RecordAttachment(record_id=record.id, filename=stored,
                                    original_filename=original, file_type=ext))
    return stored

def seed_initial_records():
    # Idempotent: import the extracted/deduplicated dataset only into an empty table.
    if Record.query.first():
        return
    import json
    seed_file = ROOT / "seed_records.json"
    if not seed_file.exists():
        return
    records = json.loads(seed_file.read_text(encoding="utf-8"))
    for item in records:
        r = Record(
            source_number=item["source_number"],
            full_name=item["full_name"],
            message=item.get("message", ""),
            date_time=item.get("date_time", ""),
            placement_info=item.get("placement_info", ""),
            attachment_reference=item.get("attachment_reference", ""),
            business_details=item.get("business_details", ""),
            admin_notes=item.get("admin_notes", ""),
            published=bool(item.get("published", False))
        )
        db.session.add(r)
    db.session.commit()

@login.user_loader
def load_user(uid):
    return db.session.get(Admin, int(uid))

def create_app():
    app = Flask(__name__, instance_relative_config=True)
    app.config.update(
        SECRET_KEY=os.environ.get("SECRET_KEY", "CHANGE-ME-BEFORE-PRODUCTION"),
        SQLALCHEMY_DATABASE_URI=os.environ.get(
            "DATABASE_URL",
            f"sqlite:///{(Path(app.instance_path) / 'goodwill.sqlite').as_posix()}"
        ),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=40 * 1024 * 1024,
        WHATSAPP_NUMBER="2349114870263"
    )
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    login.init_app(app)
    csrf.init_app(app)
    login.login_view = "admin_login"

    with app.app_context():
        db.create_all()
        seed_initial_records()
        # Seed a usable administrator on every fresh installation.
        # Existing accounts are not overwritten on subsequent starts.
        seed_username = os.environ.get("ADMIN_USERNAME", "admin")
        seed_password = os.environ.get("ADMIN_PASSWORD", "1")
        if not Admin.query.filter_by(username=seed_username).first():
            admin = Admin(username=seed_username)
            admin.set_password(seed_password)
            db.session.add(admin)
            db.session.commit()

    @app.route("/")
    def index():
        return render_template("index.html")

    @app.route("/search")
    def search():
        q = request.args.get("name", "").strip()
        record = None
        ambiguous = False
        matches = []
        if q:
            # Partial-name search is limited to records matching the submitted query.
            matches = Record.query.filter(
                Record.published.is_(True),
                db.func.lower(Record.full_name).contains(q.lower())
            ).order_by(Record.full_name).limit(20).all()
            if len(matches) == 1:
                record = matches[0]
            elif len(matches) > 1:
                ambiguous = True
        return render_template("search.html", q=q, record=record, matches=matches,
                               searched=bool(q), ambiguous=ambiguous)

    @app.route("/record/<int:rid>/validate", methods=["POST"])
    def validate_record(rid):
        record = db.get_or_404(Record, rid)
        if not record.published:
            flash("This record is not available for public validation.", "warning")
            return redirect(url_for("index"))
        existing = RecordValidation.query.filter_by(record_id=record.id).first()
        if existing is None:
            db.session.add(RecordValidation(record_id=record.id))
            db.session.commit()
            flash("Thank you. This record has been marked as validated.", "success")
        else:
            flash("This record has already been marked as validated. Thank you.", "info")
        return redirect(url_for("search", name=record.full_name))

    @app.route("/validation")
    @login_required
    def validation_page():
        # This is a separate public list: only records explicitly validated
        # through the public validation action are displayed here.
        records = Record.query.join(
            RecordValidation, Record.id == RecordValidation.record_id
        ).filter(
            Record.published.is_(True)
        ).order_by(
            Record.source_number.is_(None), Record.source_number.asc(), Record.id.asc()
        ).all()
        return render_template("validation.html", records=records)

    @app.route("/anniversary-pages")
    @login_required
    def anniversary_pages():
        # Page Viewer is the complete published collection, regardless of
        # whether each record has been validated.
        records = Record.query.filter_by(published=True).order_by(
            Record.source_number.is_(None), Record.source_number.asc(), Record.id.asc()
        ).all()
        section_order = [
            "Full Page", "Half Page", "Quarter Page", "Eighth Page",
            "Other / Size Not Stated"
        ]
        grouped = {heading: [] for heading in section_order}
        for record in records:
            grouped[placement_category(record.placement_info)].append(record)
        groups = [(heading, grouped[heading]) for heading in section_order]
        return render_template("anniversary_pages.html", records=records, groups=groups)

    @app.route("/admin/process-folder", methods=["POST"])
    @login_required
    def process_folder():
        matched = 0
        unmatched = []
        files = sorted((p for p in WHATSAPP_FOLDER.iterdir()
                        if p.is_file() and p.suffix.lower() in ALLOWED_MEDIA),
                       key=lambda p: p.name.casefold())
        records = Record.query.order_by(Record.source_number.asc(), Record.id.asc()).all()
        processed_sources = []
        for path in files:
            original = path.name
            # First repair any existing database links whose permanent upload file is missing.
            target_normalized = normalize_filename(original)
            existing_links = [a for a in RecordAttachment.query.all()
                              if normalize_filename(a.original_filename) == target_normalized]
            repaired_or_present = False
            if existing_links:
                for attachment in existing_links:
                    permanent_path = UPLOADS / attachment.filename
                    if not permanent_path.is_file():
                        shutil.copy2(path, permanent_path)
                    if permanent_path.is_file():
                        repaired_or_present = True
                if repaired_or_present:
                    processed_sources.append(path)
                    continue

            linked = [r for r in records if record_filename_matches(r, original)]
            if not linked:
                unmatched.append(original)
                continue
            for r in linked:
                already = RecordAttachment.query.filter_by(
                    record_id=r.id, original_filename=original
                ).first()
                if already:
                    permanent_path = UPLOADS / already.filename
                    if not permanent_path.is_file():
                        shutil.copy2(path, permanent_path)
                    continue
                attach_file_to_record(path, original, r)
                matched += 1
            processed_sources.append(path)
        db.session.commit()
        # The permanent copy in static/uploads is now canonical. Remove staging copies
        # only after the database transaction succeeds and every linked file exists.
        for source_path in processed_sources:
            source_normalized = normalize_filename(source_path.name)
            linked_rows = [a for a in RecordAttachment.query.all()
                           if normalize_filename(a.original_filename) == source_normalized]
            if linked_rows and all((UPLOADS / row.filename).is_file() for row in linked_rows):
                source_path.unlink(missing_ok=True)
        flash(f"Folder scan complete: {matched} attachment link(s) created. {len(unmatched)} file(s) need manual review. Processed source copies were removed from the WhatsApp staging folder.", "success" if not unmatched else "warning")
        if unmatched:
            flash("Unmatched files: " + ", ".join(unmatched[:25]), "warning")
        return redirect(url_for("media_review"))

    @app.route("/admin/staged-media/<path:filename>")
    @login_required
    def staged_media(filename):
        return send_from_directory(WHATSAPP_FOLDER, filename)

    @app.route("/admin/media-review", methods=["GET", "POST"])
    @login_required
    def media_review():
        if request.method == "POST":
            filename = request.form.get("filename", "")
            record_id = request.form.get("record_id", type=int)
            path = WHATSAPP_FOLDER / filename
            # Restrict to a basename inside the designated staging folder.
            if Path(filename).name != filename or "/" in filename or "\\" in filename or not path.is_file() or path.suffix.lower() not in ALLOWED_MEDIA:
                flash("The selected staging file is unavailable or invalid.", "danger")
                return redirect(url_for("media_review"))
            record = db.get_or_404(Record, record_id)
            if not RecordAttachment.query.filter_by(record_id=record.id, original_filename=filename).first():
                attach_file_to_record(path, filename, record)
                db.session.commit()
                # Keep only the canonical permanent upload after a successful assignment.
                if RecordAttachment.query.filter_by(record_id=record.id, original_filename=filename).first():
                    path.unlink(missing_ok=True)
                flash(f"{filename} linked to {record.full_name}; staging copy removed.", "success")
            else:
                flash("That file is already linked to this record.", "info")
            return redirect(url_for("media_review"))

        staged = sorted((p for p in WHATSAPP_FOLDER.iterdir()
                         if p.is_file() and p.suffix.lower() in ALLOWED_MEDIA),
                        key=lambda p: p.name.casefold())
        # Files already linked to at least one record do not need manual assignment.
        linked_names = {normalize_filename(a.original_filename)
                        for a in RecordAttachment.query.all()}
        pending = [p for p in staged if normalize_filename(p.name) not in linked_names]
        records = Record.query.order_by(Record.source_number.asc(), Record.id.asc()).all()
        return render_template("media_review.html", pending=pending, records=records,
                               staged_count=len(staged), linked_count=RecordAttachment.query.count())

    @app.route("/admin/attachment/<int:aid>/delete", methods=["POST"])
    @login_required
    def delete_attachment(aid):
        attachment = db.get_or_404(RecordAttachment, aid)
        rid = attachment.record_id
        stored_path = UPLOADS / attachment.filename
        db.session.delete(attachment)
        db.session.commit()
        # Remove the stored binary only when no other record references it.
        if not RecordAttachment.query.filter_by(filename=attachment.filename).first():
            stored_path.unlink(missing_ok=True)
        flash("Attachment deleted from this record.", "success")
        return redirect(url_for("edit_record", rid=rid))

    @app.route("/admin/attachment/<int:aid>/replace", methods=["POST"])
    @login_required
    def replace_attachment(aid):
        attachment = db.get_or_404(RecordAttachment, aid)
        replacement = request.files.get("replacement")
        if not replacement or not replacement.filename:
            flash("Choose a replacement image or PDF first.", "warning")
            return redirect(url_for("edit_record", rid=attachment.record_id))
        new_filename = save_upload(replacement)
        if not new_filename:
            flash("Unsupported replacement file. Use JPG, PNG, WEBP or PDF.", "danger")
            return redirect(url_for("edit_record", rid=attachment.record_id))
        old_filename = attachment.filename
        attachment.filename = new_filename
        attachment.original_filename = secure_filename(replacement.filename)
        attachment.file_type = Path(new_filename).suffix.lower()
        db.session.commit()
        if not RecordAttachment.query.filter_by(filename=old_filename).first():
            (UPLOADS / old_filename).unlink(missing_ok=True)
        flash("Attachment replaced successfully.", "success")
        return redirect(url_for("edit_record", rid=attachment.record_id))

    @app.route("/contact")
    def contact():
        msg = (
            "Hello, I am contacting the Goodwill/Advert Messages Validation Committee regarding................................\n\n"
            "Below is my:\n"
            "1. Payment Receipt/Proof of Payment\n"
            "2. Full name/Advert name\n"
            "3. Goodwill message/Advert\n"
            "4. If applicable, Your Picture"
        )
        return redirect(
            f"https://wa.me/{app.config['WHATSAPP_NUMBER']}?text={quote(msg)}"
        )

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        form = LoginForm()
        if form.validate_on_submit():
            admin = Admin.query.filter_by(username=form.username.data.strip()).first()
            if admin and admin.check_password(form.password.data):
                login_user(admin)
                return redirect(url_for("dashboard"))
            flash("Incorrect username or password.", "danger")
        return render_template("login.html", form=form)

    @app.route("/admin/logout", methods=["POST"])
    @login_required
    def admin_logout():
        logout_user()
        return redirect(url_for("index"))

    @app.route("/admin")
    @login_required
    def dashboard():
        records = Record.query.order_by(Record.full_name, Record.id).all()
        return render_template(
            "admin.html", records=records, total=len(records),
            published=sum(1 for r in records if r.published),
            attachments=RecordAttachment.query.count()
        )

    @app.route("/admin/new", methods=["GET", "POST"])
    @login_required
    def new_record():
        form = RecordForm()
        if form.validate_on_submit():
            r = Record(
                full_name=form.full_name.data.strip(),
                message=(form.message.data or "").strip(),
                placement_info=form.placement.data,
                attachment_reference=(form.image_note.data or "").strip()
            )
            db.session.add(r)
            db.session.flush()
            filename = save_upload(form.image.data) if form.image.data else None
            if filename:
                db.session.add(RecordAttachment(
                    record_id=r.id, filename=filename,
                    original_filename=secure_filename(form.image.data.filename),
                    file_type=Path(filename).suffix.lower()
                ))
            db.session.commit()
            flash("Record saved.", "success")
            return redirect(url_for("dashboard"))
        return render_template("record_form.html", form=form, heading="Add record", record=None)

    @app.route("/admin/<int:rid>/edit", methods=["GET", "POST"])
    @login_required
    def edit_record(rid):
        r = db.get_or_404(Record, rid)
        form = RecordForm(obj=r)
        if request.method == "GET":
            form.placement.data = placement_category(r.placement_info)
        if form.validate_on_submit():
            r.full_name = form.full_name.data.strip()
            r.message = (form.message.data or "").strip()
            r.placement_info = form.placement.data
            if form.image_note.data:
                r.attachment_reference = form.image_note.data.strip()
            if form.image.data:
                filename = save_upload(form.image.data)
                if filename:
                    db.session.add(RecordAttachment(
                        record_id=r.id, filename=filename,
                        original_filename=secure_filename(form.image.data.filename),
                        file_type=Path(filename).suffix.lower()
                    ))
            db.session.commit()
            flash("Record updated.", "success")
            return redirect(url_for("dashboard"))
        return render_template("record_form.html", form=form, heading="Edit record", record=r)

    @app.route("/admin/<int:rid>/toggle", methods=["POST"])
    @login_required
    def toggle(rid):
        r = db.get_or_404(Record, rid)
        r.published = not r.published
        db.session.commit()
        return redirect(url_for("dashboard"))

    @app.route("/admin/import-media", methods=["GET", "POST"])
    @login_required
    def import_media():
        form = MediaZipForm()
        matched = 0
        unmatched = []
        if form.validate_on_submit():
            upload = form.archive.data
            try:
                with zipfile.ZipFile(upload.stream) as archive:
                    for info in archive.infolist():
                        if info.is_dir():
                            continue
                        original = Path(info.filename).name
                        ext = Path(original).suffix.lower()
                        if ext not in ALLOWED_MEDIA:
                            continue
                        linked_records = []
                        for r in Record.query.all():
                            if record_filename_matches(r, original):
                                linked_records.append(r)
                        if not linked_records:
                            unmatched.append(original)
                            continue
                        # Save one safe copy; associate it with every record explicitly referencing it.
                        stored = f"{secrets.token_hex(16)}{ext}"
                        target = UPLOADS / stored
                        with archive.open(info) as src, target.open("wb") as dst:
                            dst.write(src.read())
                        for r in linked_records:
                            exists = RecordAttachment.query.filter_by(
                                record_id=r.id, original_filename=original
                            ).first()
                            if not exists:
                                db.session.add(RecordAttachment(
                                    record_id=r.id, filename=stored,
                                    original_filename=original, file_type=ext
                                ))
                                matched += 1
                db.session.commit()
                flash(f"Media import complete: {matched} record attachment link(s) matched.", "success")
            except zipfile.BadZipFile:
                flash("That file is not a valid ZIP archive.", "danger")
        return render_template("media_import.html", form=form, unmatched=unmatched, matched=matched)

    return app

app = create_app()
if __name__ == "__main__":
    app.run()
