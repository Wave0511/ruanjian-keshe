"""Create fictional test material, outside the official knowledge base."""
from pathlib import Path
from docx import Document
from docx.shared import Inches
from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]

def main():
    folder = ROOT / 'examples'
    folder.mkdir(exist_ok=True)
    image = Image.new('RGB', (1000, 420), '#f5f7fb')
    draw = ImageDraw.Draw(image)
    font_path = 'C:/Windows/Fonts/msyh.ttc'
    font = ImageFont.truetype(font_path, 25) if Path(font_path).exists() else ImageFont.load_default()
    small = ImageFont.truetype(font_path, 20) if Path(font_path).exists() else ImageFont.load_default()
    draw.rounded_rectangle((110, 105, 890, 300), radius=22, fill='white', outline='#c8d3e6', width=3)
    draw.text((355, 35), '演示路由器 R1 · 背部接口', font=font, fill='#253451')
    for x, label, color in [(175, '电源', '#69758b'), (345, 'WAN', '#2457d6'), (515, 'LAN', '#69758b')]:
        draw.rounded_rectangle((x, 160, x+100, 230), radius=7, fill=color)
        draw.text((x+10, 250), label, font=small, fill='#253451')
    draw.ellipse((740, 180, 758, 198), fill='#69758b')
    draw.text((713, 250), 'RESET', font=small, fill='#253451')
    draw.text((180, 355), '虚构测试资料：接口示意仅用于验证文档图片关联', font=small, fill='#69758b')
    image.save(folder / 'demo-ports.png')
    sections = [
        ('使用前说明', '本说明书描述虚构的演示路由器 R1，仅用于软件课程设计测试，不对应任何真实产品。额定输入为 12V / 1A。请在干燥、通风的室内使用。禁止在通电时拆开外壳。'),
        ('连接网线与电源', '前提：准备好网线和随附的电源适配器。\n1. 将光猫的网线插入蓝色 WAN 接口。\n2. 将电脑网线插入灰色 LAN 接口。\n3. 连接电源适配器，等待电源指示灯常亮。\n不要把光猫的网线接入 LAN 接口。'),
        ('设置无线网络', '前提：电脑已经连接路由器的 LAN 接口。\n1. 在浏览器打开 http://192.168.8.1。\n2. 首次进入时创建管理员密码。\n3. 进入“无线设置”，填写 Wi-Fi 名称和至少 8 位的无线密码。\n4. 点击“保存”，等待无线网络重新启动后，用新密码连接。\n管理员密码与无线密码分别设置，请妥善保管。'),
        ('恢复出厂设置', '前提：路由器已通电。恢复出厂设置会清除自定义网络配置。\n1. 使用细针按住 RESET 孔内的按钮 8 秒。\n2. 电源灯闪烁后松开按钮。\n3. 等待约 60 秒，重新完成网络设置。\n不要在恢复过程中断开电源。'),
        ('无法上网', '1. 检查电源灯是否常亮。\n2. 确认光猫网线连接 WAN 接口，并检查网线是否松动。\n3. 进入管理页面查看网络状态。\n4. 若光猫本身无法上网，请联系网络服务商。\n本说明书未提供宽带账号，需向网络服务商获取。'),
    ]
    doc = Document()
    doc.add_heading('演示路由器 R1 产品说明书', 0)
    for title, text in sections:
        doc.add_heading(title, 1)
        for line in text.splitlines():
            doc.add_paragraph(line)
        if title == '连接网线与电源':
            doc.add_picture(str(folder / 'demo-ports.png'), width=Inches(6))
    doc.save(folder / 'demo-manual.docx')
    (folder / 'demo-manual.md').write_text('# 演示路由器 R1（虚构测试产品）\n\n' + '\n\n'.join('## '+title+'\n'+text for title,text in sections), encoding='utf8')
    print('Created examples/demo-manual.docx and .md; official knowledge base remains empty.')

if __name__ == '__main__':
    main()
