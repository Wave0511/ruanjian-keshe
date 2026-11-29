"""Download the pinned official weights; no remote Python code is executed."""
from pathlib import Path
import argparse
import json
import urllib.request

def download_large(url, dest):
    """Bound individual HTTP reads and resume partial weight files by byte count."""
    part = dest.with_suffix(dest.suffix + '.part')
    offset = part.stat().st_size if part.exists() else 0
    total = None
    while total is None or offset < total:
        end = offset + 16 * 1024 * 1024 - 1
        request = urllib.request.Request(url + f'?download=true&offset={offset}', headers={'Range': f'bytes={offset}-{end}'})
        with urllib.request.urlopen(request, timeout=60) as response:
            if response.status != 206:
                raise RuntimeError('Server did not honor resumable range download.')
            content_range = response.headers['Content-Range']
            if not content_range.startswith(f'bytes {offset}-'):
                raise RuntimeError('Unexpected download offset.')
            total = int(content_range.split('/')[-1])
            data = response.read()
            expected = min(end + 1, total) - offset
            if len(data) != expected:
                raise RuntimeError('Incomplete model range; rerun to resume.')
        with part.open('ab') as output:
            output.write(data)
        offset += len(data)
        print(f'  {offset // 1048576}/{total // 1048576} MB', flush=True)
    part.replace(dest)

MODELS = {
    "MiniMind3": ("jingyaogong/minimind-3", "f92512d4cd6142fa9acc0d6022375049a8974bf6",
                  ["config.json", "generation_config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja", "README.md"]),
    "Qwen3-0.6B": ("Qwen/Qwen3-0.6B", "c1899de289a04d12100db370d81485cdf75e47ca",
                  ["config.json", "generation_config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "merges.txt", "vocab.json", "LICENSE", "README.md"]),
    "MiniMind2-Small": ("jingyaogong/MiniMind2-Small", "8c0c0de640cd532fee03d329b95a58c56591b5bc",
                        ["config.json", "generation_config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "chat_template.jinja", "README.md"]),
    "bge-small-zh-v1.5": ("BAAI/bge-small-zh-v1.5", "7999e1d3359715c523056ef9478215996d62a620",
                         ["config.json", "model.safetensors", "tokenizer.json", "tokenizer_config.json", "special_tokens_map.json", "vocab.txt", "README.md"]),
}

def download(root: Path, names):
    for name in names:
        repo, revision, files = MODELS[name]
        folder = root / name
        folder.mkdir(parents=True, exist_ok=True)
        for file in files:
            dest = folder / file
            if dest.exists():
                print(f"Already present: {name}/{file}", flush=True)
                continue
            url = f"https://huggingface.co/{repo}/resolve/{revision}/{file}"
            print(f"Downloading {name}/{file}", flush=True)
            if file.endswith('.safetensors'):
                download_large(url, dest)
                continue
            with urllib.request.urlopen(url, timeout=120) as response, dest.with_suffix(dest.suffix + '.part').open('wb') as output:
                expected = int(response.headers.get('Content-Length', 0))
                count = 0
                while data := response.read(1024 * 1024):
                    output.write(data)
                    count += len(data)
            if expected and count != expected:
                raise RuntimeError(f"Incomplete download: {file}, {count}/{expected}")
            dest.with_suffix(dest.suffix + '.part').replace(dest)
        (folder / 'source.json').write_text(json.dumps({'repo': repo, 'revision': revision}, indent=2), encoding='utf8')

def download_ocr(root):
    folder = root / 'RapidOCR'
    folder.mkdir(parents=True, exist_ok=True)
    sources = [
        ('PP-OCRv6/det/PP-OCRv6_det_small.onnx', 9929594),
        ('PP-OCRv6/rec/PP-OCRv6_rec_small.onnx', 21234383),
        ('PP-OCRv4/cls/ch_ppocr_mobile_v2.0_cls_mobile.onnx', 585532),
    ]
    for source, expected in sources:
        dest = folder / Path(source).name
        if dest.exists() and dest.stat().st_size == expected:
            print(f'Already present: RapidOCR/{dest.name}', flush=True)
            continue
        url = f'https://www.modelscope.cn/models/RapidAI/RapidOCR/resolve/v3.10.0/onnx/{source}'
        print(f'Downloading {url}', flush=True)
        part = dest.with_suffix('.part')
        with urllib.request.urlopen(url, timeout=120) as response, part.open('wb') as output:
            while data := response.read(1024 * 1024):
                output.write(data)
        if part.stat().st_size != expected:
            raise RuntimeError(f'Incomplete OCR model: {dest.name}')
        part.replace(dest)
    (folder/'source.json').write_text(json.dumps({'provider':'RapidAI/RapidOCR', 'revision':'v3.10.0', 'files':sources}, indent=2), encoding='utf8')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', type=Path, default=Path('E:/CodexWork/models'))
    parser.add_argument('--models', nargs='+', choices=list(MODELS), default=['Qwen3-0.6B', 'bge-small-zh-v1.5'])
    args = parser.parse_args()
    download(args.root, args.models)
    download_ocr(args.root)
