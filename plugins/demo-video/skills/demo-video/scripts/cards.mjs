#!/usr/bin/env node
/**
 * Stage: title and closing cards.
 *
 * Renders the plan's cards to <workspace>/cards/{title,closing}.png in a
 * headless browser.
 *
 * Cards are drawn in a browser rather than with ffmpeg's drawtext because
 * drawtext places one string, in one font, at one size — it cannot lay out a
 * headline, a chip row and a credit line, and it cannot use the project's own
 * webfonts. Those fonts are the single cheapest thing that makes a demo look
 * like it belongs to the product rather than to a video tool.
 *
 * Font discovery: fonts named in the plan are loaded from disk via @font-face.
 * woff2 works directly in Chromium (unlike libass, which needs the decoded ttf
 * that build.py handles separately for captions). If nothing is found the card
 * falls back to system stacks and says so, because a silent fallback looks
 * subtly wrong rather than obviously broken.
 *
 * Usage: cards.mjs --plan demo.json --workspace <dir>
 */

import { readFile, writeFile, unlink } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { createHash } from 'node:crypto'
import { join } from 'node:path'
import { HERE, ensureDir, parseArgs, requireArgs, launchBrowser, resolveConfig } from './lib.mjs'

const args = parseArgs(process.argv.slice(2))
const [planPath, wsPath] = requireArgs(args, ['plan', 'workspace'])

// Deliberately neutral, and only a last resort. Carrying one project's palette
// into another's cards is the fastest way to make a demo look like a template
// dropped on top of the work — the mismatch is most obvious at the cut between
// the card and the first real frame. Run theme.mjs to derive these from the
// project actually being filmed.
const DEFAULT_THEME = {
  ground: '#FFFFFF', surface: '#FFFFFF', line: '#E4E4E7',
  ink: '#18181B', inkMuted: '#52525B', inkFaint: '#A1A1AA', accent: '#2563EB',
}

const SYSTEM = {
  display: "Georgia, 'Times New Roman', serif",
  sans: "-apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
  mono: "ui-monospace, Menlo, Consolas, monospace",
}

function fontFaces(faces = []) {
  const usable = faces.filter((f) => f.file && existsSync(f.file))
  const css = usable.map((f) => `
      @font-face {
        font-family: '${f.family}';
        src: url('file://${f.file}') format('${f.file.endsWith('.woff2') ? 'woff2-variations' : 'truetype'}');
        font-weight: 100 900;
        font-display: block;
      }`).join('\n')
  return { css, families: usable.map((f) => f.family) }
}

function stack(family, fallback) {
  return family ? `'${family}', ${fallback}` : fallback
}

const sha256 = (buf) => createHash('sha256').update(buf).digest('hex')

// Visual style packs for the card renderer. `editorial` is the original
// look and stays the default rendering path — its CSS in card.html is
// unconditional, and none of the other packs' rules are scoped to match it,
// so selecting it byte-for-byte reproduces a pre-pack render.
const PACKS = ['editorial', 'phosphor', 'blueprint', 'swiss']

// Deterministic from the repo, same idiom build.py's seeded_transitions()
// uses for transition choice (hash a seed+salt string, no cross-script
// import): re-rendering the same project always lands on the same pack,
// and unrelated projects still land on different ones.
function seededPack(plan) {
  const seed = plan.config?.seed || plan.repo?.name || 'demo'
  const digest = createHash('sha256').update(`${seed}:cards.pack`).digest()
  return PACKS[digest[0] % PACKS.length]
}

// A human-readable description of how two same-purpose PNGs differ, for the
// determinism self-check's failure message. Byte offset is more actionable
// than a hash mismatch alone when tracking down what a Chrome update changed.
function byteDelta(expected, actual) {
  if (expected.length !== actual.length) {
    return `${expected.length} bytes stored vs ${actual.length} bytes recaptured ` +
      `(${actual.length - expected.length >= 0 ? '+' : ''}${actual.length - expected.length})`
  }
  for (let i = 0; i < expected.length; i++) {
    if (expected[i] !== actual[i]) return `same length, first differing byte at offset ${i}`
  }
  return 'byte-identical' // callers only reach here after a failed .equals() check
}

// Path geometry for the blueprint pack's self-drawing frame, in real pixel
// coordinates rather than a stretched 0-100 viewBox. A square viewBox
// non-uniformly scaled to fit the card's actual (often far from square)
// aspect ratio, combined with an animated stroke-dashoffset, was the cause of
// a real frame-0 capture mismatch at some viewport sizes — see the CSS
// comment beside .blueprint-lines in card.html. Computing coordinates for
// the exact vw/vh here means the SVG's viewBox never needs to stretch.
function blueprintPaths(vw, vh) {
  const m = 64 // inset from the card edge
  const c = 18 // corner bracket arm length
  const accentW = Math.round(vw * 0.22)
  const accentY = vh - m - 26
  const frame = `M ${m} ${m} L ${vw - m} ${m} L ${vw - m} ${vh - m} L ${m} ${vh - m} Z`
  const cornerTL = `M ${m} ${m + c} L ${m} ${m} L ${m + c} ${m}`
  const cornerBR = `M ${vw - m} ${vh - m - c} L ${vw - m} ${vh - m} L ${vw - m - c} ${vh - m}`
  const accent = `M ${m + 40} ${accentY} L ${m + 40 + accentW} ${accentY}`
  return [
    `<path pathLength="1" class="bp-frame" d="${frame}" />`,
    `<path pathLength="1" class="bp-corner-tl" d="${cornerTL}" />`,
    `<path pathLength="1" class="bp-corner-br" d="${cornerBR}" />`,
    `<path pathLength="1" class="bp-accent" d="${accent}" />`,
  ].join('')
}

function escapeHtml(s) {
  return String(s).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]))
}

function creditLine(identity, repoUrl, subtle) {
  const bits = []
  if (identity?.name) bits.push(`<span class="who">${escapeHtml(identity.name)}</span>`)
  if (identity?.site) bits.push(`<span class="link">${escapeHtml(identity.site)}</span>`)
  if (repoUrl) bits.push(`<span class="link">${escapeHtml(repoUrl)}</span>`)
  if (!bits.length) return ''
  return `<p class="credit${subtle ? ' subtle' : ''}">` +
    bits.join('<span class="sep">·</span>') + '</p>'
}

function bodyFor(kind, plan) {
  const card = (plan.cards || {})[kind] || {}
  const identity = plan.identity || {}
  const product = plan.repo?.name || card.product || ''
  // The repo URL is redundant on the title card (you have not earned the click
  // yet) and useful on the end card — closing or cta — so only those carry it.
  const repoUrl = kind === 'closing' || kind === 'cta' ? (plan.repo?.shortUrl || '') : ''

  const parts = [`<div class="wordmark"><div class="dot"></div><span class="name">${escapeHtml(product)}</span></div>`]

  if (card.headline) {
    parts.push(`<h1>${escapeHtml(card.headline)}` +
      (card.quiet ? `<span class="quiet">${escapeHtml(card.quiet)}</span>` : '') + '</h1>')
  }
  if (card.sub) parts.push(`<p class="sub">${escapeHtml(card.sub)}</p>`)
  if (kind === 'title') parts.push('<div class="rule"></div>')
  if (card.chips?.length) {
    parts.push('<div class="chips">' +
      card.chips.map((c) => `<span class="chip">${escapeHtml(c)}</span>`).join('') + '</div>')
  }
  // A cta card ends a pitch: one action, stated once, next to the exact place
  // to take it. Anything beyond a single action + destination dilutes both.
  if (kind === 'cta' && (card.action || card.contact)) {
    const row = []
    if (card.action) row.push(`<span class="cta-action">${escapeHtml(card.action)}</span>`)
    if (card.contact) row.push(`<span class="cta-contact">${escapeHtml(card.contact)}</span>`)
    parts.push(`<div class="cta-row">${row.join('')}</div>`)
  }
  parts.push(creditLine(identity, repoUrl, kind === 'title'))
  return parts.join('\n')
}

async function main() {
  const plan = JSON.parse(await readFile(planPath, 'utf8'))
  const cfg = resolveConfig(plan)
  const dest = await ensureDir(join(wsPath, 'cards'))
  const template = await readFile(join(HERE, '..', 'assets', 'cards', 'card.html'), 'utf8')

  const theme = { ...DEFAULT_THEME, ...(plan.cards?.theme || {}) }

  // Plan wins if set. Otherwise compute it and write it back, same precedent
  // as theme.mjs's --write: the choice becomes a visible, ordinary plan
  // value instead of a hidden side effect of re-running this script, and a
  // later run of the same plan repeats it without recomputing anything.
  const pack = plan.cards?.pack || seededPack(plan)
  if (!plan.cards?.pack) {
    plan.cards = { ...(plan.cards || {}), pack }
    await writeFile(planPath, JSON.stringify(plan, null, 2) + '\n')
    console.log(`  pack       ${pack}  (chosen from the repo name; written to ${planPath})`)
  } else {
    console.log(`  pack       ${pack}`)
  }

  const fps = cfg.fps
  // How long the card's motion lasts. build.py holds the final frame for the
  // rest of the beat, so this only needs to cover the animation itself.
  const motionSeconds = plan.cards?.motionSeconds ?? 2.2

  // A card runs for as long as its beat does, so the drift covers the whole
  // shot rather than stopping partway and leaving a frozen tail.
  const durationFor = async (kind) => {
    const beat = (plan.beats || []).find((b) => b.card === kind)
    if (!beat) return motionSeconds
    let narration = 0
    try {
      const t = JSON.parse(await readFile(join(wsPath, 'timings', `${beat.id}.json`), 'utf8'))
      narration = t.duration || 0
    } catch { /* narration not rendered yet; fall back below */ }
    return Math.max(narration, beat.minDuration || 0, motionSeconds)
  }
  const fonts = plan.config?.fonts || {}
  const { css, families } = fontFaces(fonts.faces)

  if (!families.length) {
    console.log('  note: no project fonts found — cards will use system stacks.')
  }

  const browser = await launchBrowser(plan.repo?.root, {
    args: ['--no-sandbox', '--force-color-profile=srgb', '--font-render-hinting=none',
      // file:// pages load fonts from other directories; without this Chromium
      // blocks them as cross-origin local reads and silently falls back.
      '--allow-file-access-from-files'],
  })

  const kinds = Object.keys(plan.cards || {}).filter((k) => k !== 'theme' && k !== 'pack')
  console.log(`Rendering ${kinds.length} card(s):`)

  // Sha256 of each card's first, middle and last frame, written to
  // cards/hashes.json so verify.py (and a later render of the same plan) can
  // prove the capture was reproducible without re-rendering.
  const hashes = {}

  const vw = plan.config?.viewport?.width ?? 1920
  const vh = plan.config?.viewport?.height ?? 1080
  for (const kind of kinds) {
    const seconds = await durationFor(kind)
    const html = template
      .replaceAll('__DURATION__', seconds.toFixed(2))
      .replace('__FONT_FACES__', css)
      .replace('__BODY__', bodyFor(kind, plan))
      .replace('__GROUND__', theme.ground).replace('__SURFACE__', theme.surface)
      .replace('__LINE__', theme.line).replace('__INK__', theme.ink)
      .replace('__INK_MUTED__', theme.inkMuted).replace('__INK_FAINT__', theme.inkFaint)
      .replace('__ACCENT__', theme.accent)
      .replaceAll('__VW__', String(vw)).replaceAll('__VH__', String(vh))
      .replaceAll('__DISPLAY__', stack(fonts.display, SYSTEM.display))
      .replaceAll('__SANS__', stack(fonts.sans, SYSTEM.sans))
      .replaceAll('__MONO__', stack(fonts.mono, SYSTEM.mono))
      .replaceAll('__PACK__', pack)
      .replace('__BLUEPRINT_PATHS__', blueprintPaths(vw, vh))

    const tmp = join(dest, `.${kind}.html`)
    await writeFile(tmp, html)

    const page = await browser.newPage()
    await page.setViewport({ width: vw, height: vh, deviceScaleFactor: 1 })
    await page.goto(`file://${tmp}`, { waitUntil: 'networkidle0' })
    await page.evaluate(() => document.fonts.ready)

    // Browsers load webfonts lazily: a family declared but not painted is never
    // fetched, so a naive fonts.check() reports false for it even when nothing
    // is wrong. Force each family to load first, then check.
    const ok = await page.evaluate(async (fams) => {
      if (!fams.length) return true
      await Promise.all(fams.map((f) => document.fonts.load(`100px '${f}'`)))
      return fams.every((f) => document.fonts.check(`100px '${f}'`))
    }, families)

    const seqDir = await ensureDir(join(dest, kind))
    const frames = Math.max(1, Math.round(seconds * fps))

    // Deterministic capture: pause every animation, then seek currentTime
    // frame by frame. Wall-clock capture drifts and drops frames, which would
    // make a re-render differ from the original for no reason.
    //
    // Enumerate ONCE and hold the array. A live re-query is not equivalent:
    // pausing pulls compositor-thread animations back to the main thread, and
    // a finished animation can disappear from getAnimations() entirely, at
    // which point the element renders unstyled.
    await page.evaluate(() => {
      window.__anims = document.getAnimations()
      window.__anims.forEach((a) => a.pause())
    })

    // One throwaway capture at a time that is NOT the first real frame. The
    // first captureScreenshot after load is unreliable regardless of content,
    // and seeking to a value currentTime already holds invalidates nothing —
    // the compositor never re-commits and the stale first paint is captured
    // again. Seeking somewhere far away forces a real commit.
    const client = await page.createCDPSession()
    await page.evaluate(() => { for (const a of window.__anims) a.currentTime = 999999 })
    await client.send('Page.captureScreenshot', { format: 'png', fromSurface: true })

    const midFrame = Math.floor((frames - 1) / 2)
    const lastFrame = frames - 1
    const sample = {}
    let firstFrameBuf = null

    for (let f = 0; f < frames; f++) {
      await page.evaluate((ms) => {
        for (const a of window.__anims) a.currentTime = ms
      }, (f / fps) * 1000)
      const { data } = await client.send('Page.captureScreenshot', {
        format: 'png', fromSurface: true, captureBeyondViewport: true,
        optimizeForSpeed: true,
        clip: { x: 0, y: 0, width: vw, height: vh, scale: 1 },
      })
      const buf = Buffer.from(data, 'base64')
      const name = `f${String(f).padStart(5, '0')}.png`
      await writeFile(join(seqDir, name), buf)
      if (f === 0) { sample.first = { file: name, sha256: sha256(buf) }; firstFrameBuf = buf }
      if (f === midFrame) sample.middle = { file: name, sha256: sha256(buf) }
      if (f === lastFrame) sample.last = { file: name, sha256: sha256(buf) }
    }
    hashes[kind] = sample

    // In-run determinism self-check: force a repaint away from frame 0, seek
    // back and recapture once. A Chrome update that regresses the frame-0
    // workaround (see the capture comment above) shows up here immediately
    // instead of silently in a later, unrelated render — this is the loud
    // failure that regression needs.
    await page.evaluate(() => { for (const a of window.__anims) a.currentTime = 999999 })
    await page.evaluate(() => { for (const a of window.__anims) a.currentTime = 0 })
    const { data: recheckData } = await client.send('Page.captureScreenshot', {
      format: 'png', fromSurface: true, captureBeyondViewport: true,
      optimizeForSpeed: true,
      clip: { x: 0, y: 0, width: vw, height: vh, scale: 1 },
    })
    const recheckBuf = Buffer.from(recheckData, 'base64')
    if (!recheckBuf.equals(firstFrameBuf)) {
      console.error(`error: ${kind} frame 0 is not deterministic within this run — ` +
        `recapture differs from the stored f00000.png (${byteDelta(firstFrameBuf, recheckBuf)})`)
      process.exit(1)
    }

    // A still of the settled card, for the storyboard and for any consumer that
    // does not want the sequence.
    const still = join(dest, `${kind}.png`)
    await page.evaluate(() => { for (const a of window.__anims) a.currentTime = 999999 })
    await page.screenshot({ path: still })

    await page.close()
    await unlink(tmp).catch(() => {})

    console.log(`  ${ok ? '\x1b[32m✓\x1b[0m' : '\x1b[33m!\x1b[0m'} ${kind.padEnd(10)} ` +
      `${frames} frames (${seconds.toFixed(1)}s) + still` + (ok ? '' : '   webfonts did not load; using fallback type'))
    if (!ok) process.exitCode = 1
  }

  await browser.close()
  await writeFile(join(dest, 'hashes.json'), JSON.stringify(hashes, null, 2) + '\n')
}

await main()
