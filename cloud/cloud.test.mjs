import assert from 'node:assert/strict'
import { test } from 'node:test'
import { authConfig, finishLogin, getSession, requireMutation, startLogin } from './auth.mjs'
import { applyMutation, toState, validateSnapshot } from './model.mjs'
import { readCover, readDaily, readSnapshot, storeConfig, writeSnapshot } from './store.mjs'
import handler from '../netlify/functions/api.mjs'

const snapshot = () => ({ schema_version: 2, exported_at: '2026-01-01T00:00:00Z', tables: { manga: [], sources: [], releases: [], translation_tasks: [], logs: [], settings: [{ key: 'refresh_mode', value: 'all' }] } })
const env = { MW_SITE_ORIGIN: 'https://test.netlify.app', MW_GITHUB_CLIENT_ID: 'client', MW_GITHUB_CLIENT_SECRET: 'secret', MW_ALLOWED_GITHUB_ID: '42', MW_SESSION_SECRET: 'a'.repeat(40), MW_DATA_OWNER: 'owner', MW_DATA_REPO: 'private', MW_DATA_TOKEN: 'store-secret' }

test('snapshot validation, mutation and state preserve relationships', () => {
  const data = snapshot()
  applyMutation(data, 'manga', { title: 'เรื่องจริง', tracked: true })
  applyMutation(data, 'source', { manga_id: 1, name: 'ผู้ใช้เพิ่ม', url: 'https://example.org/feed', kind: 'rss', lang: 'RAW', interval: 60, enabled: true })
  applyMutation(data, 'release', { source_id: 1, chapter: '01.50', url: 'https://example.org/1' })
  assert.equal(data.tables.releases[0].chapter, '1.5')
  assert.equal(data.tables.translation_tasks[0].release_id, 1)
  assert.equal(toState(data).releases[0].manga_title, 'เรื่องจริง')
  assert.throws(() => validateSnapshot({ ...data, tables: { ...data.tables, sources: [{ ...data.tables.sources[0], manga_id: 99 }] } }))
  assert.throws(() => validateSnapshot({ ...data, tables: { ...data.tables, releases: [{ ...data.tables.releases[0], url: 'javascript:alert(1)' }] } }))
  assert.throws(() => applyMutation(data, 'source', { manga_id: 1, name: 'bad', url: 'http://example.org', kind: 'rss', lang: 'RAW' }))
})

test('website registry is separate from per-series sources and survives schema 2 export', () => {
  const data = snapshot()
  applyMutation(data, 'website', { name: 'Example Catalog', url: 'https://example.org/catalog', lang: 'ENG' })
  assert.equal(toState(data).websites.length, 1)
  assert.equal(toState(data).sources.length, 0)
  assert.equal(toState(data).websites[0].status, 'รอ Adapter และตรวจสิทธิ์')
  assert.throws(() => applyMutation(data, 'website', { name: 'Duplicate', url: 'https://example.org/catalog', lang: 'ENG' }))
  assert.throws(() => applyMutation(data, 'website', { name: 'Duplicate slash', url: 'https://example.org/catalog/', lang: 'ENG' }))
  assert.throws(() => applyMutation(data, 'website', { name: 'Unsafe', url: 'http://example.org/catalog', lang: 'ENG' }))
  applyMutation(data, 'website', { id: 1, name: 'Renamed', url: 'https://example.org/catalog', lang: 'TH' })
  assert.equal(toState(data).websites[0].lang, 'TH')
  validateSnapshot(JSON.parse(JSON.stringify(data)))
  applyMutation(data, 'delete', { type: 'website', id: 1 })
  assert.equal(toState(data).websites.length, 0)
})

test('GitHub store uses SHA and reports concurrent writes', async () => {
  const config = storeConfig(env)
  const data = snapshot()
  let written
  const read = await readSnapshot(config, async (_url, options) => {
    assert.equal(options.headers.Authorization, 'Bearer store-secret')
    return Response.json({ type: 'file', sha: 'old-sha', encoding: 'base64', size: 100, content: Buffer.from(JSON.stringify(data)).toString('base64') })
  })
  assert.equal(read.sha, 'old-sha')
  await writeSnapshot(config, data, read.sha, async (_url, options) => {
    written = JSON.parse(options.body)
    return Response.json({ content: { sha: 'new-sha' } })
  })
  assert.equal(written.sha, 'old-sha')
  assert.equal(JSON.parse(Buffer.from(written.content, 'base64').toString()).schema_version, 2)
  await assert.rejects(writeSnapshot(config, data, 'stale', async () => Response.json({}, { status: 409 })), error => error.status === 409)
})

test('daily feed reads its own file, drops unsafe entries and is empty before the first run', async () => {
  const good = { site: 'qi', title: 'T', slug: 't', chapter: '1', url: 'https://qimanga.com/series/t/chapter-1', premium: true, at: '2026-12-27T00:00:00+00:00', sent: true }
  const state = { version: 1, started: '2026-12-26T14:00:00+00:00', watermarks: { qi: '2026-12-27T01:00:00+00:00' }, items: {
    good, script: { ...good, url: 'javascript:alert(1)' }, host: { ...good, url: 'https://evil.test/x' }, site: { ...good, site: 'constructor' }, date: { ...good, at: 'x' }, empty: null } }
  const reply = body => async url => { assert.match(String(url), /\/contents\/daily-digest\.json/); return Response.json({ encoding: 'base64', content: Buffer.from(JSON.stringify(body)).toString('base64') }) }
  const feed = await readDaily(env, reply(state))
  assert.equal(feed.items.length, 1)
  assert.equal('sent' in feed.items[0], false)
  assert.deepEqual(feed.newSeries, [])
  const launched = await readDaily(env, reply({ ...state, new_series: { a: good, b: { ...good, url: 'https://evil.test/x' } } }))
  assert.deepEqual(launched.newSeries.map(item => item.title), ['T'])
  const mgeko = { ...good, site: 'mgeko', url: 'https://www.mgeko.cc/reader/en/t-chapter-1-eng-li/' }
  assert.deepEqual((await readDaily(env, reply({ ...state, items: { mgeko, bad: { ...mgeko, url: 'https://mgeko.cc.evil.test/' } } }))).items.map(item => item.site), ['mgeko'])
  const mangadex = { ...good, site: 'mangadex', url: 'https://mangadex.org/chapter/00000001-0000-4000-8000-000000000000' }
  assert.equal((await readDaily(env, reply({ ...state, items: { mangadex } }))).items[0].site, 'mangadex')
  const asura = { ...good, site: 'asura', url: 'https://asurascans.com/comics/t-6e0e08db/chapter/1' }
  assert.equal((await readDaily(env, reply({ ...state, items: { asura } }))).items[0].site, 'asura')
  assert.equal(feed.checked.qi, state.watermarks.qi)
  const covers = { 'qi:t': 'https://media.qimanga.com/a.webp', 'asura:t': 'https://cdn.asurascans.com.evil.test/a.webp', 'mgeko:t': 'javascript:alert(1)', 'thunder:t': 'https://en-thunderscans.com/a.jpg', 'qi:n': 1 }
  assert.deepEqual((await readDaily(env, reply({ ...state, covers }))).covers, { 'qi:t': 'https://media.qimanga.com/a.webp' })
  assert.deepEqual(feed.covers, {})
  assert.deepEqual((await readDaily(env, async () => Response.json({}, { status: 404 }))).items, [])
  await assert.rejects(readDaily(env, reply({ version: 2, items: {} })), error => error.status === 502)
})

test('OAuth state, owner allowlist and CSRF guard', async () => {
  const config = authConfig(env)
  const login = startLogin(new Request(`${env.MW_SITE_ORIGIN}/api/auth/start`), config)
  const target = new URL(login.headers.get('location'))
  assert.equal(target.hostname, 'github.com')
  assert.ok(target.searchParams.get('code_challenge'))
  const pending = login.headers.get('set-cookie').split(';')[0]
  const callback = new Request(`${env.MW_SITE_ORIGIN}/api/auth/callback?state=${target.searchParams.get('state')}&code=sample`, { headers: { Cookie: pending } })
  const calls = []
  const fetcher = async (url, options) => {
    calls.push([url, options])
    return url.includes('access_token') ? Response.json({ access_token: 'oauth-token', token_type: 'bearer' }) : Response.json({ id: 42 })
  }
  const result = await finishLogin(callback, config, fetcher)
  assert.equal(calls.length, 2)
  assert.equal(result.status, 302)
  const sessionCookie = result.headers.getSetCookie().find(value => value.startsWith('__Host-mw_session=')).split(';')[0]
  const session = getSession(new Request(`${env.MW_SITE_ORIGIN}/api/state`, { headers: { Cookie: sessionCookie } }), config)
  assert.equal(session.id, 42)
  const allowed = new Request(`${env.MW_SITE_ORIGIN}/api/manga`, { method: 'POST', headers: { Cookie: sessionCookie, Origin: env.MW_SITE_ORIGIN, 'Content-Type': 'application/json', 'X-CSRF-Token': session.csrf }, body: '{}' })
  assert.doesNotThrow(() => requireMutation(allowed, config, session))
  assert.throws(() => requireMutation(new Request(allowed, { headers: { Origin: 'https://evil.example' } }), config, session))
  await assert.rejects(finishLogin(new Request(`${env.MW_SITE_ORIGIN}/api/auth/callback?state=wrong&code=sample`, { headers: { Cookie: pending } }), config, fetcher))
  await assert.rejects(finishLogin(callback, config, async url => url.includes('access_token') ? Response.json({ access_token: 'oauth-token', token_type: 'bearer' }) : Response.json({ id: 7 })), error => error.status === 403)
})

test('cloud API requires session and CSRF, imports once, reads and mutates private data', async () => {
  const oldEnv = Object.fromEntries(Object.keys(env).map(key => [key, process.env[key]]))
  const oldFetch = globalThis.fetch
  Object.assign(process.env, env)
  let file = null, sha = 'sha-1', puts = 0
  globalThis.fetch = async (url, options) => {
    if (String(url).includes('/contents/')) {
      if (options.method === 'GET') return file ? Response.json({ type: 'file', sha, encoding: 'base64', size: Buffer.byteLength(JSON.stringify(file)), content: Buffer.from(JSON.stringify(file)).toString('base64') }) : Response.json({}, { status: 404 })
      const body = JSON.parse(options.body)
      if (file && body.sha !== sha) return Response.json({}, { status: 409 })
      file = JSON.parse(Buffer.from(body.content, 'base64').toString())
      sha = `sha-${++puts}`
      return Response.json({ content: { sha } })
    }
    return String(url).includes('access_token') ? Response.json({ access_token: 'oauth-token', token_type: 'bearer' }) : Response.json({ id: 42 })
  }
  try {
    const unauthorized = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/state`))
    assert.equal(unauthorized.status, 401)
    assert.equal((await handler(new Request(`${env.MW_SITE_ORIGIN}/api/daily`))).status, 401)
    assert.equal((await handler(new Request(`${env.MW_SITE_ORIGIN}/api/cover/x`))).status, 401)
    const login = startLogin(new Request(`${env.MW_SITE_ORIGIN}/api/auth/start`), authConfig(env))
    const state = new URL(login.headers.get('location')).searchParams.get('state')
    const pending = login.headers.get('set-cookie').split(';')[0]
    const callback = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/auth/callback?state=${state}&code=test`, { headers: { Cookie: pending } }))
    assert.equal(callback.status, 302)
    const sessionCookie = callback.headers.getSetCookie().find(value => value.startsWith('__Host-mw_session=')).split(';')[0]
    const session = await (await handler(new Request(`${env.MW_SITE_ORIGIN}/api/session`, { headers: { Cookie: sessionCookie } }))).json()
    const headers = { Cookie: sessionCookie, Origin: env.MW_SITE_ORIGIN, 'Content-Type': 'application/json', 'X-CSRF-Token': session.csrf }
    const denied = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/import`, { method: 'POST', headers: { ...headers, 'X-CSRF-Token': 'wrong' }, body: JSON.stringify(snapshot()) }))
    assert.equal(denied.status, 403)
    const imported = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/import`, { method: 'POST', headers: { ...headers, 'If-None-Match': '*' }, body: JSON.stringify(snapshot()) }))
    assert.equal(imported.status, 200)
    assert.equal(puts, 1)
    const stateResult = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/state`, { headers: { Cookie: sessionCookie } }))
    assert.equal(stateResult.status, 200)
    assert.deepEqual((await stateResult.json()).manga, [])
    const created = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/manga`, { method: 'POST', headers, body: JSON.stringify({ title: 'เรื่องจริง', tracked: true }) }))
    assert.equal(created.status, 200)
    assert.equal(file.tables.manga[0].title, 'เรื่องจริง')
    assert.equal(puts, 2)
    const website = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/website`, { method: 'POST', headers, body: JSON.stringify({ name: 'Example Catalog', url: 'https://example.org/catalog', lang: 'ENG' }) }))
    assert.equal(website.status, 200)
    assert.equal(JSON.parse(file.tables.settings.find(row => row.key === 'website_registry').value).length, 1)
    assert.equal(puts, 3)
    const staleImport = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/import`, { method: 'POST', headers: { ...headers, 'If-Match': '"sha-1"' }, body: JSON.stringify(snapshot()) }))
    assert.equal(staleImport.status, 409)
  } finally {
    globalThis.fetch = oldFetch
    for (const [key, value] of Object.entries(oldEnv)) value === undefined ? delete process.env[key] : process.env[key] = value
  }
})

test('Pages OAuth returns app session and CORS allows only configured origin', async () => {
  const pagesEnv = { ...env, MW_FRONTEND_ORIGIN: 'https://sillvy3635.github.io', MW_FRONTEND_BASE_PATH: '/MangaWatcher/' }
  const oldEnv = Object.fromEntries(Object.keys(pagesEnv).map(key => [key, process.env[key]]))
  const oldFetch = globalThis.fetch
  Object.assign(process.env, pagesEnv)
  globalThis.fetch = async url => String(url).includes('access_token') ? Response.json({ access_token: 'oauth-token', token_type: 'bearer' }) : Response.json({ id: 42 })
  try {
    const origin = pagesEnv.MW_FRONTEND_ORIGIN
    const preflight = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/state`, { method: 'OPTIONS', headers: { Origin: origin, 'Access-Control-Request-Method': 'GET', 'Access-Control-Request-Headers': 'authorization' } }))
    assert.equal(preflight.status, 204)
    assert.equal(preflight.headers.get('access-control-allow-origin'), origin)
    const blocked = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/state`, { method: 'OPTIONS', headers: { Origin: 'https://evil.example' } }))
    assert.equal(blocked.status, 403)
    assert.equal(blocked.headers.get('access-control-allow-origin'), null)
    const login = startLogin(new Request(`${env.MW_SITE_ORIGIN}/api/auth/start`), authConfig(pagesEnv))
    const state = new URL(login.headers.get('location')).searchParams.get('state')
    const pending = login.headers.get('set-cookie').split(';')[0]
    const callback = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/auth/callback?state=${state}&code=test`, { headers: { Cookie: pending } }))
    assert.equal(callback.status, 302)
    assert.ok(callback.headers.get('location').startsWith(`${origin}/MangaWatcher/#mw_session=`))
    assert.equal(callback.headers.get('referrer-policy'), 'no-referrer')
    const token = decodeURIComponent(callback.headers.get('location').split('#mw_session=')[1])
    const sessionBody = JSON.parse(Buffer.from(token.split('.')[0], 'base64url').toString('utf8'))
    assert.deepEqual(Object.keys(sessionBody).sort(), ['csrf', 'exp', 'id'])
    assert.ok(sessionBody.exp - Date.now() > 13 * 24 * 60 * 60_000)
    assert.ok(sessionBody.exp - Date.now() <= 14 * 24 * 60 * 60_000)
    const allowed = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/session`, { headers: { Origin: origin, Authorization: `Bearer ${token}` } }))
    assert.equal(allowed.status, 200)
    assert.equal(allowed.headers.get('access-control-allow-origin'), origin)
    const denied = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/session`, { headers: { Origin: 'https://evil.example', Authorization: `Bearer ${token}` } }))
    assert.equal(denied.status, 403)
    const mutation = await handler(new Request(`${env.MW_SITE_ORIGIN}/api/settings`, { method: 'POST', headers: { Origin: origin, Authorization: `Bearer ${token}`, 'Content-Type': 'application/json' }, body: '{}' }))
    assert.equal(mutation.status, 502)
    assert.equal(mutation.headers.get('access-control-allow-origin'), origin)
  } finally {
    globalThis.fetch = oldFetch
    for (const [key, value] of Object.entries(oldEnv)) value === undefined ? delete process.env[key] : process.env[key] = value
  }
})

test('quick add detects authorized native adapters, avoids duplicates, leaves unsupported sources manual', () => {
  const data = snapshot()
  applyMutation(data, 'quick-add', {url: 'https://en-thunderscans.com/comics/example/', title: 'Example'})
  assert.equal(data.tables.sources[0].kind, 'site_feed')
  assert.equal(data.tables.sources[0].enabled, 1)
  const original = structuredClone(data.tables.sources[0])
  applyMutation(data, 'quick-add', {url: 'https://www.en-thunderscans.com/comics/example', title: 'Other'})
  assert.equal(data.tables.manga.length, 1)
  assert.equal(data.tables.sources.length, 1)
  assert.deepEqual(data.tables.sources[0], original)
  applyMutation(data, 'quick-add', {url: 'https://asurascans.com/comics/example', title: 'Example'})
  assert.equal(data.tables.sources[1].kind, 'daily_list')
  assert.equal(data.tables.sources[1].enabled, 1)
  applyMutation(data, 'quick-add', {url: 'https://vortexscans.org/series/example', title: 'Example'})
  assert.equal(data.tables.sources[2].kind, 'manual')
  assert.equal(data.tables.sources[2].enabled, 0)
  assert.throws(() => applyMutation(data, 'quick-add', {url: 'http://example.org/', title: 'bad'}))
  assert.throws(() => applyMutation(data, 'quick-add', {url: 'https://qimanga.com/series/new', title: ''}))
  assert.equal(data.tables.manga.length, 3)
})

test('follow adds a checked source per site, reuses the old one and can be undone', () => {
  const data = snapshot()
  const id = '00000001-0000-4000-8000-000000000000'
  for (const [site, slug, kind, url] of [
    ['thunder', 'a-b', 'site_feed', 'https://en-thunderscans.com/comics/a-b'], ['qi', "demon's-b", 'site_feed', "https://qimanga.com/series/demon's-b"],
    ['mangadex', id, 'mangadex', `https://mangadex.org/title/${id}`], ['mgeko', 'ab12-x', 'daily_list', 'https://www.mgeko.cc/manga/ab12-x'],
    ['asura', 'demons-way', 'daily_list', 'https://asurascans.com/comics/demons-way']]) {
    applyMutation(data, 'follow', { site, slug, title: 'T ' + site, on: true })
    const source = data.tables.sources.at(-1)
    assert.deepEqual([source.kind, source.url, source.enabled, source.checked], [kind, url, 1, null])
    applyMutation(data, 'follow', { site, slug, title: 'T ' + site, on: true })
  }
  assert.deepEqual([data.tables.manga.length, data.tables.sources.length], [5, 5])
  applyMutation(data, 'follow', { site: 'asura', slug: 'demons-way', title: '', on: false })
  assert.deepEqual([data.tables.sources[4].enabled, data.tables.manga[4].tracked], [0, 0])
  data.tables.sources[4].checked = '2026-12-01T00:00:00Z'
  applyMutation(data, 'follow', { site: 'asura', slug: 'demons-way', title: '', on: true })
  assert.deepEqual([data.tables.sources[4].enabled, data.tables.sources[4].checked, data.tables.manga[4].tracked], [1, null, 1])
  for (const bad of [{ site: 'constructor', slug: 'a' }, { site: 'qi', slug: '../x' }, { site: 'qi', slug: 'new', title: '' }, { site: 'mangadex', slug: 'not-an-id' }, { site: 'qi', slug: 'a-b', on: 1 }])
    assert.throws(() => applyMutation(data, 'follow', { title: 'T', on: true, ...bad }))
})

test('follow upgrades an old manual Asura source and unfollowing one site keeps the others', () => {
  const data = snapshot()
  applyMutation(data, 'manga', { title: 'Old', tracked: false })
  applyMutation(data, 'source', { manga_id: 1, name: 'Asura Scans', url: 'https://asurascans.com/comics/old-one-6e0e08db', lang: 'ENG', kind: 'manual', enabled: false })
  applyMutation(data, 'release', { source_id: 1, chapter: '70', url: 'https://asurascans.com/comics/old-one-6e0e08db/chapter/70' })
  applyMutation(data, 'source', { manga_id: 1, name: 'QiManga', url: 'https://qimanga.com/series/old-one', lang: 'ENG', kind: 'site_feed', enabled: true })
  applyMutation(data, 'follow', { site: 'asura', slug: 'old-one', title: 'Old', on: true })
  assert.equal(data.tables.sources.length, 2)
  assert.deepEqual([data.tables.sources[0].kind, data.tables.sources[0].enabled, data.tables.manga[0].tracked, data.tables.releases.length], ['daily_list', 1, 1, 1])
  applyMutation(data, 'follow', { site: 'asura', slug: 'old-one', title: 'Old', on: false })
  assert.deepEqual([data.tables.sources[0].enabled, data.tables.manga[0].tracked], [0, 1])
  assert.throws(() => applyMutation(data, 'source', { manga_id: 1, name: 'X', url: 'https://example.org/x', lang: 'ENG', kind: 'daily_list', enabled: true }))
})

test('notifier source conversion preserves stable ID and releases; rejects Asura and mismatched language', () => {
  const data = snapshot()
  applyMutation(data, 'manga', {title: 'Example', tracked: true})
  const source = {manga_id: 1, name: 'Kakao', url: 'https://page.kakao.com/content/123/', lang: 'RAW', kind: 'manual', enabled: false}
  applyMutation(data, 'source', source)
  applyMutation(data, 'release', {source_id: 1, chapter: '1', url: 'https://page.kakao.com/content/123/viewer/1'})
  const release = structuredClone(data.tables.releases[0])
  applyMutation(data, 'source', {...source, id: 1, kind: 'notifier', enabled: true})
  assert.equal(data.tables.sources[0].id, 1)
  assert.equal(data.tables.sources[0].kind, 'notifier')
  assert.deepEqual(data.tables.releases[0], release)
  assert.throws(() => applyMutation(data, 'source', {...source, id: 1, kind: 'notifier', lang: 'ENG'}))
  assert.throws(() => applyMutation(data, 'source', {...source, kind: 'notifier', url: 'https://asurascans.com/comics/foo', lang: 'ENG'}))
  validateSnapshot(data)
})

test('the cover proxy only fetches MangaDex thumbnails and returns only images', async () => {
  const uuid = '00000001-0000-4000-8000-000000000000', path = `${uuid}/${uuid}.png.256.jpg`
  const calls = []
  const reply = (type, body = 'x', status = 200) => async (url, options) => { calls.push([url, options.redirect]); return new Response(body, { status, headers: { 'Content-Type': type } }) }
  const cover = await readCover(path, reply('image/jpeg'))
  assert.equal(cover.type, 'image/jpeg')
  assert.deepEqual(calls, [[`https://uploads.mangadex.org/covers/${path}`, 'error']])
  for (const bad of ['', `${uuid}/../x.256.jpg`, `${uuid}/${uuid}.png`, `https://evil.test/${path}`, `${path}?x=1`]) await assert.rejects(readCover(bad, reply('image/jpeg')), error => error.status === 400)
  assert.equal(calls.length, 1)
  await assert.rejects(readCover(path, reply('text/html')), error => error.status === 502)
  await assert.rejects(readCover(path, reply('image/jpeg', 'x', 404)), error => error.status === 502)
  await assert.rejects(readCover(path, reply('image/jpeg', new Uint8Array(1_000_001))), error => error.status === 502)
})
