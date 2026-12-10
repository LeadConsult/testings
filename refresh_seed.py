"""One-time refresh of the 59 source records after deploying the revised seed.
Preserves existing RecordAttachment rows and manual records without source_number.
Run: python refresh_seed.py
"""
import json
from app import app, db, Record

with app.app_context():
    seed = json.loads((__import__('pathlib').Path(__file__).parent / 'seed_records.json').read_text(encoding='utf-8'))
    created = updated = 0
    for item in seed:
        record = Record.query.filter_by(source_number=item['source_number']).first()
        if record is None:
            record = Record(source_number=item['source_number'])
            db.session.add(record)
            created += 1
        else:
            updated += 1
        record.full_name = item['full_name']
        record.message = item.get('message', '')
        record.date_time = item.get('date_time', '')
        record.placement_info = item.get('placement_info', '')
        record.attachment_reference = item.get('attachment_reference', '')
        record.business_details = item.get('business_details', '')
        record.admin_notes = item.get('admin_notes', '')
        record.published = True
    db.session.commit()
    print(f'Refresh complete: {created} created, {updated} updated; all seeded records published.')
