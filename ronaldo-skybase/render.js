const { chromium } = require('playwright');
const fs = require('fs'), path = require('path'), { spawn } = require('child_process');
const DIR = __dirname;
const mime = { '.html':'text/html', '.js':'text/javascript', '.json':'application/json', '.woff2':'font/woff2' };
(async () => {
  const [mode, a, b] = process.argv.slice(2); // "stills t1,t2,..." or "video out.mp4 fps"
  const browser = await chromium.launch({ args: ['--use-gl=angle','--use-angle=swiftshader','--enable-unsafe-swiftshader','--ignore-gpu-blocklist'] });
  const page = await browser.newPage({ viewport: { width: 1080, height: 1920 } });
  page.on('console', m => console.log('[page]', m.text()));
  page.on('pageerror', e => console.log('[err]', e.message));
  await page.route('http://app/**', r => { const f = path.join(DIR, new URL(r.request().url()).pathname);
    if (!fs.existsSync(f)) return r.fulfill({ status: 404, body: '' });
    r.fulfill({ body: fs.readFileSync(f), contentType: mime[path.extname(f)] || 'application/octet-stream' }); });
  await page.goto('http://app/scene.html');
  await page.waitForFunction('window.ready === true', null, { timeout: 120000 });
  const total = await page.evaluate('window.TOTAL');
  if (mode === 'stills') {
    for (const t of a.split(',').map(Number)) {
      await page.evaluate(t => window.renderAt(t), t);
      await page.screenshot({ path: path.join(b, `still_${t.toFixed(2)}.jpg`), type: 'jpeg', quality: 80 });
    }
  } else {
    const fps = Number(b || 30), n = Math.ceil(total * fps);
    const ff = spawn('ffmpeg', ['-y','-v','error','-f','image2pipe','-framerate',String(fps),'-i','-','-i',path.join(DIR,'mix.wav'),
      '-c:v','libx264','-pix_fmt','yuv420p','-crf','19','-preset','medium','-c:a','aac','-b:a','192k','-shortest','-movflags','+faststart', a], { stdio: ['pipe','inherit','inherit'] });
    const t0 = Date.now();
    for (let i = 0; i < n; i++) {
      await page.evaluate(t => window.renderAt(t), i / fps);
      const buf = await page.screenshot({ type: 'jpeg', quality: 92 });
      if (!ff.stdin.write(buf)) await new Promise(r => ff.stdin.once('drain', r));
      if (i % 60 === 0) console.log(`frame ${i}/${n} ${((Date.now()-t0)/1000).toFixed(0)}s`);
    }
    ff.stdin.end(); await new Promise(r => ff.on('close', r));
  }
  await browser.close();
})();
