from contextlib import nullcontext
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.parse import quote, unquote
from urllib.request import urlopen

sys.path.insert(0, str(Path(__file__).parents[1] / 'scripts'))
import prototype_publish as publish
from test_prototype_publish import FakeRemote


class DocumentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / '开发 & 联调'
        self.root.mkdir()

    def write(self, path, content):
        file = self.root / path
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text(content, encoding='utf-8')
        return file

    def test_folder_includes_unlinked_pages_and_only_referenced_assets(self):
        original = self.write('index.html', '<link href="ui.css" rel="stylesheet"><h1>原首页</h1>')
        self.write('ui.css', 'body{background:url(bg.png)}')
        self.write('bg.png', 'image')
        self.write('说明 & 规范.MD', '# 联调\n\n![图](图.svg)\n\n<script>alert(1)</script>')
        self.write('图.svg', '<svg/>')
        self.write('流程/订单.htm', '<h1>订单</h1>')
        for name in ['.draft.md', '.private/secret.html', 'node_modules/pkg/readme.md',
                     'unused.png', 'server.json', '.prototype-publication.json']:
            self.write(name, 'private')
        files = publish.Package(self.root, 'docs').build()
        self.assertEqual(set(files), {'index.html', 'docs/index.html', 'docs/ui.css', 'docs/bg.png',
                                     'docs/说明 & 规范.MD.html', 'docs/图.svg', 'docs/流程/订单.htm'})
        home = files['index.html'].decode()
        self.assertIn('<meta name="publication-kind" content="docs">', home)
        self.assertIn('开发 &amp; 联调', home)
        self.assertIn(quote('docs/说明 & 规范.MD.html'), home)
        self.assertIn(quote('docs/流程/订单.htm'), home)
        self.assertEqual(files['docs/index.html'], original.read_bytes())
        page = files['docs/说明 & 规范.MD.html'].decode()
        self.assertNotIn('publication-kind', page)
        self.assertIn('<h1 id="联调">联调</h1>', page)
        self.assertNotIn('<script>', page)
        self.assertNotIn(b'private', b''.join(files.values()))
        self.assertEqual(set(publish.Package(self.root).build()), {'index.html', 'ui.css', 'bg.png'})

    def test_cross_links_keep_queries_anchors_and_sources(self):
        md = self.write('API/接入.md', '# 接入\n\n[示例](../demo.html)\n\n[下篇](next.md?q=1#步骤)')
        self.write('API/next.md', '## 步骤\n\n[返回](接入.md)')
        self.write('demo.html', '<a href="API/接入.md?from=demo#接入">接入</a>')
        self.write('API/接入.html', '同名 HTML')
        before = md.read_bytes()
        files = publish.Package(self.root, 'docs').build()
        page = files['docs/API/接入.md.html'].decode()
        self.assertIn('href="../../index.html"', page)
        self.assertIn('href="../demo.html"', page)
        self.assertIn('next.md.html?q=1#' + quote('步骤'), page)
        self.assertIn('接入.md.html?from=demo#接入', files['docs/demo.html'].decode())
        self.assertEqual(files['docs/API/接入.html'].decode(), '同名 HTML')
        self.assertEqual(md.read_bytes(), before)
        self.assertFalse((self.root / 'API/接入.md.html').exists())

    def test_invalid_scope_fails_before_upload(self):
        with self.assertRaisesRegex(publish.PublishError, '没有'):
            publish.Package(self.root, 'docs').build()
        self.write('index.md', '# 开始')
        with self.assertRaisesRegex(publish.PublishError, 'EntryPath'):
            publish.Package(self.root, 'docs', 'index.md').build()
        self.write('.secret.md', 'private')
        for target in ['../out.md', '.secret.md', 'missing.md', 'missing.png']:
            self.write('index.md', f'[link]({target})')
            with self.subTest(target=target), self.assertRaises(publish.PublishError):
                publish.Package(self.root, 'docs').build()
        self.write('index.md', 'hello')
        collision = self.write('index.md.html', 'collision')
        with self.assertRaisesRegex(publish.PublishError, '冲突'):
            publish.Package(self.root, 'docs').build()
        collision.unlink()
        self.write('03-html-design-manifest.json', '{}')
        with self.assertRaisesRegex(publish.PublishError, 'PRD'):
            publish.Package(self.root, 'docs').build()

    def test_publish_replaces_documents_at_stable_url_and_preserves_html_identity(self):
        self.write('首页.md', '# 初版')
        obsolete = self.write('previous.html', 'old')
        html_state, _ = publish.publication_state(self.root)
        before = html_state.read_bytes()
        remote = FakeRemote(previous=False)
        remote.close = lambda: None

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                # Serve only the version selected by the simulated remote symlink.
                _, identifier, path = unquote(self.path).split('/', 2)
                prefix = remote.current.replace('/releases/', '/.uploads/')
                data = remote.files.get(prefix + '/' + (path or 'index.html'))
                if data is None or identifier != Path(prefix).parent.name:
                    self.send_error(404)
                    return
                self.send_response(200)
                self.end_headers()
                self.wfile.write(data if not stale else b'old cached page')

            def log_message(self, *args):
                pass

        stale = False
        server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        remote.config['baseUrl'] = f'http://127.0.0.1:{server.server_port}'
        request = dict(action='publish', mode='docs', config=remote.config, outputDirectory=str(self.root))

        with patch.object(publish, 'remote_lock', return_value=nullcontext()):
            first = publish.execute(request, lambda _: remote)
            links = {doc['path']: doc['url'] for doc in first['documents']}
            self.assertIn('初版', urlopen(links['首页.md']).read().decode())
            obsolete.unlink()
            self.write('首页.md', '# 更新')
            second = publish.execute(request, lambda _: remote)
            self.write('首页.md', '# 未生效')
            with patch.object(remote, 'put', side_effect=OSError('upload failed')), self.assertRaises(OSError):
                publish.execute(request, lambda _: remote)
            stale = True
            with self.assertRaisesRegex(publish.PublishError, 'HTTP 内容校验失败'):
                publish.execute(request, lambda _: remote)
            stale = False
        self.assertEqual(first['url'], second['url'])
        self.assertEqual(second['documents'], [{'path': '首页.md', 'url': second['url'] + quote('docs/首页.md.html')}])
        self.assertIn('更新', urlopen(second['documents'][0]['url']).read().decode())
        self.assertNotIn('previous.html', urlopen(second['url']).read().decode())
        with self.assertRaises(HTTPError) as removed:
            urlopen(links['previous.html'])
        self.assertEqual(removed.exception.code, 404)
        self.assertEqual(html_state.read_bytes(), before)
        state = json.loads((self.root / '.docs-publication.json').read_text(encoding='utf-8'))
        self.assertEqual(state['lastSuccess'], second)
        self.assertEqual(state['lastAttempt']['status'], 'failed')
