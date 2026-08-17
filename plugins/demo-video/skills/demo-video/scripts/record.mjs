#!/usr/bin/env node
/**
 * Stage: capture (web strategy).
 *
 * Drives a running app with puppeteer and records each beat to its own clip:
 *
 *     <workspace>/clips/<id>.mp4    CFR intermediate, CRF 12
 *     <workspace>/roi/<id>.json     the zoom target's box, measured live
 *
 * Capture is CDP Page.startScreencast rather than a library's built-in video
 * recorder. Those record VP8 at a hardcoded low bitrate with no tuning, which
 * puts mosquito noise around every glyph — fatal for a demo whose whole point is
 * readable code and JSON. Driving CDP directly also lets us keep each frame's
 * timestamp, which is what makes wait-compression possible (see encodeFrames).
 *
 * Determinism: every beat drives to its starting state before recording begins,
 * so setup never lands in frame and no beat depends on another having run.
 * Actions assert loudly rather than continuing — a click that silently misses
 * produces a beat that films a stale screen while the narration claims
 * something happened, and that is very easy to ship without noticing.
 *
 * (page.evaluate / page.$eval below are puppeteer's run-in-page helpers, not
 * JavaScript eval — see the note at the top of lib.mjs.)
 *
 * Usage:
 *   record.mjs --plan demo.json --workspace <dir> [--beat id] [--include-optional]
 */

import { rm, writeFile, readFile } from 'node:fs/promises'
import { join } from 'node:path'
import {
  Screencast, centerOf, encodeFrames, ensureDir, findFfmpeg, findOne, glideTo,
  installCursor, parseArgs, requireArgs, launchBrowser, resolveConfig, sleep,
} from './lib.mjs'

const args = parseArgs(process.argv.slice(2))
const [planPath, wsPath] = requireArgs(args, ['plan', 'workspace'])

/* ------------------------------------------------------------------ actions */

async function perform(page, step, ctx) {
  switch (step.do) {
    case 'goto':
      await page.goto(step.url || ctx.config.appUrl, { waitUntil: 'networkidle2' })
      await sleep(step.settle ?? 400)
      break

    case 'waitFor':
      await page.waitForSelector(step.selector, { timeout: step.timeout || 20000 })
      break

    case 'waitForText':
      await page.waitForFunction(
        (t) => document.body && document.body.innerText.includes(t),
        { timeout: step.timeout || 20000, polling: 250 }, step.text,
      )
      break

    case 'hold': {
      // A long hold with a perfectly still cursor produces byte-identical
      // frames, which reads as the video having stalled. Drifting the pointer a
      // few pixels keeps it alive; unlike a slow Ken Burns push it adds no
      // zoompan rounding shimmer to text.
      const idle = step.ms > 1200 && page.__cursorAt && step.drift !== false
      if (!idle) { await sleep(step.ms); break }
      const { x, y } = page.__cursorAt
      const legs = Math.max(2, Math.round(step.ms / 900))
      for (let i = 0; i < legs; i++) {
        await glideTo(page, { x: x + Math.sin((i + 1) * 1.7) * 7, y: y + Math.cos((i + 1) * 2.3) * 5 },
          { steps: 10, duration: 260 })
        await sleep(Math.max(0, step.ms / legs - 260))
      }
      page.__cursorAt = { x, y }
      break
    }

    case 'moveTo': {
      const { x, y } = await centerOf(page, step)
      await glideTo(page, { x, y })
      await sleep(120)
      break
    }

    case 'click':
    case 'clickText': {
      const { x, y } = await centerOf(page, step)
      await glideTo(page, { x, y })
      await sleep(140)
      await page.mouse.click(x, y)
      await sleep(step.after ?? 260)
      break
    }

    case 'hoverEach': {
      // Motion without scrolling. Useful when scrolling would reveal content you
      // deliberately framed out, and it shows off hover affordances for free.
      const boxes = await page.$$eval(step.selector, (els) =>
        els.map((el) => {
          const r = el.getBoundingClientRect()
          return { x: r.x + r.width / 2, y: r.y + r.height / 2, visible: r.height > 0 && r.top >= 0 }
        }))
      for (const t of boxes.filter((b) => b.visible).slice(0, step.limit ?? 8)) {
        await glideTo(page, t, { steps: step.steps ?? 12, duration: step.glide ?? 240 })
        await sleep(step.dwell ?? 260)
      }
      break
    }

    case 'type': {
      // Resolve by selector only: here `text` is the payload to type, not a
      // locator, and findOne's text branch would go hunting for it in the page.
      const el = await findOne(page, { selector: step.selector })
      await el.click()
      await sleep(120)
      await page.keyboard.type(step.text, { delay: step.delay ?? 40 })
      break
    }

    case 'setValue': {
      // el.select() rather than triple-click or Cmd+A. Triple-click does not
      // reliably replace a long single-line value, and Cmd+A is not handled as
      // select-all in headless Chromium — both leave the caret mid-string, so
      // the new text is appended and you get a visibly mangled field.
      const el = await findOne(page, { selector: step.selector })
      await el.click()
      await el.evaluate((node) => node.select && node.select())
      await page.keyboard.type(step.value, { delay: step.delay ?? 10 })
      const got = await el.evaluate((node) => node.value)
      if (got !== step.value) {
        throw new Error(`value did not take on ${step.selector}: wanted ${step.value}, got ${got}`)
      }
      await sleep(150)
      break
    }

    case 'select': {
      const el = await findOne(page, { selector: step.selector })
      await el.select(step.value)
      await sleep(200)
      break
    }

    case 'press':
      await page.keyboard.press(step.key)
      break

    case 'scroll': {
      // Eased programmatic scroll; mouse-wheel lands in coarse jumps that read
      // as stuttery once the clip is zoomed.
      await page.$eval(step.selector, (el, distance, duration) =>
        new Promise((done) => {
          const start = el.scrollTop, t0 = performance.now()
          const e = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2)
          const tick = (now) => {
            const p = Math.min(1, (now - t0) / duration)
            el.scrollTop = start + distance * e(p)
            p < 1 ? requestAnimationFrame(tick) : done()
          }
          requestAnimationFrame(tick)
        }), step.distance, step.duration ?? 1400)
      break
    }

    case 'waitForBusy': {
      // For anything slow with a spinner: wait for the indicator to appear, then
      // to go away, and record the span so the encoder can compress it.
      const sel = step.selector
      const started = Date.now() / 1000
      await page.waitForSelector(sel, { timeout: step.appearTimeout ?? 12000 }).catch(() => {
        throw new Error(
          `no busy indicator (${sel}) appeared — the action probably never fired. ` +
            'A click that hits the wrong element fails exactly like this, so check ' +
            'the preceding step and scope it with `within`.',
        )
      })
      await page.waitForFunction((s) => !document.querySelector(s),
        { timeout: step.timeout ?? 90000, polling: 250 }, sel)
      ctx.spans.push({ start: started, end: Date.now() / 1000, target: step.compressTo ?? 1.8 })
      await sleep(step.after ?? 600)
      break
    }

    case 'http': {
      // Escape hatch for state the UI cannot reach (resetting fixtures, etc).
      const res = await fetch(step.url, {
        method: step.method || 'GET',
        headers: step.body ? { 'content-type': 'application/json' } : undefined,
        body: step.body ? JSON.stringify(step.body) : undefined,
      })
      if (step.expectStatus && res.status !== step.expectStatus) {
        throw new Error(`${step.method || 'GET'} ${step.url} returned ${res.status}, expected ${step.expectStatus}`)
      }
      break
    }

    case 'localStorage':
      // Set viewer preferences (panel widths, theme) before the app boots. This
      // is how to make a cramped panel readable without editing app code.
      await page.evaluate((entries) => {
        for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, String(v))
      }, step.entries)
      break

    case 'assertText': {
      const present = await page.evaluate((t) => document.body.innerText.includes(t), step.text)
      if (!present) throw new Error(`expected text on screen: ${JSON.stringify(step.text)}`)
      break
    }

    default:
      throw new Error(`unknown action: ${step.do}`)
  }
}

/* -------------------------------------------------------------------- beat */

const SETUP_ACTIONS = new Set(['goto', 'http', 'localStorage'])

async function recordBeat(browser, beat, plan, ws, keepFrames, ffmpeg, rcfg) {
  const cfg = plan.config
  const framesDir = join(ws, 'frames', beat.id)
  await rm(framesDir, { recursive: true, force: true })
  await ensureDir(framesDir)

  const page = await browser.newPage()
  await page.setViewport({
    width: cfg.viewport.width,
    height: cfg.viewport.height,
    deviceScaleFactor: rcfg.deviceScaleFactor,
  })
  await page.evaluateOnNewDocument(installCursor, cfg.accent || '#1B3A5C')
  if (cfg.localStorage) {
    await page.evaluateOnNewDocument((entries) => {
      for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, String(v))
    }, cfg.localStorage)
  }

  const ctx = { config: cfg, spans: [] }
  const errors = []
  page.on('pageerror', (e) => errors.push(String(e)))
  page.on('console', (m) => m.type() === 'error' && !/favicon/.test(m.text()) && errors.push(m.text()))

  // Drive to the start state before recording. Every leading setup action is
  // consumed, not just the first — a beat that resets fixtures and then
  // navigates would otherwise film the page load in the middle of the cut.
  let cut = 0
  while (cut < beat.actions.length && SETUP_ACTIONS.has(beat.actions[cut].do)) cut++
  for (const step of beat.actions.slice(0, cut)) await perform(page, step, ctx)

  const cast = new Screencast(page,
    cfg.viewport.width * rcfg.deviceScaleFactor,
    cfg.viewport.height * rcfg.deviceScaleFactor)
  await cast.start()
  for (const step of beat.actions.slice(cut)) await perform(page, step, ctx)
  const frames = await cast.stop()

  // Measure the zoom target while the page is still in its final state. roiAll
  // unions every match so a target can be described as "the endpoint rows"
  // rather than a hand-measured rect that any layout change invalidates. Boxes
  // are clamped to the viewport: an element can be thousands of pixels tall
  // while only a screenful is visible, and zooming to its full height would
  // frame mostly nothing.
  let roi = null
  if (beat.roi) {
    const box = await page.$$eval(beat.roi, (els, all) => {
      const clamp = (r) => ({
        left: Math.max(0, r.left), top: Math.max(0, r.top),
        right: Math.min(window.innerWidth, r.right), bottom: Math.min(window.innerHeight, r.bottom),
      })
      const rects = els.map((el) => clamp(el.getBoundingClientRect()))
        .map((r) => ({ x: r.left, y: r.top, width: r.right - r.left, height: r.bottom - r.top }))
        .filter((r) => r.width > 8 && r.height > 8)
      if (!rects.length) return null
      const use = all ? rects : [rects[0]]
      const x = Math.min(...use.map((r) => r.x)), y = Math.min(...use.map((r) => r.y))
      return {
        x, y,
        width: Math.max(...use.map((r) => r.x + r.width)) - x,
        height: Math.max(...use.map((r) => r.y + r.height)) - y,
      }
    }, beat.roiAll === true).catch(() => null)
    if (box) {
      roi = { ...box, pad: beat.roiPad ?? 24 }
      await writeFile(join(ws, 'roi', `${beat.id}.json`), JSON.stringify(roi, null, 2))
    }
  }

  const outPath = join(ws, 'clips', `${beat.id}.mp4`)
  const { kept, duration } = await encodeFrames({
    frames, framesDir, outPath, fps: rcfg.fps,
    spans: ctx.spans, endTs: cast.endTs, ffmpeg,
  })
  if (!keepFrames) await rm(framesDir, { recursive: true, force: true })
  await page.close()
  return { kept, duration, roi, errors, spans: ctx.spans }
}

/* -------------------------------------------------------------------- main */

async function main() {
  const plan = JSON.parse(await readFile(planPath, 'utf8'))
  const cfg = plan.config
  // fps and deviceScaleFactor are covered config keys (encode.*): resolved
  // once here (plan > user config > default) and threaded into recordBeat,
  // same precedence as every other consumer of resolveConfig. Everything
  // else on cfg (viewport, accent, appUrl, localStorage...) is capture-shape
  // tied to this plan, not a machine-wide preference, so it stays read
  // straight off plan.config.
  const rcfg = resolveConfig(plan)
  const ffmpeg = findFfmpeg()

  // Skip undefined appUrl: terminal and code strategies have no app to be up.
  for (const url of [cfg.appUrl, ...(cfg.healthChecks || [])].filter(Boolean)) {
    const ok = await fetch(url).then((r) => r.ok || r.status < 500).catch(() => false)
    if (!ok) {
      console.error(`error: ${url} is not responding.\n` +
        '       Start the app before recording; the harness never films a dead page.')
      process.exit(2)
    }
  }

  for (const d of ['clips', 'roi', 'frames']) await ensureDir(join(wsPath, d))

  let beats = plan.beats.filter((b) => (b.actions || []).length)
  if (args.beat) beats = plan.beats.filter((b) => b.id === args.beat)
  else if (!args['include-optional']) beats = beats.filter((b) => !b.optional)
  if (!beats.length) {
    console.error('error: no beats to record (card-only beats are produced by build.py)')
    process.exit(2)
  }

  const browser = await launchBrowser(plan.repo?.root, {
    args: ['--no-sandbox', '--force-color-profile=srgb', '--font-render-hinting=none', '--hide-scrollbars'],
  })

  console.log(`Recording ${beats.length} beat(s) at ${cfg.viewport.width}x${cfg.viewport.height}:\n`)
  const failures = []
  try {
    for (const beat of beats) {
      process.stdout.write(`  ${beat.id.padEnd(16)} `)
      try {
        const r = await recordBeat(browser, beat, plan, wsPath, !!args['keep-frames'], ffmpeg, rcfg)
        console.log(`${String(r.kept).padStart(4)} frames  ${r.duration.toFixed(2)}s  ` +
          (r.roi ? `roi ${Math.round(r.roi.width)}x${Math.round(r.roi.height)}` : 'full frame') +
          (r.spans.length ? `  ${r.spans.length} wait(s) compressed` : '') +
          (r.errors.length ? `  ! ${r.errors.length} console error(s)` : ''))
      } catch (e) {
        console.log(`FAILED — ${e.message.split('\n')[0]}`)
        failures.push({ id: beat.id, error: e.message })
      }
    }
  } finally {
    await browser.close()
  }

  if (failures.length) {
    console.log(`\n${failures.length} beat(s) failed:`)
    for (const f of failures) console.log(`  ${f.id}: ${f.error.split('\n')[0]}`)
    process.exit(1)
  }
  console.log(`\nClips in ${join(wsPath, 'clips')}`)
}

await main()
