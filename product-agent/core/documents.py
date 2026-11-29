"""Parse manuals into traceable sections. Images are never invented by the LLM."""
from pathlib import Path
import re
import os
import zipfile
from threading import Lock

_ocr_engine = None
_ocr_lock = Lock()

def release_ocr():
    global _ocr_engine
    with _ocr_lock:
        _ocr_engine = None

def ocr_page(page):
    global _ocr_engine
    import pymupdf as fitz
    import numpy as np
    from rapidocr import RapidOCR
    # Render to ~1800 px width for CJK text; return recognized lines in reading order.
    scale = min(3, 1800 / page.rect.width)
    pix = page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
    pixels = np.frombuffer(pix.samples, dtype=np.uint8).reshape(pix.height, pix.width, pix.n)
    with _ocr_lock:
        if _ocr_engine is None:
            # Use predownloaded PP-OCRv6 weights, bounded threads, no runtime network.
            models = Path(os.getenv('PRODUCT_AGENT_OCR_PATH', 'E:/CodexWork/models/RapidOCR'))
            if not (models / 'PP-OCRv6_rec_small.onnx').exists():
                raise ValueError('OCR 模型未安装，请运行 scripts/download_models.py。')
            _ocr_engine = RapidOCR(params={
                'EngineConfig.onnxruntime.intra_op_num_threads': 4,
                'EngineConfig.onnxruntime.inter_op_num_threads': 1,
                'Global.log_level': 'warning',
                'Det.model_path': str(models / 'PP-OCRv6_det_small.onnx'),
                'Cls.model_path': str(models / 'ch_ppocr_mobile_v2.0_cls_mobile.onnx'),
                'Rec.model_path': str(models / 'PP-OCRv6_rec_small.onnx'),
            })
        result = _ocr_engine(pixels)
    lines = list(result.txts or [])
    # Landscape booklet scans can contain two independent columns. Only reorder
    # when a clear central gutter exists, without a wide line spanning both halves.
    if lines and result.boxes is not None and pix.width / pix.height > 1.3:
        boxes = np.asarray(result.boxes)
        left = boxes[:, :, 0].min(axis=1)
        right = boxes[:, :, 0].max(axis=1)
        centers = (left + right) / 2
        spans_gutter = (left < pix.width * .45) & (right > pix.width * .55) & ((right-left) > pix.width * .25)
        if not spans_gutter.any() and (centers < pix.width / 2).sum() >= 5 and (centers >= pix.width / 2).sum() >= 5:
            lines = [line for i, line in enumerate(lines) if centers[i] < pix.width / 2] + [''] + [line for i, line in enumerate(lines) if centers[i] >= pix.width / 2]
    return '\n'.join(lines), [round(float(score), 3) for score in (result.scores or [])]


def split_text(text: str, size: int = 400, overlap: int = 60) -> list[str]:
    text = re.sub(r'[ \t]+', ' ', text).strip()
    parts = []
    while len(text) > size:
        # Prefer a sentence/step boundary, while keeping a bounded overlap.
        cut = max(text.rfind('\n', size // 2, size), text.rfind('。', size // 2, size))
        cut = cut + 1 if cut >= size // 2 else size
        parts.append(text[:cut].strip())
        text = text[max(cut - overlap, 1):]
    if text.strip():
        parts.append(text.strip())
    return parts


def parse_manual(path: Path, assets: Path, size=400, overlap=60) -> tuple[list[dict], list[str]]:
    assets.mkdir(parents=True, exist_ok=True)
    sections, warnings = [], []
    suffix = path.suffix.lower()
    if suffix in {'.txt', '.md'}:
        raw = path.read_bytes()
        try:
            text = raw.decode('utf-8-sig')
        except UnicodeDecodeError:
            text = raw.decode('gb18030')
        title, lines, start = '正文', [], 1
        for number, line in enumerate(text.splitlines(), 1):
            if re.match(r'^#{1,6}\s+', line):
                if lines:
                    sections.append({'section': title, 'text': '\n'.join(lines), 'location': f'第 {start} 行起', 'images': []})
                title, lines, start = line.lstrip('# ').strip(), [], number
            else:
                lines.append(line)
        sections.append({'section': title, 'text': '\n'.join(lines), 'location': f'第 {start} 行起', 'images': []})
    elif suffix == '.docx':
        from docx import Document
        from docx.oxml.ns import qn
        from PIL import Image
        from io import BytesIO
        with zipfile.ZipFile(path) as archive:
            if sum(i.file_size for i in archive.infolist()) > 80 * 1024 * 1024:
                raise ValueError('DOCX 解压后超过 80 MB，请拆分文档。')
        doc = Document(path)
        current = {'section': '正文', 'text': '', 'location': '段落 1 起', 'images': []}
        paragraph = 0
        for block in doc.element.body:
            if block.tag == qn('w:p'):
                paragraph += 1
                text = ''.join(t.text or '' for t in block.iter(qn('w:t')))
                style = block.find('.//' + qn('w:pStyle'))
                heading = style is not None and re.match(r'Heading|标题', style.get(qn('w:val'), ''), re.I)
                if heading:
                    sections.append(current)
                    current = {'section': text, 'text': '', 'location': f'段落 {paragraph} 起', 'images': []}
                else:
                    current['text'] += text + '\n'
                for blip in block.iter(qn('a:blip')):
                    ref = blip.get(qn('r:embed'))
                    if not ref or ref not in doc.part.related_parts:
                        continue
                    name = f'image-{paragraph}-{len(current["images"])}.png'
                    try:
                        with Image.open(BytesIO(doc.part.related_parts[ref].blob)) as im:
                            im.convert('RGB').save(assets / name)
                        current['images'].append({'file': name, 'caption': f'{current["section"]} · 章节插图', 'kind': 'section_image'})
                    except (OSError, ValueError):
                        warnings.append(f'段落 {paragraph} 的图片格式暂不支持，请转换为 PNG/JPEG。')
            elif block.tag == qn('w:tbl'):
                for row in block.findall(qn('w:tr')):
                    current['text'] += ' | '.join(''.join(t.text or '' for t in cell.iter(qn('w:t'))) for cell in row.findall(qn('w:tc'))) + '\n'
        sections.append(current)
        if any(s['images'] for s in sections):
            warnings.append('DOCX 配图按标题章节关联；同章有多项操作时，请核对对应关系。')
    elif suffix == '.pdf':
        import pymupdf as fitz
        with fitz.open(path) as pdf:
            if pdf.needs_pass:
                raise ValueError('PDF 已加密，请先提供可读取版本。')
            if len(pdf) > 300:
                raise ValueError('单个 PDF 最多 300 页，请拆分后上传。')
            for number, page in enumerate(pdf, 1):
                if number == 1 or number % 10 == 0:
                    print(f'  Parsing page {number}/{len(pdf)}', flush=True)
                text = page.get_text(sort=False).strip()
                image_area = max((fitz.Rect(info['bbox']).get_area() for info in page.get_image_info()), default=0)
                needs_ocr = len(text) < 100 or (len(text) < 300 and image_area > page.rect.get_area() * 0.65)
                ocr_used, confidence = False, []
                if needs_ocr:
                    recognized, confidence = ocr_page(page)
                    if len(recognized) > len(text):
                        text, ocr_used = recognized, True
                        warnings.append(f'第 {number} 页使用本地 OCR，数字、按钮名称及步骤需核对原图。')
                name = f'page-{number}.jpg'
                page.get_pixmap(matrix=fitz.Matrix(min(2, 1200 / page.rect.width), min(2, 1200 / page.rect.width)), alpha=False).save(assets / name, jpg_quality=85)
                if len(text) < 10:
                    warnings.append(f'第 {number} 页提取及 OCR 均未得到足够文字，已保留原页图片供检查。')
                    continue
                title = next((line.strip() for line in text.splitlines() if len(line.strip()) > 2 and not line.strip().isdigit()), f'第 {number} 页')[:90]
                sections.append({'section': title, 'text': text, 'location': f'第 {number} 页', 'page': number, 'ocr': ocr_used, 'ocr_confidence': min(confidence) if confidence else None,
                                 'images': [{'file': name, 'caption': f'原文第 {number} 页（整页参考）', 'kind': 'page_reference'}]})
        warnings.append('PDF 返回原文整页预览，保留矢量图与版面；整页不是精确步骤配图，请结合引用文字核对。')
    else:
        raise ValueError('支持 PDF、DOCX、TXT、MD 文件。')
    chunks = []
    for section in sections:
        for text in split_text(section['text'], size, overlap):
            chunks.append({**section, 'id': str(len(chunks) + 1), 'text': text})
    if not chunks:
        raise ValueError('文档没有可索引的正文。')
    if len(chunks) > 5000:
        raise ValueError('文档片段过多，请拆分文件。')
    return chunks, warnings
