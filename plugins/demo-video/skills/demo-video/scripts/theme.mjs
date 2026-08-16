#!/usr/bin/env node
/**
 * Stage: derive the card design from the project being filmed.
 *
 * Writes <workspace>/theme.json and, with --write, merges it into the plan's
 * `cards.theme` and `config.fonts`.
 *
 * Why this exists. Title and closing cards are the only frames the video author
 * designs, and the temptation is to reuse a look that worked once. That is
 * exactly wrong: a card in someone else's palette reads as a template dropped on
 * top of the project rather than as part of it, and the mismatch is most obvious
 * at the cut between the card and the first real frame. The cards should look
 * like they were made by whoever made the app.
 *
 * Two sources, best first:
 *
 *   1. The running app. Computed styles are ground truth — they survive
 *      Tailwind, CSS-in-JS, design tokens, dark-mode logic and whatever else the
 *      project does, because they are what the browser actually painted.
 *   2. The repo, statically. A Tailwind config, `:root` custom properties, or an
 *      SCSS variables file. Used when the app is not running, and less reliable
 *      because a declared colour is not necessarily a used one.
 *
 * Accent detection deserves a note: the most useful accent is not the most
 * common colour (that is the background) nor the most saturated pixel (that is
 * usually an error state). It is the colour the app uses for its primary
 * interactive affordance, so this samples buttons and links specifically and
 * takes the most frequent saturated colour among them.
 *
 * Usage:
 *   theme.mjs --plan demo.json --workspace <dir> [--write]
 */

import { readFile, writeFile, readdir, stat } from 'node:fs/promises'
import { existsSync } from 'node:fs'
import { join, extname } from 'node:path'
import { ensureDir, parseArgs, requireArgs, launchBrowser } from './lib.mjs'

const args = parseArgs(process.argv.slice(2))
const [planPath, wsPath] = requireArgs(args, ['plan', 'workspace'])

// Deliberately neutral. This is a last resort when neither the app nor the repo
// tells us anything, and it should look like a default rather than like some
// other product's brand.
const NEUTRAL = {
  ground: '#FFFFFF', surface: '#FFFFFF', line: '#E4E4E7',
  ink: '#18181B', inkMuted: '#52525B', inkFaint: '#A1A1AA', accent: '#2563EB',
}

/* ------------------------------------------------------------- extraction */

/** Sample what the browser actually painted. */
async function fromRunningApp(appUrl, repoRoot) {
  const browser = await launchBrowser(repoRoot, { args: ['--no-sandbox', '--hide-scrollbars'] })
  try {
    const page = await browser.newPage()
    await page.setViewport({ width: 1600, height: 1000, deviceScaleFactor: 1 })
    await page.goto(appUrl, { waitUntil: 'networkidle2', timeout: 30000 })
    await page.evaluate(() => document.fonts.ready)

    return await page.evaluate(() => {
      const rgb = (s) => {
        const m = /rgba?\(([\d.]+)[,\s]+([\d.]+)[,\s]+([\d.]+)(?:[,\s/]+([\d.]+))?\)/.exec(s || '')
        if (!m) return null
        const a = m[4] === undefined ? 1 : parseFloat(m[4])
        if (a < 0.5) return null            // transparent overlays are not the palette
        return [+m[1], +m[2], +m[3]]
      }
      const hex = (c) => '#' + c.map((n) => Math.round(n).toString(16).padStart(2, '0')).join('').toUpperCase()
      const lum = (c) => (0.2126 * c[0] + 0.7152 * c[1] + 0.0722 * c[2]) / 255
      const sat = (c) => {
        const mx = Math.max(...c), mn = Math.min(...c)
        return mx === 0 ? 0 : (mx - mn) / mx
      }

      const body = getComputedStyle(document.body)
      const ground = rgb(body.backgroundColor) || [255, 255, 255]
      const ink = rgb(body.color) || [24, 24, 27]
      const dark = lum(ground) < 0.5

      // Surface: the background of the most common non-body panel.
      const panels = {}
      for (const el of Array.from(document.querySelectorAll('div,section,article,aside,main')).slice(0, 900)) {
        const r = el.getBoundingClientRect()
        if (r.width < 120 || r.height < 60) continue
        const c = rgb(getComputedStyle(el).backgroundColor)
        if (!c) continue
        if (Math.abs(lum(c) - lum(ground)) < 0.015) continue   // same as the page
        const k = c.join(',')
        panels[k] = (panels[k] || 0) + 1
      }
      const surface = Object.keys(panels).sort((a, b) => panels[b] - panels[a])[0]
        ?.split(',').map(Number) || ground

      // Accent: the colour of the primary interactive affordance. Sample the
      // things a user clicks, not the whole page.
      const tally = {}
      const interactive = document.querySelectorAll(
        'button, a, [role=button], input[type=submit], .btn, [class*=primary]')
      for (const el of Array.from(interactive).slice(0, 400)) {
        const cs = getComputedStyle(el)
        for (const value of [cs.backgroundColor, cs.color, cs.borderColor]) {
          const c = rgb(value)
          if (!c) continue
          if (sat(c) < 0.25) continue                       // greys are not accents
          if (Math.abs(lum(c) - lum(ground)) < 0.08) continue
          const k = c.join(',')
          tally[k] = (tally[k] || 0) + 1
        }
      }
      const accent = Object.keys(tally).sort((a, b) => tally[b] - tally[a])[0]
        ?.split(',').map(Number)

      // Borders: the most common visible border colour.
      const borders = {}
      for (const el of Array.from(document.querySelectorAll('div,section,header,li,input')).slice(0, 700)) {
        const cs = getComputedStyle(el)
        if (parseFloat(cs.borderTopWidth) < 0.5) continue
        const c = rgb(cs.borderTopColor)
        if (!c) continue
        const k = c.join(',')
        borders[k] = (borders[k] || 0) + 1
      }
      const line = Object.keys(borders).sort((a, b) => borders[b] - borders[a])[0]
        ?.split(',').map(Number)

      const mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t)

      // Fonts: what is actually rendering, in the roles the cards need.
      const familyOf = (sel) => {
        const el = document.querySelector(sel)
        if (!el) return null
        const f = getComputedStyle(el).fontFamily || ''
        const first = f.split(',')[0].trim().replace(/^["']|["']$/g, '')
        return first || null
      }
      const heading = familyOf('h1') || familyOf('h2') || familyOf('h3')
      const sans = getComputedStyle(document.body).fontFamily.split(',')[0].trim().replace(/^["']|["']$/g, '')
      const mono = familyOf('code') || familyOf('pre') || familyOf('[class*=mono]')

      return {
        source: 'running-app',
        dark,
        theme: {
          ground: hex(ground),
          surface: hex(surface),
          line: hex(line || mix(ground, ink, dark ? 0.18 : 0.12)),
          ink: hex(ink),
          inkMuted: hex(mix(ink, ground, 0.35)),
          inkFaint: hex(mix(ink, ground, 0.6)),
          accent: hex(accent || mix(ink, ground, 0.1)),
        },
        fonts: { display: heading, sans, mono },
        accentFound: !!accent,
      }
    })
  } finally {
    await browser.close()
  }
}

/** Fall back to what the repo declares. Less reliable: declared != used. */
async function fromRepo(root) {
  const found = { theme: {}, fonts: {}, source: 'repo-static', dark: false }
  const files = []

  async function walk(dir, depth = 0) {
    if (depth > 3) return
    let entries
    try { entries = await readdir(dir, { withFileTypes: true }) } catch { return }
    for (const e of entries) {
      if (e.name === 'node_modules' || e.name.startsWith('.')) continue
      const p = join(dir, e.name)
      if (e.isDirectory()) await walk(p, depth + 1)
      else if (/tailwind\.config\.(js|ts|cjs|mjs)$/.test(e.name) ||
               /^(globals?|index|app|main|variables|theme)\.(css|scss)$/.test(e.name)) {
        files.push(p)
      }
    }
  }
  await walk(root)

  for (const file of files.slice(0, 12)) {
    let text
    try { text = await readFile(file, 'utf8') } catch { continue }

    // CSS custom properties are the most portable signal.
    for (const [name, key] of [
      [/--(?:background|bg|ground|page)\b[^:]*:\s*([^;]+);/i, 'ground'],
      [/--(?:card|surface|panel)\b[^:]*:\s*([^;]+);/i, 'surface'],
      [/--(?:border|line|divider)\b[^:]*:\s*([^;]+);/i, 'line'],
      [/--(?:foreground|text|ink)\b[^:]*:\s*([^;]+);/i, 'ink'],
      [/--(?:primary|accent|brand)\b[^:]*:\s*([^;]+);/i, 'accent'],
    ]) {
      const m = name.exec(text)
      if (m && !found.theme[key]) {
        const v = m[1].trim()
        if (/^#[0-9a-f]{3,8}$/i.test(v)) found.theme[key] = v.toUpperCase()
      }
    }

    // Tailwind palettes are usually a flat object of hex values.
    const tw = /(?:accent|primary|brand)\s*:\s*(?:\{[^}]*DEFAULT\s*:\s*)?['"](#[0-9a-fA-F]{6})['"]/.exec(text)
    if (tw && !found.theme.accent) found.theme.accent = tw[1].toUpperCase()

    for (const [re, key] of [
      [/display\s*:\s*\[\s*['"]([^'"]+)['"]/, 'display'],
      [/sans\s*:\s*\[\s*['"]([^'"]+)['"]/, 'sans'],
      [/mono\s*:\s*\[\s*['"]([^'"]+)['"]/, 'mono'],
    ]) {
      const m = re.exec(text)
      if (m && !found.fonts[key]) found.fonts[key] = m[1].replace(/^["']|["']$/g, '')
    }
  }
  return found
}

/** Locate real font files so the cards can embed them. */
async function findFontFiles(root, families) {
  const wanted = families.filter(Boolean).map((f) => f.toLowerCase().replace(/\s+|variable/g, ''))
  if (!wanted.length) return []
  const hits = []

  async function walk(dir, depth = 0) {
    if (depth > 5 || hits.length > 40) return
    let entries
    try { entries = await readdir(dir, { withFileTypes: true }) } catch { return }
    for (const e of entries) {
      if (e.name === '.git') continue
      const p = join(dir, e.name)
      // node_modules is worth descending into only for font packages.
      if (e.isDirectory()) {
        if (e.name === 'node_modules') { await walk(p, depth + 3); continue }
        await walk(p, depth + 1)
      } else if (['.woff2', '.ttf', '.otf'].includes(extname(e.name))) {
        hits.push(p)
      }
    }
  }
  await walk(root)

  const faces = []
  for (const family of families.filter(Boolean)) {
    const key = family.toLowerCase().replace(/\s+|variable/g, '')
    // Prefer latin, normal-weight, variable files over the many subset variants.
    const candidates = hits
      .filter((h) => h.toLowerCase().replace(/[-_\s]/g, '').includes(key))
      .filter((h) => !/italic/i.test(h))
      .sort((a, b) => {
        const score = (p) => (/latin(?!-ext)/i.test(p) ? -2 : 0) + (/wght|variable|standard/i.test(p) ? -1 : 0)
        return score(a) - score(b)
      })
    if (candidates[0]) faces.push({ family, file: candidates[0] })
  }
  return faces
}

/* -------------------------------------------------------------------- main */

async function main() {
  const plan = JSON.parse(await readFile(planPath, 'utf8'))
  const root = plan.repo?.root
  const appUrl = plan.config?.appUrl
  await ensureDir(wsPath)

  let result = null
  if (appUrl) {
    const up = await fetch(appUrl).then((r) => r.ok || r.status < 500).catch(() => false)
    if (up) {
      console.log(`Sampling the running app at ${appUrl}`)
      try { result = await fromRunningApp(appUrl, root) } catch (e) {
        console.log(`  could not sample: ${e.message.split('\n')[0]}`)
      }
    } else {
      console.log(`App not reachable at ${appUrl}; reading the repo instead.`)
    }
  }

  if (!result && root && existsSync(root)) {
    result = await fromRepo(root)
  }
  if (!result) result = { source: 'neutral-default', theme: {}, fonts: {}, dark: false }

  const theme = { ...NEUTRAL, ...result.theme }
  const fonts = { ...result.fonts }
  const faces = root ? await findFontFiles(root, [fonts.display, fonts.sans, fonts.mono]) : []

  const out = { source: result.source, dark: !!result.dark, theme, fonts: { ...fonts, faces } }
  await writeFile(join(wsPath, 'theme.json'), JSON.stringify(out, null, 2))

  console.log(`\nSource: ${result.source}${result.dark ? ' (dark UI)' : ''}`)
  for (const [k, v] of Object.entries(theme)) console.log(`  ${k.padEnd(10)} ${v}`)
  console.log(`  fonts      ${[fonts.display, fonts.sans, fonts.mono].filter(Boolean).join(', ') || 'none detected'}`)
  if (faces.length) {
    console.log(`  files      ${faces.length} embeddable`)
    for (const f of faces) console.log(`             ${f.family}  ${f.file.replace(root, '.')}`)
  } else {
    console.log('  files      none found — cards will use system stacks')
  }
  if (result.accentFound === false) {
    console.log('\n  note: no clear accent colour found among buttons and links;')
    console.log('        the accent is derived from the text colour. Set cards.theme.accent by hand')
    console.log('        if the project has a brand colour you know of.')
  }

  if (args.write) {
    plan.cards = plan.cards || {}
    plan.cards.theme = theme
    plan.config = plan.config || {}
    plan.config.fonts = { ...(plan.config.fonts || {}), ...fonts, faces }
    await writeFile(planPath, JSON.stringify(plan, null, 2) + '\n')
    console.log(`\nMerged into ${planPath}`)
  } else {
    console.log('\nRe-run with --write to merge this into the plan.')
  }
}

await main()
