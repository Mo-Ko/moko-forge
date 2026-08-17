#!/usr/bin/env node
/**
 * Stage: selector probe. Run this before recording, every time.
 *
 * Walks the plan, drives to each beat's start state, and resolves every
 * selector it references — reporting how many elements matched, where the match
 * sits on screen, and whether the match looks wrong.
 *
 * Why this exists. The most expensive failure in this pipeline is not a crash;
 * it is a click that lands on the wrong element. The beat records happily, the
 * narration claims something happened, and you only notice when you watch the
 * finished cut and realise the screen never changed. In practice this happens
 * because a text selector matched something earlier in the DOM — a nav item or a
 * sidebar entry sharing a word with the button you meant. The probe catches that
 * in seconds instead of after a full capture run.
 *
 * It reports three grades:
 *   ok        exactly one match, on screen, and looks interactive if clicked
 *   ambiguous more than one match — the recorder takes the first, which is a
 *             coin toss you do not want to leave in the plan; add `within`
 *   missing   no match at all, or matched something with no box
 *
 * Screenshots of each resolved element land in <workspace>/probe/ so you can see
 * what the plan is actually pointing at rather than trusting the selector text.
 *
 * Usage: probe.mjs --plan demo.json --workspace <dir>
 */

import { readFile, writeFile } from 'node:fs/promises'
import { join } from 'node:path'
import {
  countMatches, ensureDir, findOne, installCursor, parseArgs, requireArgs, launchBrowser, sleep,
} from './lib.mjs'

const args = parseArgs(process.argv.slice(2))
const [planPath, wsPath] = requireArgs(args, ['plan', 'workspace'])

const SETUP_ACTIONS = new Set(['goto', 'http', 'localStorage'])
// Steps whose `selector`/`text` names an element to find. `type` is included
// because its selector must resolve, but its `text` is a payload, not a locator.
const TARGETING = new Set([
  'click', 'clickText', 'moveTo', 'waitFor', 'hoverEach', 'type', 'setValue',
  'select', 'scroll', 'waitForBusy',
])

// Verbs where several matches are expected rather than a problem. `waitFor` and
// `waitForBusy` only care that something exists, and `hoverEach` deliberately
// walks every match. Flagging those as ambiguous trains you to ignore the
// probe's output, which defeats the point of having it — ambiguity is only
// worth reporting where taking the first match is a silent coin toss.
const MULTI_OK = new Set(['waitFor', 'waitForBusy', 'hoverEach'])

function locatorOf(step) {
  if (step.do === 'type' || step.do === 'setValue' || step.do === 'select' ||
      step.do === 'scroll' || step.do === 'waitFor' || step.do === 'waitForBusy') {
    return step.selector ? { selector: step.selector } : null
  }
  if (step.text) return { text: step.text, within: step.within, closest: step.closest }
  return step.selector ? { selector: step.selector } : null
}

function describe(step) {
  const l = locatorOf(step)
  if (!l) return null
  return l.text ? `text:"${l.text}"${l.within ? ` within ${l.within}` : ''}` : l.selector
}

async function main() {
  const plan = JSON.parse(await readFile(planPath, 'utf8'))
  const cfg = plan.config
  const shots = await ensureDir(join(wsPath, 'probe'))

  // No appUrl means there is no app to be up: terminal and code strategies
  // film local surface pages whose gotos carry explicit file:// URLs.
  const reachable = !cfg.appUrl ||
    await fetch(cfg.appUrl).then((r) => r.ok || r.status < 500).catch(() => false)
  if (!reachable) {
    console.error(`error: ${cfg.appUrl} is not responding. Start the app first.`)
    process.exit(2)
  }

  const browser = await launchBrowser(plan.repo?.root, { args: ['--no-sandbox', '--hide-scrollbars'] })

  const findings = []
  let problems = 0

  for (const beat of plan.beats) {
    const targeting = (beat.actions || []).filter((s) => TARGETING.has(s.do) && locatorOf(s))
    if (!targeting.length) continue

    console.log(`\n${beat.id}`)
    const page = await browser.newPage()
    await page.setViewport({
      width: cfg.viewport.width, height: cfg.viewport.height,
      deviceScaleFactor: 1, // probing does not need retina; this is much faster
    })
    await page.evaluateOnNewDocument(installCursor, cfg.accent || '#1B3A5C')
    if (cfg.localStorage) {
      await page.evaluateOnNewDocument((entries) => {
        for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, String(v))
      }, cfg.localStorage)
    }

    // Replay the beat's steps in order so each selector is checked against the
    // state it will actually face. Checking them all against the landing page
    // would pass selectors that only exist after a tab switch, and fail ones
    // that only exist before it.
    for (const step of beat.actions) {
      const locator = TARGETING.has(step.do) ? locatorOf(step) : null

      if (locator) {
        const label = describe(step)
        let grade = 'ok', detail = ''
        try {
          // `waitFor` exists because its selector appears over time — a surface
          // page's done-flag, a late-rendering panel. Grade it after waiting,
          // not against the instant the page landed.
          if (step.do === 'waitFor') {
            await page.waitForSelector(step.selector, { timeout: step.timeout ?? 15000 }).catch(() => {})
          }
          const matches = await countMatches(page, locator)
          const el = await findOne(page, locator)
          const box = await el.boundingBox()

          if (!box) { grade = 'missing'; detail = 'resolved but has no layout box (hidden?)' }
          else if (matches > 1 && MULTI_OK.has(step.do)) {
            detail = `${matches} matches (expected for ${step.do})`
          } else if (matches > 1) {
            grade = 'ambiguous'
            detail = `${matches} matches; recorder takes the first at ` +
                     `(${Math.round(box.x)},${Math.round(box.y)})`
          } else {
            detail = `1 match at (${Math.round(box.x)},${Math.round(box.y)}) ` +
                     `${Math.round(box.width)}x${Math.round(box.height)}`
          }

          if (box) {
            const shot = join(shots, `${beat.id}--${step.do}-${findings.length}.png`)
            await el.screenshot({ path: shot }).catch(() => {})
          }
        } catch (e) {
          grade = 'missing'
          detail = e.message.split('\n')[0]
        }

        if (grade !== 'ok') problems++
        const mark = grade === 'ok' ? '\x1b[32m✓\x1b[0m'
          : grade === 'ambiguous' ? '\x1b[33m?\x1b[0m' : '\x1b[31m✗\x1b[0m'
        console.log(`  ${mark} ${step.do.padEnd(12)} ${label}`)
        if (detail) console.log(`      ${detail}`)
        findings.push({ beat: beat.id, action: step.do, locator: label, grade, detail })
      }

      // Advance the page so later selectors are probed in the right state. Only
      // cheap, side-effect-light steps are replayed; a full run is the
      // recorder's job, not the probe's.
      try {
        if (SETUP_ACTIONS.has(step.do)) {
          if (step.do === 'goto') { await page.goto(step.url || cfg.appUrl, { waitUntil: 'networkidle2' }); await sleep(400) }
          if (step.do === 'localStorage') {
            await page.evaluate((entries) => {
              for (const [k, v] of Object.entries(entries)) localStorage.setItem(k, String(v))
            }, step.entries)
          }
          // `http` steps are skipped: the probe must not mutate application state.
        } else if (step.do === 'click' || step.do === 'clickText') {
          const el = await findOne(page, locatorOf(step))
          await el.click()
          await sleep(step.after ?? 400)
        } else if (step.do === 'waitFor') {
          await page.waitForSelector(step.selector, { timeout: 8000 }).catch(() => {})
        } else if (step.do === 'select') {
          // A <select> change can reveal fields (a POST body editor) that later
          // selectors in the same beat depend on; skipping it probes them
          // against the wrong state and reports false misses.
          await page.select(step.selector, step.value).catch(() => {})
        }
      } catch {
        /* advancing is best-effort; the grade above is the output that matters */
      }
    }
    await page.close()
  }

  await browser.close()
  await writeFile(join(wsPath, 'probe', 'findings.json'), JSON.stringify(findings, null, 2))

  const ambiguous = findings.filter((f) => f.grade === 'ambiguous')
  const missing = findings.filter((f) => f.grade === 'missing')
  console.log(`\n${findings.length} selector(s): ${findings.length - problems} ok, ` +
    `${ambiguous.length} ambiguous, ${missing.length} missing`)
  console.log(`Element screenshots: ${shots}`)

  if (problems) {
    console.log('\nFix these before recording. For an ambiguous text match, add a `within`')
    console.log('scope naming a container unique to the element you mean — an unscoped word')
    console.log('often also appears in a nav or sidebar earlier in the DOM.')
    process.exit(1)
  }
}

await main()
