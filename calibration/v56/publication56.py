"""Render docs and charts as an offline Chinese report. Requires markdown-it-py."""

from pathlib import Path
from markdown_it import MarkdownIt
import base64, html, re

root = Path.cwd()
result = root.parent / "SkulGym-V5.6-Report.html"
nav = []
parts = []


def render(part, slug):
    def replace(m):
        name = m[1]
        if name.startswith("https:"):
            return m[0]
        p = (root / "docs" / name).resolve()
        if p.name in ("V5.6.md", "V5.6-METHOD.md", "V5.6-RUN.md", "V5.6-PORTABLE.md"):
            return (
                'href="#'
                + {
                    "V5.6.md": "overview",
                    "V5.6-METHOD.md": "methods",
                    "V5.6-RUN.md": "run",
                    "V5.6-PORTABLE.md": "portable",
                }[p.name]
                + '"'
            )
        assert p.exists() and p.is_relative_to(root), p
        return 'href="' + p.relative_to(root.parent).as_posix() + '"'

    md = MarkdownIt("commonmark", {"html": False}).enable("table")
    text = md.render((root / "docs" / part).read_text(encoding="utf8"))
    text = re.sub(r'href="([^"]+)"', replace, text)

    def picture(m):
        p = (root / "docs" / m[1]).resolve()
        assert p.is_relative_to(root) and p.suffix == ".png"
        return 'src="data:image/png;base64,' + base64.b64encode(p.read_bytes()).decode() + '"'

    text = re.sub(r'src="([^"]+)"', picture, text)

    def h2(m):
        i = slug + str(len(nav))
        label = m[1]
        nav.append('<a href="#' + i + '">' + label + "</a>")
        return '<h2 id="' + i + '">' + label + "</h2>"

    text = re.sub("<h2>(.*?)</h2>", h2, text)
    text = text.replace("<table>", '<div class="scroll"><table>').replace(
        "</table>", "</table></div>"
    )
    return '<section id="' + slug + '">' + text + "</section>"


for title, file, slug in [
    ("主报告", "V5.6.md", "overview"),
    ("实验方法", "V5.6-METHOD.md", "methods"),
    ("运行和复算", "V5.6-RUN.md", "run"),
    ("部署接口", "V5.6-PORTABLE.md", "portable"),
]:
    nav.append('<a class="section" href="#' + slug + '">' + title + "</a>")
    parts.append(render(file, slug))
style = """*{box-sizing:border-box} html{scroll-padding-top:30px;background:#f4f7f9;text-rendering:optimizeLegibility}body{font:16px/1.9 "Microsoft YaHei","PingFang SC",system-ui;color:#203949;margin:0}a{color:#006b65;text-underline-offset:4px}a:hover{color:#245eac}main{max-width:1450px;margin:auto;display:grid;grid-template-columns:225px minmax(0,1fr);gap:32px;padding:0 28px 70px}nav{position:sticky;align-self:start;top:0;max-height:100vh;overflow:auto;font-size:13px;padding:30px 5px}nav a{display:block;color:#50687a;text-decoration:none;padding:4px 8px;border-radius:6px}nav a:hover{background:#dff2ed}nav .section{font-weight:bold;color:#063d44;font-size:15px;margin-top:13px}section{margin-top:28px;background:white;border:1px solid #e0e9ed;padding:36px 50px;border-radius:14px}header{padding:30px 0 0;font:700 14px system-ui;color:#007a70;letter-spacing:1px}h1{font-size:32px;line-height:1.45;margin:0 0 15px;color:#0f2a41}h2{margin-top:55px;font-size:24px;line-height:1.5;color:#0f3343;padding-top:20px;border-top:1px solid #dce8ef}h3{margin-top:2em}table{width:100%;border-collapse:collapse;font-size:14px;line-height:1.6;font-variant-numeric:tabular-nums}th{background:#17394a;color:white}th,td{padding:10px 11px;vertical-align:top;border-bottom:1px solid #e4ebef;min-width:4em}tr:nth-child(even){background:#eff6f6}td:first-child{font-weight:600}.scroll{overflow:auto;margin:24px 0}img{max-width:100%;display:block;border-radius:12px}li{margin:12px 0}code{font-family:Consolas,monospace;color:#03655f;overflow-wrap:anywhere}pre{background:#142f43;padding:20px;border-radius:10px;overflow:auto;line-height:1.6}pre code{color:#e3faf8}small{display:block;margin:3px 0 0;color:#5a7284;letter-spacing:0;font-weight:400}
@media(max-width:970px){main{display:block;padding:0 14px 36px}nav{position:static;padding:15px 0;max-height:160px}nav a{display:inline-block;margin-right:6px}section{padding:25px 18px}h1{font-size:25px}table{font-size:13px}}
@media print{body,html{font:10pt/1.6 "Microsoft YaHei";background:white}main{display:block;padding:0}nav,header{display:none}section{padding:0;border:none;break-before:page}table{font-size:8pt}h2,h3{break-after:avoid}tr,img{break-inside:avoid}td,th{padding:5px}a{color:inherit}pre{white-space:pre-wrap}}"""
page = (
    '<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width"><title>SkulGym V5.6 · 研究报告与复核</title><style>'
    + style
    + "</style><main><nav>"
    + "".join(nav)
    + "</nav><article><header>SKULGYM　 /　 ROUTES &amp; RISK　 05.6<small>正文、图表、方法和复算说明已嵌入。原始数据与回放链接需要同目录的解压工程 SkulGym。</small></header>"
    + "".join(parts)
    + "</article></main></html>"
)
assert page.count("<table>") >= 10 and page.count("data:image/png") == 3
assert all('id="' + tag + '"' in page for tag in re.findall('href="#([^"]+)"', page))
result.write_text(page, encoding="utf8")
print(result, result.stat().st_size, page.count("<table>"), len(nav))
