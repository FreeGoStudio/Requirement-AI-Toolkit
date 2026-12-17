const {test} = require('node:test');
const assert = require('node:assert/strict');
const {readCatalog, searchCatalog, documentLink} = require('../scripts/catalog.js');
const a = 'a'.repeat(32), b = 'b'.repeat(32);
const parse = text => ({title:text.match(/<title>(.*?)<\/title>/)?.[1] || '',kind:'prototypes',files:[]});
const listing = names => ({ok:true, json:async()=> names.map(name=>({name,type:'directory',mtime:'2026-11-10T00:00:00Z'}))});
const page = name => ({ok:true,status:200,headers:new Headers({'Last-Modified':'Wed, 11 Nov 2026 01:00:00 GMT'}),text:async()=>`<title>${name}</title>`});
test('each refresh sees directory additions and removals without rewriting HTML', async () => {
  let names = [a];
  const fetcher = async (url, options) => {
    assert.equal(options.cache, 'no-store');
    return url === 'catalog/' ? listing(names) : page(url.slice(0,32));
  };
  assert.deepEqual((await readCatalog(fetcher,parse)).entries.map(x=>x.id),[a]);
  names = [b];
  assert.deepEqual((await readCatalog(fetcher,parse)).entries.map(x=>x.id),[b]);
});
test('filters files, temporary names and broken publications', async () => {
  const seen=[];
  const result = await readCatalog(async url => {
    seen.push(url);
    if(url === 'catalog/') return listing([a,b,'index.html','.temporary','../private']);
    if(url.startsWith(b)) return {status:404,ok:false};
    return page('中文原型');
  },parse);
  assert.equal(result.entries.length,1);
  assert.equal(result.entries[0].title,'中文原型');
  assert.equal(seen.length,3);
});
test('API errors are errors, not an empty catalog', async () => {
  await assert.rejects(readCatalog(async()=>({ok:false,status:503}),parse),/503/);
  await assert.rejects(readCatalog(async()=>({ok:true,json:async()=>({})}),parse),/格式/);
});
test('individual read failure is reported separately from empty state', async () => {
  const result = await readCatalog(async url => url === 'catalog/' ? listing([a]) : Promise.reject(new Error('network')),parse);
  assert.equal(result.failures,1);
  assert.deepEqual(result.entries,[]);
});

test('global search matches both categories, paths, combined terms and publication IDs', () => {
  const file = documentLink('docs/API/%E8%AE%A2%E5%8D%95.md.html', true);
  const entries = [
    {id:a,title:'订单查询',kind:'prototypes',files:[]},
    {id:b,title:'收银端',kind:'docs',files:[file,documentLink('docs/说明.html',false)]}
  ];
  const all = searchCatalog(entries,'   ');
  assert.equal(all.prototypes.length,1);
  assert.equal(all.docs.length,1);
  assert.deepEqual(all.docs[0].matches,[]);
  const search = searchCatalog(entries,' 订单 ');
  assert.equal(search.prototypes.length,1);
  assert.deepEqual(search.docs[0].matches.map(x=>x.path),['API/订单.md']);
  assert.deepEqual(searchCatalog(entries,'收银端 api/订单').docs[0].matches,[file]);
  assert.deepEqual(searchCatalog(entries,'BBBBBB').docs[0].id,b);
  assert.deepEqual(searchCatalog(entries,'不存在'),{docs:[],prototypes:[]});
});

test('direct document links stay in docs/ and keep the original encoded URL', () => {
  const href = 'docs/guide/A%20%231.htm';
  assert.deepEqual(documentLink(href,false),{href,path:'guide/A #1.htm'});
  for (const invalid of ['https://example.org/page.html','docs/../page.html','docs/%2e%2e/a.html',
                         'docs/a%2fb.html','docs/a%5Cb.html','docs/%ZZ.html','docs/data.json']) {
    assert.equal(documentLink(invalid,false),null);
  }
});

test('only incomplete document listings need a second request for the remaining files', async () => {
  const requests=[];
  const fetcher = async (url,options) => {
    if (url === 'catalog/') return listing([a,b]);
    requests.push([url,options.headers?.Range]);
    if (!options.headers) return page('complete');
    return {...page(url.startsWith(a)?'partial':'prototype'),status:206,
            headers:new Headers({'Content-Range':'bytes 0-65535/80000'})};
  };
  const result = await readCatalog(fetcher, text => text.includes('prototype') ? parse(text) :
    {kind:'docs',title:'开发指南',files:text.includes('complete')?[documentLink('docs/末篇.html',false)]:[]});
  assert.equal(result.failures,0);
  assert.deepEqual(requests.filter(request=>!request[1]),[[a+'/index.html',undefined]]);
  assert.equal(searchCatalog(result.entries,'末篇').docs[0].matches[0].path,'末篇.html');
});
