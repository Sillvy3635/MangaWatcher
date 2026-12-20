// Optional local smoke: install Playwright separately, build with mock-api.invalid (see docs), run from repo root.
import { chromium } from 'playwright'
import { createServer } from 'node:http'
import { readFile } from 'node:fs/promises'
import { resolve, extname } from 'node:path'
import assert from 'node:assert/strict'
const { applyMutation, toState } = await import('file://' + resolve('cloud/model.mjs'))
const data = {schema_version:2, exported_at:'2026-12-20T00:00:00Z',tables:{manga:[],sources:[],releases:[],translation_tasks:[],logs:[],settings:[{key:'refresh_mode',value:'tracked'}]}}
applyMutation(data,'manga',{title:'Example Korean',tracked:true})
applyMutation(data,'source',{manga_id:1,name:'Kakao Page',url:'https://page.kakao.com/content/123/',kind:'manual',lang:'RAW',enabled:false})
applyMutation(data,'release',{source_id:1,chapter:'1',url:'https://page.kakao.com/content/123/viewer/101'})
const root = resolve('frontend/dist')
const server = createServer(async (req,res)=>{
  const relative = new URL(req.url,'http://localhost').pathname.replace(/^\/MangaWatcher\//,'') || 'index.html'
  try{
    const path=resolve(root,relative)
    if(!path.startsWith(root+'/')) throw new Error('path')
    const body = await readFile(path)
    res.writeHead(200,{'Content-Type':({'.html':'text/html','.js':'text/javascript','.css':'text/css','.json':'application/json','.woff':'font/woff','.woff2':'font/woff2','.png':'image/png','.svg':'image/svg+xml'})[extname(path)]||'application/octet-stream'})
    res.end(body)
  }catch{res.writeHead(404);res.end('not found')}
})
await new Promise(resolve=>server.listen(0,'127.0.0.1',resolve))
const browser=await chromium.launch({...(process.env.CHROME_PATH ? {executablePath:process.env.CHROME_PATH} : {}),headless:true})
try {
 const context=await browser.newContext({viewport:{width:1440,height:900},serviceWorkers:'block'})
 await context.addInitScript(()=>localStorage.setItem('mw.pages.session','fixture.test'))
 const origin='http://127.0.0.1:'+server.address().port
 const requests=[]
 await context.route('https://mock-api.invalid/**',async route=>{
   const request=route.request(), path=new URL(request.url()).pathname.split('/').pop()
   const headers={'Access-Control-Allow-Origin':origin,'Access-Control-Allow-Methods':'GET,POST,OPTIONS','Access-Control-Allow-Headers':'Authorization,Content-Type','Content-Type':'application/json'}
   if(request.method()==='OPTIONS') return route.fulfill({status:204,headers})
   if(request.method()==='GET') return route.fulfill({status:200,headers,json:toState(data)})
   try {requests.push(path);applyMutation(data,path,request.postDataJSON());return route.fulfill({status:200,headers,json:{ok:true}})}
   catch(e){return route.fulfill({status:e.status||400,headers,json:{error:e.message}})}
 })
 const page=await context.newPage()
 const errors=[]
 page.on('pageerror',e=>errors.push(e.message))
 await page.goto(origin+'/MangaWatcher/')
 await page.getByText('Cloud API เชื่อมต่อ',{exact:true}).waitFor()
 await page.getByRole('button',{name:'เพิ่มจากลิงก์'}).click()
 await page.getByLabel('URL หน้าเรื่อง',{exact:true}).fill('https://qimanga.com/series/example-story')
 await page.getByLabel('ยืนยันชื่อเรื่อง').fill('Example Story')
 await page.getByRole('button',{name:'บันทึก',exact:true}).click()
 await page.getByText('บันทึกข้อมูลแล้ว',{exact:true}).waitFor()
 assert.equal(data.tables.manga.length,2)
 assert.equal(data.tables.sources[1].kind,'site_feed')
 assert.equal(data.tables.sources[1].url,'https://qimanga.com/series/example-story')
 await page.getByRole('button',{name:'เว็บไซต์ต้นทาง',exact:true}).click()
 await page.getByRole('button',{name:'แก้ไข Kakao Page',exact:true}).click()
 await page.locator('.editor-modal select[name=kind]').selectOption('notifier')
 await page.locator('.editor-modal input[name=enabled]').check()
 await page.getByRole('button',{name:'บันทึก',exact:true}).click()
 await page.waitForFunction(()=>!document.querySelector('.modal-backdrop'))
 assert.equal(data.tables.sources[0].kind,'notifier')
 assert.equal(data.tables.sources[0].enabled,1)
 assert.equal(data.tables.releases[0].id,1)
 assert.equal(data.tables.translation_tasks[0].release_id,1)
 assert.deepEqual(requests,['quick-add','source'])
 assert.deepEqual(errors,[])
 console.log('UI smoke PASS: cloud quick-add, native site_feed; existing Kakao source switched to Notifier Bridge, release + translation task retained; no browser JS error')
 await context.close()
} finally {await browser.close();await new Promise(resolve=>server.close(resolve))}
