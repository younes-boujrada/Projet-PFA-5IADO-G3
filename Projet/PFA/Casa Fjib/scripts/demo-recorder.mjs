// Records docs/demo/casa-fjib-demo.mp4: a 1080p walkthrough of Casa Fjib with burned-in French
// captions (see docs/demo/README.md). Requirements: backend running, Vite dev server with
// /api proxied to it, and `playwright` + Chrome installed (npm i -D playwright).
// Usage: DEMO_OUT=./demo-out DEMO_BASE=http://localhost:5173/ node scripts/demo-recorder.mjs
// Then convert demo.webm to H.264 mp4 with ffmpeg (see README).
import { chromium } from 'playwright'
import fs from 'node:fs'
import path from 'node:path'

const OUT = process.env.DEMO_OUT || './demo-out'
const BASE = process.env.DEMO_BASE || 'http://localhost:5173/'
const VIDEO_DIR = path.join(OUT, 'video')
fs.mkdirSync(VIDEO_DIR, { recursive: true })
const started = Date.now()
const log = (msg) => console.log(`[${((Date.now() - started) / 1000).toFixed(1)}s] ${msg}`)
const wait = (ms) => new Promise((r) => setTimeout(r, ms))

const browser = await chromium.launch({ channel: 'chrome' })
const context = await browser.newContext({
  viewport: { width: 1920, height: 1080 },
  deviceScaleFactor: 1,
  geolocation: { latitude: 33.5883, longitude: -7.6114 },
  permissions: ['geolocation'],
  locale: 'fr-FR',
  recordVideo: { dir: VIDEO_DIR, size: { width: 1920, height: 1080 } },
})
const page = await context.newPage()
page.on('console', (m) => { if (m.type() === 'error') console.log('PAGE ERROR:', m.text().slice(0, 160)) })

async function injectOverlays() {
  await page.evaluate(() => {
    if (document.getElementById('demo-caption')) return
    const style = document.createElement('style')
    style.textContent = `
      #demo-caption { position: fixed; left: 50%; bottom: 26px; transform: translateX(-50%) translateY(14px);
        max-width: 80%; background: rgba(8,14,28,.88); color:#fff; border:2px solid rgba(255,255,255,.92);
        border-radius: 16px; padding: 14px 30px; font: 600 26px/1.35 'Manrope','Segoe UI',sans-serif;
        text-align:center; opacity:0; transition: opacity .35s ease, transform .35s ease; z-index: 2147483000;
        box-shadow: 0 10px 30px rgba(0,0,0,.35); pointer-events:none; letter-spacing:.1px; }
      #demo-caption.show { opacity:1; transform: translateX(-50%) translateY(0); }
      #demo-cursor { position: fixed; left:0; top:0; width:24px; height:24px; z-index:2147483001; pointer-events:none;
        filter: drop-shadow(0 2px 3px rgba(0,0,0,.55)); }
      #demo-cursor svg { display:block; }
      .demo-ripple { position: fixed; width: 18px; height:18px; margin:-9px 0 0 -9px; border-radius:50%;
        border: 2px solid rgba(255,255,255,.9); background: rgba(59,130,246,.35); z-index:2147483002; pointer-events:none;
        animation: demo-ripple .55s ease-out forwards; }
      @keyframes demo-ripple { from { transform: scale(.4); opacity:.9 } to { transform: scale(3.2); opacity:0 } }
      #demo-title { position: fixed; inset:0; z-index:2147483003; display:flex; flex-direction:column; align-items:center; justify-content:center;
        gap: 10px; background: radial-gradient(1200px 600px at 50% 40%, #123a63 0%, #081426 70%);
        color:#fff; opacity:0; transition: opacity .5s ease; pointer-events:none; }
      #demo-title.show { opacity:1 }
      #demo-title .t1 { font: 700 76px/1.05 'Manrope','Segoe UI',sans-serif; letter-spacing:-1.5px }
      #demo-title .t2 { font: 500 28px/1.3 'Manrope','Segoe UI',sans-serif; color:#cfe3ff }
      #demo-title .t3 { margin-top: 20px; font: 600 15px/1 'Manrope',sans-serif; letter-spacing:3px; color:#7fb0e8; text-transform:uppercase }
      body { cursor: none !important }
    `
    document.head.appendChild(style)
    const cap = document.createElement('div'); cap.id = 'demo-caption'
    const cur = document.createElement('div'); cur.id = 'demo-cursor'
    cur.innerHTML = '<svg width="24" height="24" viewBox="0 0 24 24"><path d="M4 2 L20 12 L12.5 13.5 L16 21 L13 22 L9.5 14.5 L4 20 Z" fill="#fff" stroke="#0f172a" stroke-width="1.4" stroke-linejoin="round"/></svg>'
    const title = document.createElement('div'); title.id = 'demo-title'
    title.innerHTML = '<div class="t1">Casa Fjib.</div><div class="t2">Votre guide intelligent de Casablanca</div><div class="t3">DÃ©mo produit Â· PFA Sujet 32</div>'
    document.body.append(cap, cur, title)
    window.__cap = cap; window.__cur = cur; window.__title = title
    document.addEventListener('mousemove', (e) => {
      cur.style.transform = `translate(${e.clientX}px, ${e.clientY}px)`
    }, true)
    document.addEventListener('mousedown', (e) => {
      const r = document.createElement('div'); r.className = 'demo-ripple'
      r.style.left = e.clientX + 'px'; r.style.top = e.clientY + 'px'
      document.body.appendChild(r); setTimeout(() => r.remove(), 650)
    }, true)
  })
}

async function caption(text) {
  log('caption: ' + text)
  await page.evaluate((t) => {
    const c = window.__cap
    if (!c) return
    c.textContent = t
    requestAnimationFrame(() => c.classList.add('show'))
  }, text)
}

async function title(on) {
  await page.evaluate((v) => window.__title?.classList.toggle('show', v), on)
}

async function moveTo(x, y, steps = 18) {
  await page.mouse.move(x, y, { steps })
  await wait(180)
}

async function clickOn(selector) {
  const loc = page.locator(selector).first()
  await loc.waitFor({ state: 'visible', timeout: 20000 })
  const box = await loc.boundingBox()
  if (!box) throw new Error('no bounding box for ' + selector)
  await moveTo(box.x + box.width / 2, box.y + box.height / 2)
  await page.mouse.down(); await wait(90); await page.mouse.up()
  await wait(400)
}

async function typeInto(selector, text) {
  await clickOn(selector)
  const loc = page.locator(selector).first()
  await loc.fill('')
  await loc.pressSequentially(text, { delay: 45 })
  await wait(300)
}

async function smoothWindowScroll(top) {
  await page.evaluate((y) => window.scrollBy({ top: y, behavior: 'smooth' }), top)
  await wait(1200)
}

async function scrollSidebarTo(selector) {
  await page.evaluate((sel) => {
    const el = document.querySelector(sel)
    el?.scrollIntoView({ block: 'start', behavior: 'smooth' })
  }, selector)
  await wait(1300)
}

try {
  await page.goto(BASE, { waitUntil: 'networkidle', timeout: 60000 })
  await wait(1200)
  await injectOverlays()
  await wait(500)
  log('title card in')
  await title(true)
  await wait(3200)
  await title(false)
  await wait(900)

  // ---------- Scene 1: home ----------
  await caption('Bienvenue sur Casa Fjib â€” votre guide local intelligent de Casablanca')
  await wait(2800)
  await smoothWindowScroll(620)
  await caption('Explorez par catÃ©gorie : restaurants, Ã©vÃ©nements, activitÃ©s, musÃ©esâ€¦')
  await wait(2400)
  await smoothWindowScroll(760)
  await caption('Agenda culturel et parcours thÃ©matiques curatÃ©s par la ville')
  await wait(2600)
  await smoothWindowScroll(-1500)
  await wait(600)

  // ---------- Scene 2: assistant ----------
  await caption('DÃ©crivez votre journÃ©e idÃ©ale en langage naturel')
  await typeInto('#trip-search input', 'Que visiter Ã  Casablanca en une journÃ©e ?')
  await wait(500)
  await caption('Lâ€™IA comprend la demande et interroge le catalogue local')
  await clickOn('#trip-search button.cf-action')
  await page.waitForSelector('.discovery-results', { timeout: 30000 })
  await page.waitForFunction(
    () => (document.querySelector('.direct-answer')?.textContent || '').trim().length > 40,
    { timeout: 60000 },
  )
  await wait(1800)
  await caption('Lâ€™assistant rÃ©pond avec des lieux rÃ©els â€” chaque rÃ©ponse est sourcÃ©e')
  await wait(2800)
  const card = page.locator('.match-card').first()
  if (await card.count()) {
    const b = await card.boundingBox()
    if (b) await moveTo(b.x + Math.min(220, b.width / 2), b.y + 60)
    await wait(1300)
  }
  await caption('Lieux rÃ©els : quartier, budget, horaires et source vÃ©rifiable')
  await wait(2600)

  // ---------- Scene 3: create itinerary (geolocation + auto build) ----------
  await caption('Un clic sur Â« CrÃ©er un itinÃ©raire Â» : gÃ©olocalisation puis gÃ©nÃ©ration automatique')
  await clickOn('.discovery-bar button')
  await page.waitForSelector('.plan-progress', { timeout: 8000 }).catch(() => {})
  await caption('Position demandÃ©e au navigateur, itinÃ©raire construit automatiquement')
  await page.waitForSelector('.stop-card', { timeout: 90000 })
  await wait(1800)
  await caption('ItinÃ©raire optimisÃ© : Ã©tapes ordonnÃ©es, temps de trajet et budget respectÃ©s')
  await wait(2600)
  await scrollSidebarTo('.results')
  await wait(900)
  await caption('Chaque Ã©tape est justifiÃ©e : horaires, tarif, mÃ©tÃ©o et conseil local')
  await wait(2800)
  await page.evaluate(() => document.querySelector('.sidebar')?.scrollBy({ top: 430, behavior: 'smooth' }))
  await wait(2000)
  await caption('Verrouillez, remplacez ou Ã©coutez lâ€™histoire de chaque lieu')
  await wait(2400)

  // ---------- Scene 4: share ----------
  await scrollSidebarTo('.actions-bar')
  await wait(900)
  await caption('Partage par QR code et export GPX pour le terrain')
  await clickOn('.actions-bar button')
  await wait(2000)

  // ---------- Scene 5: adjust controls + regenerate ----------
  await scrollSidebarTo('.planner-form')
  await wait(800)
  await caption('Ajustez durÃ©e, budget, transport et mode voyageur')
  const range = page.locator('.planner-form input[type=range]').first()
  const rb = await range.boundingBox()
  if (rb) {
    const y = rb.y + rb.height / 2
    await moveTo(rb.x + rb.width * 0.35, y, 12)
    await page.mouse.down()
    await page.mouse.move(rb.x + rb.width * 0.62, y, { steps: 22 })
    await page.mouse.up()
    await wait(600)
  }
  await clickOn('label:has-text("Transport") select')
  await page.selectOption('label:has-text("Transport") select', 'tram')
  await wait(700)
  await caption('DurÃ©e Ã©tendue et transport en tramway â€” lâ€™itinÃ©raire est recalculÃ©')
  await clickOn('.submit-btn')
  await page.waitForSelector('.stop-card', { timeout: 90000 })
  await wait(2200)
  await scrollSidebarTo('.results')
  await wait(1400)

  // ---------- Scene 6: map ----------
  await caption('Carte interactive : tracÃ©, Ã©tapes numÃ©rotÃ©es et temps par segment')
  await wait(1400)
  await clickOn('.leaflet-control-zoom-in')
  await wait(1600)
  const pins = page.locator('.stop-pin')
  const nPins = await pins.count()
  const vp = page.viewportSize()
  for (let i = 0; i < nPins; i++) {
    const pb = await pins.nth(i).boundingBox()
    if (!pb || pb.width === 0) continue
    const x = pb.x + pb.width / 2
    const y = pb.y + pb.height / 2
    if (x > 470 && x < vp.width - 40 && y > 80 && y < vp.height - 120) {
      await moveTo(x, y)
      await page.mouse.down(); await wait(80); await page.mouse.up()
      await wait(1000)
      break
    }
  }
  await caption('Chaque point ouvre son dÃ©tail : durÃ©e de visite et quartier')
  await wait(2800)

  // ---------- Scene 7: back home + outro ----------
  await clickOn('a[href="#home"]')
  await page.waitForSelector('.cf', { timeout: 15000 })
  await wait(1000)
  await smoothWindowScroll(1900)
  await caption('Parcours thÃ©matiques et agenda culturel : tout Casablanca en un seul endroit')
  await wait(3000)
  await caption('Casa Fjib â€” Casablanca, beyond the ordinary.')
  await wait(2600)
  await title(true)
  await wait(2600)
  log('done')
} finally {
  await context.close()
  await browser.close()
  const video = await page.video()?.path()
  if (video) {
    const dest = path.join(OUT, 'demo.webm')
    fs.copyFileSync(video, dest)
    console.log('VIDEO=' + dest)
  }
}

