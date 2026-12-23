// Screenshot routes with the locally installed Chrome: pnpm shot /feed [/trust ...]
// Output goes to web/shots/ (git-ignored). Console errors and foreign requests are reported.
import { mkdir } from 'node:fs/promises';
import { chromium } from '@playwright/test';

const base = process.env.SHOT_URL ?? 'http://localhost:5173';
const sizes = (process.env.SHOT_SIZE ?? '1920x1080,1366x768').split(',').map((s) => s.split('x').map(Number));
const out = process.env.SHOT_DIR ?? 'shots';
const routes = process.argv.slice(2).length ? process.argv.slice(2) : ['/'];

await mkdir(out, { recursive: true });
const browser = await chromium.launch({ channel: 'chrome' });
const page = await browser.newPage();
const problems = [];
page.on('console', (m) => (m.type() === 'error' || m.type() === 'warning') && problems.push(`${page.url()} ${m.type()}: ${m.text()}`));
page.on('pageerror', (e) => problems.push(`${page.url()} pageerror: ${e.message}`));
page.on('request', (r) => { if (/^https?:/.test(r.url()) && !r.url().startsWith(base)) problems.push(`foreign request: ${r.url()}`); });

for (const [width, height] of sizes) {
  await page.setViewportSize({ width, height });
  for (const route of routes) {
    await page.goto(base + route, { waitUntil: 'load' });
    await page.waitForTimeout(Number(process.env.SHOT_WAIT ?? 4500));
    const name = route === '/' ? 'overview' : route.replace(/^\//, '').replace(/[^\w-]+/g, '_');
    await page.screenshot({ path: `${out}/${name}-${width}.png`, fullPage: process.env.SHOT_FULL === '1' });
    console.log(`${out}/${name}-${width}.png`);
  }
}
await browser.close();
console.log(problems.length ? [...new Set(problems)].join('\n') : 'no console errors or foreign requests');
