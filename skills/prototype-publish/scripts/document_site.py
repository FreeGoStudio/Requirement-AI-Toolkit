"""Build a static directory and HTML reading pages for an explicit document folder."""
from collections import defaultdict
from html import escape
from pathlib import PurePosixPath
import posixpath
import re
import stat
from urllib.parse import quote, unquote, urlsplit

from local_url_rewriter import LocalUrlRewriter


def markdown_page(path):
    return PurePosixPath(path).suffix.lower() in ('.md', '.markdown')


def excluded(file):
    if file.name.startswith('.') or file.name.lower() == 'node_modules' or file.is_symlink():
        return True
    attributes = getattr(file.lstat(), 'st_file_attributes', 0)
    return bool(attributes & (stat.FILE_ATTRIBUTE_HIDDEN | stat.FILE_ATTRIBUTE_REPARSE_POINT))


def documents(folder):
    if (folder / '03-html-design-manifest.json').exists() or (folder / 'requirement.json').exists():
        raise ValueError(f'Docs 不发布 PRD 工作目录，请将要分享的文档放入独立文件夹：{folder.name}')
    for file in sorted(folder.iterdir(), key=lambda p: p.name.casefold()):
        if excluded(file):
            continue
        if file.is_dir():
            yield from documents(file)
        elif file.is_file() and (markdown_page(file) or file.suffix.lower() in ('.html', '.htm')):
            yield file


class DocumentSite(LocalUrlRewriter):
    def __init__(self, root):
        super().__init__(root)
        self.entries = {}
        for file in documents(root):
            path = file.relative_to(root).as_posix()
            output = path + '.html' if markdown_page(path) else path
            if output != path and (root / output).exists():
                raise ValueError(f'Markdown 网页路径冲突：{output}')
            self.entries[output] = path
        if not self.entries:
            raise ValueError('目录中没有可发布的 HTML 或 Markdown 文档。')

    def url(self, source, value):
        value = super().url(source, value)
        parsed = urlsplit(value)
        if parsed.scheme or parsed.netloc or not parsed.path:
            return value
        decoded = unquote(parsed.path)
        if markdown_page(decoded):
            return parsed._replace(path=parsed.path + '.html').geturl()
        if decoded.endswith('/') or decoded in ('.', '..'):
            folder = posixpath.normpath(posixpath.join(posixpath.dirname(source), decoded))
            for name in ('index.html', 'index.htm', 'index.md.html', 'README.md.html'):
                if posixpath.normpath(posixpath.join(folder, name)) in self.entries:
                    return parsed._replace(path=posixpath.join(parsed.path, name)).geturl()
        return value

    def render_markdown(self, text):
        try:
            from markdown_it import MarkdownIt
        except ImportError as error:
            raise ValueError('缺少 Markdown 渲染依赖，请先运行 -Action InstallRuntime。') from error
        parser = MarkdownIt('commonmark', {'html': False}).enable(['table', 'strikethrough'])
        tokens = parser.parse(text)
        anchors = set()
        for i, token in enumerate(tokens):
            if token.type == 'heading_open':
                label = ''.join(child.content for child in tokens[i + 1].children)
                slug = re.sub(r'[^\w\s-]', '', label.strip().lower())
                slug = re.sub(r'\s+', '-', slug) or 'section'
                anchor, number = slug, 0
                while anchor in anchors:
                    number += 1
                    anchor = f'{slug}-{number}'
                anchors.add(anchor)
                token.attrSet('id', anchor)
        return parser.renderer.render(tokens, parser.options, {})

    def page(self, title, content, *, directory=False):
        marker = '<meta name="publication-kind" content="docs">' if directory else ''
        return ('<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="viewport" content="width=device-width,initial-scale=1">'
                f'{marker}<title>{escape(title)}</title><style>{STYLE}</style></head>'
                f'<body><main>{content}</main></body></html>').encode('utf-8')

    def reader(self, path, body):
        home = '../' * len(PurePosixPath(path).parts) + 'index.html'
        nav = f'<nav><a href="{home}">← 文档目录</a><span>{escape(path)}</span></nav>'
        return self.page(path, f'{nav}<article>{body}</article>')

    def build(self, files):
        # Preserve the entire relative layout, including the user's own index.html.
        site = {'docs/' + path: data for path, data in files.items()}
        groups = defaultdict(list)
        for output, source in self.entries.items():
            folder, name = posixpath.split(source)
            kind = 'Markdown' if markdown_page(source) else 'HTML'
            groups[folder].append(f'<li><a href="docs/{quote(output)}">{escape(name)}'
                                  f'<small>{kind}</small></a></li>')
        title = self.root.name
        sections = [f'<header>文档目录 · {len(self.entries)} 篇</header><h1>{escape(title)}</h1>']
        for folder, rows in sorted(groups.items()):
            heading = f'<h2>{escape(folder)}</h2>' if folder else ''
            sections.append(f'<section>{heading}<ul>{"".join(rows)}</ul></section>')
        site['index.html'] = self.page(title + ' · 文档目录', ''.join(sections), directory=True)
        return site


STYLE = """
*{box-sizing:border-box}
body{margin:0;background:#f7f9fc;color:#1c2d45;font:16px/1.75 system-ui,"Microsoft YaHei",sans-serif}
main{max-width:880px;margin:auto;padding:clamp(24px,6vw,64px) 20px;overflow-wrap:anywhere}
header,nav,small{color:#566780;font-size:14px}
nav,section a{display:flex;align-items:center;gap:16px;justify-content:space-between}
nav a{flex-shrink:0}
a{color:#2159b5;text-underline-offset:3px}
h1{font-size:clamp(26px,5vw,36px);line-height:1.35;margin:10px 0 28px}
section h2{font-size:17px;margin:28px 0 10px}
section ul,article{border:1px solid #dce3ef;border-radius:12px;background:white;overflow:hidden}
section ul{margin:0;padding:0;list-style:none}
section li+li{border-top:1px solid #e7edf5}
section a{padding:15px 20px;text-decoration:none;font-weight:600}
section a:hover,section a:focus-visible{background:#edf4ff;text-decoration:underline}
article{padding:clamp(16px,4vw,40px);margin-top:22px}
article img{max-width:100%}
blockquote{border-left:3px solid #b2c9ee;margin-left:0;padding-left:1em;color:#455977}
code,pre{background:#edf2f9;border-radius:5px;padding:.15em .3em}
pre{padding:16px;overflow:auto}
table{display:block;border-collapse:collapse;overflow:auto}
th,td{border:1px solid #dce3ef;padding:6px 12px}
th{background:#edf2f9}
"""
