"""Run actual local generation against fixed evidence; keep outcomes for the report."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import argparse
import json
import platform
import time
from app.config import Settings, ROOT
from core.llm.local_model import MiniMind

def main():
    p = argparse.ArgumentParser(); p.add_argument('model'); args = p.parse_args()
    model = MiniMind(Settings(model_path=args.model))
    cases = [
        ('光猫网线应该插在哪个接口？', '连接网线', '将光猫的网线插入蓝色 WAN 接口。不要把光猫网线接入 LAN 接口。', ['WAN']),
        ('怎样连接石头 APP？', '连接石头 APP', '1. 在应用商店搜索“Roborock”下载安装石头 APP。\n2. 打开石头 APP，点击“扫码连接”按钮。\n3. 打开机器人上盖，扫描机身上二维码。\n4. 根据 APP 提示添加您的机器人。\n仅支持 2.4GHz WiFi，暂不支持 5GHz。', ['扫码连接', '上盖', '2.4']),
        ('这台产品保修几年？', '无线连接', '仅支持 2.4GHz WiFi，暂不支持 5GHz。资料没有说明保修期限。', ['未说明']),
    ]
    results = []
    for question, section, text, expected in cases:
        start = time.perf_counter()
        answer, call = model.generate(question, [{'section': section, 'text': text}])
        row = {'question': question, 'evidence': text, 'answer': answer, 'expected_terms': expected,
               'terms_present': all(t in answer for t in expected), 'elapsed_ms': round((time.perf_counter()-start)*1000), 'call': call}
        results.append(row);print(json.dumps(row,ensure_ascii=False),flush=True)
        (ROOT/'docs'/f'model-evaluation-{Path(args.model).name}.json').write_text(json.dumps({'python':platform.python_version(),'results':results},ensure_ascii=False,indent=2),encoding='utf8')

if __name__ == '__main__': main()
