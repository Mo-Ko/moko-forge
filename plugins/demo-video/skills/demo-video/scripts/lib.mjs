/**
 * Shared browser plumbing: puppeteer resolution, the synthetic cursor, selector
 * resolution, and the screencast-to-CFR-clip encoder.
 *
 * Kept in one place because probe.mjs, storyboard.mjs and record.mjs must all
 * resolve selectors *identically*. If the probe resolved a selector differently
 * from the recorder, the probe would bless a plan that then films the wrong
 * element, which is the exact failure the probe exists to prevent.
 *
 * A note for anyone auditing this file: page.evaluate / page.evaluateHandle /
 * page.$eval are puppeteer's "run this function in the page" helpers, not
 * JavaScript eval(). The callbacks below are serialised and executed in the
 * browser context against selectors from the plan; no string is ever compiled
 * as code, and nothing from the network reaches them.
 */

import { spawn } from 'node:child_process'
import { readdirSync, readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { existsSync } from 'node:fs'
import { mkdir, writeFile } from 'node:fs/promises'
import { homedir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

export const HERE = dirname(fileURLToPath(import.meta.url))

/* ------------------------------------------------------------------ config */

// Built-in defaults for every config key a plan or the user config file can
// set. Mirrors CONFIG_DEFAULTS in lib.py exactly — the two languages resolve
// a covered key identically, or a config file changes what one stage renders
// without the others agreeing. `crossfade` is null rather than a number:
// unset means each transition picks its own length; a numeric default here
// would silently pin every cut. `langCode` is null for the same reason
// narrate.py derives it from the voice when unset. Identity is not a key
// here — it is asked per run, not configured.
const CONFIG_DEFAULTS = {
  voice: 'bm_george',
  langCode: null,
  speed: 1.0,
  captionStyle: {},
  crossfade: null,
  fps: 30,
  deviceScaleFactor: 2,
  targetLufs: -16.0,
  deliverables: {},
}

/** ~/.config/demo-video/config.json, honouring XDG_CONFIG_HOME. */
export function configPath() {
  const base = process.env.XDG_CONFIG_HOME || join(homedir(), '.config')
  return join(base, 'demo-video', 'config.json')
}

export function loadUserConfig() {
  const path = configPath()
  if (!existsSync(path)) return {}
  try {
    return JSON.parse(readFileSync(path, 'utf8'))
  } catch (e) {
    throw new Error(`config at ${path} is not valid JSON — ${e.message}`)
  }
}

/**
 * Merge precedence: plan.config > user config file > built-in default.
 *
 * Implemented once and used by every stage — see resolve_config in lib.py
 * for the identical rule on the Python side. Dict-valued keys (captionStyle,
 * deliverables) merge key-by-key; scalar keys take the highest-precedence
 * layer that actually set one (explicit null is treated as unset).
 */
export function resolveConfig(plan) {
  const userCfg = loadUserConfig()
  const planCfg = (plan && plan.config) || {}
  const resolved = {}
  for (const [key, def] of Object.entries(CONFIG_DEFAULTS)) {
    const fromUser = userCfg[key]
    const fromPlan = planCfg[key]
    if (def && typeof def === 'object' && !Array.isArray(def)) {
      resolved[key] = {
        ...def,
        ...(fromUser && typeof fromUser === 'object' ? fromUser : {}),
        ...(fromPlan && typeof fromPlan === 'object' ? fromPlan : {}),
      }
    } else {
      const pick = [fromPlan, fromUser].find((v) => v !== undefined && v !== null)
      resolved[key] = pick !== undefined ? pick : def
    }
  }
  return resolved
}

/* ------------------------------------------------------------------ deps */

/**
 * Find puppeteer without installing a second copy if the project already has one.
 * Most web repos carry puppeteer or playwright already; reusing the project's
 * copy means the browser version matches what the project tests against.
 */
export function resolvePuppeteer(repoRoot) {
  const candidates = [
    repoRoot && join(repoRoot, 'package.json'),
    repoRoot && join(repoRoot, 'frontend', 'package.json'),
    repoRoot && join(repoRoot, 'web', 'package.json'),
    repoRoot && join(repoRoot, 'client', 'package.json'),
    join(HERE, '..', 'package.json'),
  ].filter(Boolean)

  // Finding the package is not enough: a project can depend on puppeteer
  // without ever having downloaded the Chrome build it pins, and that failure
  // surfaces late and confusingly ("Could not find Chrome ver. X") after the
  // stage has already started. Worse, a caller that catches it may quietly fall
  // back to a degraded path — which is how a dark site once got a white
  // palette. So prefer a copy whose browser is actually on disk.
  let lastResort = null
  for (const pkg of candidates) {
    if (!existsSync(pkg)) continue
    let pup
    try {
      pup = createRequire(pkg)('puppeteer')
    } catch {
      continue
    }
    lastResort = lastResort || pup
    try {
      if (existsSync(pup.executablePath())) return pup
    } catch {
      /* executablePath() throws when nothing is configured; keep looking */
    }
  }
  if (lastResort) return lastResort
  throw new Error(
    'puppeteer not found. Run setup_check.py — it installs a skill-local copy ' +
      'only when the project does not already provide one.',
  )
}


/**
 * Where puppeteer's `browsers install` lays a downloaded Chrome, relative to
 * its versioned cache directory. Layout is fixed per OS/arch, not something
 * to probe for, so this is a lookup rather than a filesystem walk.
 */
export function cachedChromeSubpath() {
  if (process.platform === 'darwin') {
    const dir = process.arch === 'arm64' ? 'chrome-mac-arm64' : 'chrome-mac-x64'
    return [dir, 'Google Chrome for Testing.app', 'Contents', 'MacOS', 'Google Chrome for Testing']
  }
  if (process.platform === 'win32') return ['chrome-win64', 'chrome.exe']
  return ['chrome-linux64', 'chrome'] // linux and anything else unrecognised
}

/** Chrome builds puppeteer has already downloaded, newest first. */
export function cachedChromes() {
  const base = join(process.env.HOME || process.env.USERPROFILE || '', '.cache', 'puppeteer', 'chrome')
  const subpath = cachedChromeSubpath()
  try {
    return readdirSync(base)
      .sort()
      .reverse()
      .map((d) => join(base, d, ...subpath))
      .filter((p) => existsSync(p))
  } catch {
    return []
  }
}

/**
 * Launch a browser, coping with the common mismatch where the resolved
 * puppeteer pins a Chrome version that was never downloaded.
 *
 * This happens more often than it sounds: any repo can carry a puppeteer whose
 * pinned build differs from what is cached, and the failure surfaces as
 * "Could not find Chrome (ver. X)" partway through a stage. Rather than force a
 * multi-hundred-megabyte download mid-run, fall back to any cached build — a
 * demo recording does not care which Chrome it is, only that it renders.
 */
export async function launchBrowser(repoRoot, { args = [], ...rest } = {}) {
  const puppeteer = resolvePuppeteer(repoRoot)
  const base = { headless: true, args: ['--no-sandbox', ...args], ...rest }

  try {
    if (existsSync(puppeteer.executablePath())) return await puppeteer.launch(base)
  } catch { /* fall through to the cache */ }

  for (const executablePath of cachedChromes()) {
    try {
      return await puppeteer.launch({ ...base, executablePath })
    } catch { /* try the next build */ }
  }

  // Last resort: a normally-installed Google Chrome.
  try {
    return await puppeteer.launch({ ...base, channel: 'chrome' })
  } catch (e) {
    throw new Error(
      'could not launch a browser. puppeteer resolved, but neither its pinned ' +
        'Chrome nor any cached build nor a system Chrome could start.\n' +
        `Install one with:  npx puppeteer browsers install chrome\n${e.message.split('\n')[0]}`,
    )
  }
}

export function findFfmpeg() {
  const candidates = [
    '/opt/homebrew/opt/ffmpeg-full/bin/ffmpeg',
    '/usr/local/opt/ffmpeg-full/bin/ffmpeg',
  ]
  for (const c of candidates) if (existsSync(c)) return c
  return 'ffmpeg' // build.py does the strict check; capture only needs an encoder
}

/* ---------------------------------------------------------------- cursor */

/**
 * Headless Chromium renders no pointer, so a viewer cannot tell what is being
 * clicked. This overlay is deliberately passive: it listens for the real
 * mousemove/mousedown events that page.mouse dispatches rather than being
 * positioned directly, so it can never disagree with where the browser thinks
 * the cursor is. pointer-events:none and a max z-index keep it from altering
 * what it films.
 */
export function installCursor(accent) {
  const NS = 'http://www.w3.org/2000/svg'
  const root = document.createElement('div')
  root.id = '__demo_cursor_root'
  Object.assign(root.style, {
    position: 'fixed', inset: '0', pointerEvents: 'none',
    zIndex: '2147483647', contain: 'strict',
  })

  const svg = document.createElementNS(NS, 'svg')
  svg.setAttribute('width', '28')
  svg.setAttribute('height', '28')
  svg.setAttribute('viewBox', '0 0 28 28')
  Object.assign(svg.style, {
    position: 'absolute', left: '0', top: '0',
    transform: 'translate(-100px, -100px)',
    filter: 'drop-shadow(0 2px 5px rgba(20,15,12,.35))',
    willChange: 'transform',
  })

  const path = document.createElementNS(NS, 'path')
  path.setAttribute('d', 'M6 3 L6 21.5 L11 17 L14.2 24 L17.6 22.4 L14.4 15.6 L21 15.4 Z')
  path.setAttribute('fill', '#FFFFFF')
  path.setAttribute('stroke', accent)
  path.setAttribute('stroke-width', '1.6')
  path.setAttribute('stroke-linejoin', 'round')
  svg.appendChild(path)
  root.appendChild(svg)

  const attach = () => (document.body || document.documentElement).appendChild(root)
  if (document.body) attach()
  else document.addEventListener('DOMContentLoaded', attach, { once: true })

  let x = -100, y = -100
  addEventListener('mousemove', (e) => {
    x = e.clientX; y = e.clientY
    svg.style.transform = `translate(${x - 5}px, ${y - 3}px)`
  }, true)

  addEventListener('mousedown', () => {
    const ring = document.createElement('div')
    Object.assign(ring.style, {
      position: 'absolute', left: `${x}px`, top: `${y}px`,
      width: '14px', height: '14px', marginLeft: '-7px', marginTop: '-7px',
      borderRadius: '50%', border: `2.5px solid ${accent}`, opacity: '0.9',
      transition: 'transform 420ms cubic-bezier(.22,.8,.3,1), opacity 420ms linear',
    })
    root.appendChild(ring)
    requestAnimationFrame(() => {
      ring.style.transform = 'scale(3.4)'
      ring.style.opacity = '0'
    })
    setTimeout(() => ring.remove(), 460)
  }, true)
}

/* --------------------------------------------------------------- helpers */

export const sleep = (ms) => new Promise((r) => setTimeout(r, ms))
const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)

/**
 * Resolve one element from a step.
 *
 * `text` searches by visible text, optionally scoped by `within` and lifted to
 * an ancestor by `closest`. Scoping matters more than it looks: a word like
 * "Blog" often appears in a nav or sidebar *earlier in the DOM* than the button
 * you meant, so an unscoped text search silently clicks the wrong thing and the
 * beat films a stale screen. Always prefer `within` when the text is not unique.
 */
export async function findOne(page, step) {
  if (step.text) {
    const handle = await page.evaluateHandle(
      (text, closest, within) => {
        const root = within ? document.querySelector(within) : document.body
        if (!root) return null
        const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
        let node
        while ((node = walker.nextNode())) {
          if (node.textContent && node.textContent.trim().includes(text)) {
            const el = node.parentElement
            return closest ? el?.closest(closest) || el : el
          }
        }
        return null
      },
      step.text, step.closest || null, step.within || null,
    )
    const el = handle.asElement()
    if (!el) {
      throw new Error(
        `no element containing text ${JSON.stringify(step.text)}` +
          (step.within ? ` within ${step.within}` : ''),
      )
    }
    return el
  }
  const el = await page.$(step.selector)
  if (!el) throw new Error(`selector not found: ${step.selector}`)
  return el
}

/** How many elements a text step would match — used by the probe to spot ambiguity. */
export async function countMatches(page, step) {
  if (step.text) {
    return page.evaluate((text, within) => {
      const root = within ? document.querySelector(within) : document.body
      if (!root) return -1
      const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
      let node, n = 0
      while ((node = walker.nextNode())) {
        if (node.textContent && node.textContent.trim().includes(text)) n++
      }
      return n
    }, step.text, step.within || null)
  }
  return page.$$eval(step.selector, (els) => els.length).catch(() => 0)
}

export async function glideTo(page, target, { steps = 26, duration = 420 } = {}) {
  const from = page.__cursorAt || { x: target.x, y: target.y - 220 }
  const perStep = duration / steps
  for (let i = 1; i <= steps; i++) {
    const t = ease(i / steps)
    await page.mouse.move(from.x + (target.x - from.x) * t, from.y + (target.y - from.y) * t)
    await sleep(perStep)
  }
  page.__cursorAt = target
}

export async function centerOf(page, step) {
  const el = await findOne(page, step)
  await el.scrollIntoView().catch(() => {})
  const box = await el.boundingBox()
  if (!box) throw new Error(`element has no box: ${step.selector || step.text}`)
  return { x: box.x + box.width / 2, y: box.y + box.height / 2, box }
}

/* ------------------------------------------------------------ screencast */

export class Screencast {
  constructor(page, maxWidth, maxHeight) {
    this.page = page
    this.maxWidth = maxWidth
    this.maxHeight = maxHeight
    this.frames = []
  }

  async start() {
    this.client = await this.page.createCDPSession()
    this.client.on('Page.screencastFrame', ({ data, sessionId, metadata }) => {
      // Acknowledge immediately or Chrome throttles the stream to a crawl.
      this.client.send('Page.screencastFrameAck', { sessionId }).catch(() => {})
      this.frames.push({ data, ts: metadata.timestamp })
    })
    await this.client.send('Page.startScreencast', {
      format: 'jpeg', quality: 92, everyNthFrame: 1,
      maxWidth: this.maxWidth, maxHeight: this.maxHeight,
    })
  }

  async stop() {
    await this.client.send('Page.stopScreencast').catch(() => {})
    await sleep(120)
    // Chrome emits a frame only when the page changes, so a beat ending in a
    // hold produces nothing after its last visual change. Without the real stop
    // time the final frame would get only a fallback tail and end seconds early.
    this.endTs = Date.now() / 1000
    return this.frames
  }
}

/**
 * Turn timestamped frames into a constant-frame-rate clip.
 *
 * Chrome only emits a frame when something changes, so the raw stream is wildly
 * variable-rate. Each frame becomes a concat-demuxer entry with an explicit
 * duration and ffmpeg resamples to exact CFR — a three-second motionless hold
 * costs one frame on disk and still occupies three seconds of output.
 *
 * `spans` compresses recorded waits (see record.mjs) by scaling only the frame
 * durations inside them, so a 30-second model call becomes two seconds of
 * sped-up activity rather than half a minute of a frozen screen.
 */
export async function encodeFrames({ frames, framesDir, outPath, fps, spans = [], endTs = null, ffmpeg, tail = 0.4 }) {
  if (!frames.length) throw new Error('screencast produced no frames')

  const base = frames[0].ts
  const scaleAt = (ts) => {
    for (const s of spans) {
      if (ts >= s.start && ts <= s.end) {
        const actual = s.end - s.start
        return actual > s.target ? s.target / actual : 1
      }
    }
    return 1
  }

  const entries = []
  let total = 0
  for (let i = 0; i < frames.length; i++) {
    const start = frames[i].ts - base
    const lastEnd = endTs && endTs - base > start ? endTs - base : start + tail
    const next = i + 1 < frames.length ? frames[i + 1].ts - base : lastEnd
    const duration = (next - start) * scaleAt(frames[i].ts)
    if (duration <= 0.0005) continue
    const name = `f${String(i).padStart(5, '0')}.jpg`
    await writeFile(join(framesDir, name), Buffer.from(frames[i].data, 'base64'))
    entries.push(`file '${name}'\nduration ${duration.toFixed(4)}`)
    total += duration
  }
  if (!entries.length) throw new Error('every frame had zero duration')

  // The concat demuxer ignores the last entry's duration unless another follows,
  // so the final image is repeated — and the output is capped with -t, because
  // that repeat would otherwise play for its own default length and inflate the
  // clip by seconds.
  const lastName = entries[entries.length - 1].match(/file '(.+)'/)[1]
  entries.push(`file '${lastName}'`)
  await writeFile(join(framesDir, 'list.txt'), entries.join('\n') + '\n')

  await runProcess(ffmpeg, [
    '-y', '-loglevel', 'error',
    '-f', 'concat', '-safe', '0', '-i', join(framesDir, 'list.txt'),
    '-vf', `fps=${fps}`,
    '-c:v', 'libx264', '-preset', 'veryfast', '-crf', '12',
    '-pix_fmt', 'yuv420p', '-r', String(fps),
    '-t', total.toFixed(3),
    outPath,
  ])
  return { kept: entries.length - 1, duration: total }
}

export function runProcess(cmd, argv) {
  return new Promise((res, rej) => {
    const p = spawn(cmd, argv, { stdio: ['ignore', 'ignore', 'pipe'] })
    let err = ''
    p.stderr.on('data', (d) => (err += d))
    p.on('close', (code) =>
      code === 0 ? res() : rej(new Error(`${cmd} exited ${code}: ${err.slice(0, 400)}`)))
  })
}

/* ------------------------------------------------------------------ cli */

export function parseArgs(argv) {
  const out = { _: [] }
  for (let i = 0; i < argv.length; i++) {
    const a = argv[i]
    if (a.startsWith('--')) {
      const [k, v] = a.slice(2).split('=')
      out[k] = v !== undefined ? v : (argv[i + 1] && !argv[i + 1].startsWith('--') ? argv[++i] : true)
    } else out._.push(a)
  }
  return out
}

export async function ensureDir(p) {
  await mkdir(p, { recursive: true })
  return p
}

export function requireArgs(args, names) {
  const missing = names.filter((n) => !args[n])
  if (missing.length) {
    console.error(`error: missing required flag(s): ${missing.map((m) => '--' + m).join(', ')}`)
    process.exit(2)
  }
  return names.map((n) => resolve(String(args[n])))
}
