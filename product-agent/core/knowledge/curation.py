"""Optional human-checked page overrides, kept as knowledge data rather than prompt rules."""
import json
from pathlib import Path
import pymupdf as fitz

def apply_page_overrides(filename, original, assets, chunks, override_dir):
    source = Path(override_dir) / (filename + '.json')
    if not source.exists():
        return chunks, False
    overrides = json.loads(source.read_text(encoding='utf8'))
    pages = {row['page'] for row in overrides['sections']}
    result = [c for c in chunks if c.get('page') not in pages]
    with fitz.open(original) as pdf:
        for number, row in enumerate(overrides['sections'], 1):
            pictures = []
            for i, crop in enumerate(row['crops'], 1):
                name = f'curated-{number}-{i}.jpg'
                pdf[row['page'] - 1].get_pixmap(matrix=fitz.Matrix(3, 3), clip=fitz.Rect(crop['rect']), alpha=False).save(assets / name, jpg_quality=92)
                pictures.append({'file': name, 'caption': crop['caption'], 'kind': 'verified_crop'})
            result.append({'id': '', 'section': row['section'], 'text': row['text'], 'page': row['page'],
                           'location': f'第 {row["page"]} 页 · 已核对步骤与插图', 'images': pictures, 'ocr': False,
                           'curation_note': overrides['note']})
    result.sort(key=lambda c: c.get('page', 0))
    for i, c in enumerate(result, 1): c['id'] = str(i)
    return result, True
