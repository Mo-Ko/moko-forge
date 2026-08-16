/**
 * Share the cache Chrome builds already live in, rather than downloading a
 * second copy per install. The skill also falls back to any cached build at
 * launch, so a version mismatch degrades to "a slightly different Chrome"
 * instead of "could not find Chrome" halfway through a capture run.
 */
const { join } = require('node:path')
module.exports = { cacheDirectory: join(require('node:os').homedir(), '.cache', 'puppeteer') }
