#!/usr/bin/env node
/**
 * Stage: storyboard.
 *
 * Runs each beat's actions and captures a single still of the state it ends in,
 * then tiles them into one contact sheet at <workspace>/storyboard.png (plus the
 * individual frames in <workspace>/storyboard/).
 *
 * Why this earns its place at the approval checkpoint. A plan is a description;
 * a frame is the thing you are actually shipping. Reviewing JSON tells you the
 * beat will click Send and wait for a response. It does not tell you that the
 * response pane is showing placeholder gibberish, or that a row left over from a
 * previous run is sitting in the list, or that the panel you care about is 400px
 * wide and unreadable. Those are all cheap to fix before recording and expensive
 * to discover afterwards.
 *
 * It is much faster than a real capture — no screencast, no encoding, no waiting
 * out holds — so it is worth running after any plan edit.
 *
 * Usage: storyboard.mjs --plan demo.json --workspace <dir>
 */

import { readFile } from 'node:fs/promises'
import { join } from 'node:path'
import {
  ensureDir, findFfmpeg, findOne, installCursor, parseArgs, requireArgs,
  launchBrowser, resolveConfig, runProcess, sleep,
} from './lib.mjs'

const args = parseArgs(process.argv.slice(2))
const [planPath, wsPath] = requireArgs(args, ['plan', 'workspace'])

/** Replay a beat quickly: real actions, but holds collapsed and waits shortened. */
async function fastForward(page, beat, cfg) {
  for (const step of beat.actions || []) {
    switch (step.do) {
      case 'goto':
        await page.goto(step.url || cfg.appUrl, { waitUntil: 'networkidle2' })
        await sleep(300)
        break
      case 'hold':
        await sleep(Math.min(step.ms, 250))   // holds are for the viewer, not for us
        break
      case 'waitFor':
        await page.waitForSelector(step.selector, { timeout: step.timeout || 20000 })
        break
      case 'waitForText':
        await page.waitForFunction((t) => document.body.innerText.includes(t),
          { timeout: step.timeout || 20000, polling: 250 }, step.text)
        break
      case 'waitForBusy':
        await page.waitForSelector(step.selector, { timeout: step.appearTimeout ?? 12000 }).catch(() => {})
        await page.waitForFunction((s) => !document.querySelector(s),
          { timeout: step.timeout ?? 90000, polling: 250 }, step.selector)
        await sleep(400)
        break
      case 'click':
      case 'clickText': {
        const el = await findOne(page, step)
        await el.click()
        await sleep(step.after ?? 300)
        break
      }
      case 'moveTo':
      case 'hoverEach':
        break                                  // pure cursor motion, no state change
      case 'type': {
        const el = await findOne(page, { selector: step.selector })
        await el.click()
        await page.keyboard.type(step.text, { delay: 0 })   // instant, not performative
        break
      }
      case 'setValue': {
        const el = await findOne(page, { selector: step.selector })
        await el.click()
        await el.evaluate((n) => n.select && n.select())
        await page.keyboard.type(step.value, { delay: 0 })
        break
      }
      case 'select': {
        const el = await findOne(page, { selector: step.selector })
        await el.select(step.value)
        await sleep(150)
        break
      }
      case 'press':
        await page.keyboard.press(step.key)
        break
      case 'scroll':
        await page.$eval(step.selector, (el, d) => { el.scrollTop += d }, step.distance)
        await sleep(200)
        break
      case 'http':
        await fetch(step.url, {
          method: step.method || 'GET',
          headers: step.body ? { 'content-type': 'application/json' } : undefined,
          body: step.body ? JSON.stringify(step.body) : undefined,
        }).catch(() => {})
        break
      case 'localStorage':
        await page.evaluate((e) => {
          for (const [k, v] of Object.entries(e)) localStorage.setItem(k, String(v))
        }, step.entries)
        break
      case 'assertText':
        break
      default:
        break
    }
  }
}

async function main() {
  const plan = JSON.parse(await readFile(planPath, 'utf8'))
  const cfg = plan.config
  // deviceScaleFactor is a covered config key (plan > user config > default);
  // everything else on cfg here is capture-shape tied to this plan, not a
  // machine-wide preference, so it stays read straight off plan.config.
  const rcfg = resolveConfig(plan)
  const dir = await ensureDir(join(wsPath, 'storyboard'))
  const ffmpeg = findFfmpeg()

  // No appUrl means there is no app to be up: terminal and code strategies
  // film local surface pages whose gotos carry explicit file:// URLs.
  const reachable = !cfg.appUrl ||
    await fetch(cfg.appUrl).then((r) => r.ok || r.status < 500).catch(() => false)
  if (!reachable) {
    console.error(`error: ${cfg.appUrl} is not responding. Start the app first.`)
    process.exit(2)
  }

  const browser = await launchBrowser(plan.repo?.root, { args: ['--no-sandbox', '--hide-scrollbars'] })

  const shots = []
  console.log('Storyboarding:')
  for (const beat of plan.beats) {
    if (!(beat.actions || []).length) continue   // card-only beats have no page state
    const page = await browser.newPage()
    await page.setViewport({
      width: cfg.viewport.width, height: cfg.viewport.height,
      deviceScaleFactor: rcfg.deviceScaleFactor,
    })
    await page.evaluateOnNewDocument(installCursor, cfg.accent || '#1B3A5C')
    if (cfg.localStorage) {
      await page.evaluateOnNewDocument((entries) => {
        for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, String(v))
      }, cfg.localStorage)
    }

    const path = join(dir, `${beat.id}.png`)
    try {
      await fastForward(page, beat, cfg)
      await page.screenshot({ path })
      shots.push(path)
      console.log(`  \x1b[32m✓\x1b[0m ${beat.id}`)
    } catch (e) {
      console.log(`  \x1b[31m✗\x1b[0m ${beat.id} — ${e.message.split('\n')[0]}`)
    }
    await page.close()
  }
  await browser.close()

  if (!shots.length) {
    console.log('\nNo page beats to storyboard.')
    return
  }

  // Tile into one sheet. Reviewing a single image is the point — a folder of
  // stills invites skimming, one sheet invites comparison.
  const sheet = join(wsPath, 'storyboard.png')
  if (shots.length === 1) {
    await runProcess(ffmpeg, ['-y', '-loglevel', 'error', '-i', shots[0],
      '-vf', 'scale=1280:-1', sheet])
  } else {
    // concat-then-tile rather than xstack: xstack needs a complete rectangular
    // grid and errors out on any leftover cell, which is exactly what an
    // arbitrary beat count produces.
    const cols = shots.length <= 4 ? 2 : 3
    const rows = Math.ceil(shots.length / cols)
    await runProcess(ffmpeg, [
      '-y', '-loglevel', 'error',
      ...shots.flatMap((s) => ['-i', s]),
      '-filter_complex',
      shots.map((_, i) => `[${i}:v]scale=640:360:force_original_aspect_ratio=decrease,`
        + `pad=640:360:(ow-iw)/2:(oh-ih)/2:color=0x1A1917,setsar=1[t${i}]`).join(';')
        + ';' + shots.map((_, i) => `[t${i}]`).join('')
        + `concat=n=${shots.length}:v=1:a=0[seq];[seq]tile=${cols}x${rows}:color=0x1A1917[out]`,
      '-map', '[out]', '-frames:v', '1', sheet,
    ])
  }

  console.log(`\nContact sheet: ${sheet}`)
  console.log(`Individual frames: ${dir}`)
  console.log(`\n${shots.length} beat(s). Look for placeholder text, leftover rows from `
    + 'earlier runs, and anything too small to read.')
}

await main()
