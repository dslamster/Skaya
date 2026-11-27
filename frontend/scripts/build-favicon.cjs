// Render the repository SVG; no generated artwork or external image service.
const {chromium} = require('playwright-core');
const fs = require('fs');
const path = require('path');
(async () => {
  const directory = path.resolve(__dirname, '../public');
  const svg = fs.readFileSync(path.join(directory, 'favicon.svg'), 'utf8');
  const browser = await chromium.launch({headless: true, executablePath: process.env.CHROME_PATH});
  try {
    const page = await browser.newPage();
    const icons = [];
    for (const size of [16, 32, 48, 180]) {
      await page.setViewportSize({width: size, height: size});
      await page.setContent(`<style>html,body{margin:0;background:transparent}svg{display:block;width:${size}px;height:${size}px}</style>${svg}`);
      const png = await page.screenshot({omitBackground: true});
      if (png.readUInt32BE(16) !== size || png.readUInt32BE(20) !== size) throw new Error('Incorrect icon dimensions');
      if (size === 180) fs.writeFileSync(path.join(directory, 'apple-touch-icon.png'), png);
      else {
        icons.push({size, png});
        if (size === 32) fs.writeFileSync(path.join(directory, 'favicon-32.png'), png);
      }
    }
    const header = Buffer.alloc(6 + icons.length * 16);
    header.writeUInt16LE(1, 2); header.writeUInt16LE(icons.length, 4);
    let offset = header.length;
    icons.forEach(({size, png}, index) => {
      const start = 6 + index * 16;
      header[start] = size; header[start + 1] = size;
      header.writeUInt16LE(1, start + 4); header.writeUInt16LE(32, start + 6);
      header.writeUInt32LE(png.length, start + 8); header.writeUInt32LE(offset, start + 12);
      offset += png.length;
    });
    fs.writeFileSync(path.join(directory, 'favicon.ico'), Buffer.concat([header, ...icons.map(icon => icon.png)]));
    console.log('PASS: SVG rendered to ICO 16/32/48, PNG 32 and Apple icon 180');
  } finally {await browser.close();}
})().catch(error => {console.error(error.message); process.exitCode = 1;});
