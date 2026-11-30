const fs = require('node:fs');
const path = require('node:path');
const { execFileSync } = require('node:child_process');
const { performance } = require('node:perf_hooks');
const { Resvg } = require('@resvg/resvg-js');
const dir = __dirname;
const root = path.resolve(dir, '../../..');
const payloadStart = performance.now();
const payload = JSON.parse(execFileSync('python', ['-X', 'utf8', path.join(dir, 'payload.py')], { cwd: root, encoding: 'utf8' }));
const payloadFixtureMs = performance.now() - payloadStart;
const { card, pose } = payload;
if (card.voice?.id !== 'BOP-021' || card.voice.asset !== 'tablet-focused' || pose !== 'tablet-focused') {
  throw new Error('Unexpected H1 voice/pose');
}
const artPath = path.join(root, 'app/bot/visual_assets/bop', pose + '.png');
const art = fs.readFileSync(artPath).toString('base64');
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'}[c]));
const svgText = (x, y, value, size, weight=500, color='#1b1b20', family='Onest', extra='') => `<text x="${x}" y="${y}" font-family="${family}" font-size="${size}" font-weight="${weight}" fill="${color}" ${extra}>${esc(value)}</text>`;
const multiline = (x,y,s,size=34) => {
  const words=s.split(/\s+/); const lines=[]; let current='';
  for(const word of words){ const next=current ? `${current} ${word}` : word; if(next.length>19 && current){lines.push(current);current=word;}else current=next; }
  if(current) lines.push(current);
  return lines.slice(0,2).map((line,i)=>svgText(x,y+i*(size+9),line,size,500,'#1b1b20','Onest','text-anchor="middle"')).join('');
};
function buildSvg(){
  const d=card.breakdown, voice=card.voice, entry=card.sections[0].entries[0];
  const solved=d.independent+d.assisted;
  const total=solved+d.unsolved+d.skipped;
  const statusColors=[...Array(d.independent).fill('#ff6d13'),...Array(d.assisted).fill('#ffb978'),...Array(d.unsolved).fill('#514f5c'),...Array(d.skipped).fill('url(#skip)')];
  const marks=statusColors.map((c,i)=>`<rect x="${60+i*214}" y="731" width="204" height="28" rx="4" fill="${c}"/>`).join('');
  const distribution = [
    ['Самостоятельно', d.independent, '#ff6d13'],
    ['Другие верные', d.assisted, '#ffb978'],
    ['Не решено', d.unsolved, '#514f5c'],
    ['Пропущено', d.skipped, 'url(#skip)'],
  ];
  const cols=distribution.map(([label,count,color],i)=>{const x=60+i*278;return `<rect x="${x}" y="808" width="15" height="15" rx="3" fill="${color}"/>${svgText(x+25,824,`${count}  ${label}`,25,500,'#56555f')}`;}).join('');
  const [titleA, titleB] = card.title.split(/\s+/, 2);
  return `<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" width="1200" height="1200" viewBox="0 0 1200 1200">
  <defs><pattern id="skip" width="12" height="12" patternTransform="rotate(40)" patternUnits="userSpaceOnUse"><rect width="12" height="12" fill="#edecef"/><rect width="5" height="12" fill="#c8c6ce"/></pattern></defs>
  <rect x="2" y="2" width="1196" height="1196" rx="48" fill="#fffefa" stroke="#d7d6da" stroke-width="3"/>
  ${svgText(60,102,'bop Math',46,700,'#9f3600','Onest','font-style="italic"')}
  <path d="M300 88H1140" stroke="#d7d6da" stroke-width="2"/><path d="M1110 88H1140" stroke="#ff6d13" stroke-width="8"/>
  ${svgText(60,202,titleA,88,650,'#1b1b20','Oswald')}
  ${svgText(60,284,titleB,88,650,'#1b1b20','Oswald')}
  ${svgText(60,337,card.subtitle,37,500,'#56555f')}
  <rect x="770" y="118" width="365" height="100" rx="24" fill="#fffefa" stroke="#a2a0a9" stroke-width="3"/>
  ${multiline(952,163,voice.text,31)}<path d="M992 216l22 18-3-24" fill="#fffefa" stroke="#a2a0a9" stroke-width="3" stroke-linejoin="round"/>
  <image x="840" y="228" width="285" height="244" preserveAspectRatio="xMidYMax meet" href="data:image/png;base64,${art}"/>
  <path d="M60 478H1140" stroke="#d7d6da" stroke-width="2"/>
  ${svgText(60,535,'РЕЗУЛЬТАТ',26,700,'#56555f','Oswald')}
  ${svgText(60,640,`${solved} из ${total}`,94,650,'#1b1b20','Oswald')}
  ${svgText(62,680,'решено верно',32,500,'#56555f')}
  ${svgText(520,535,'САМОСТОЯТЕЛЬНО',26,700,'#56555f','Oswald')}
  ${svgText(520,640,`${d.independent} из ${total}`,78,650,'#1b1b20','Oswald')}
  ${svgText(522,680,'без подсказки',32,500,'#56555f')}
  ${marks}${cols}
  <path d="M60 885H1140" stroke="#d7d6da" stroke-width="2"/>
  ${svgText(60,935,'ПОВТОРИТЬ',27,700,'#56555f','Oswald')}
  <rect x="60" y="958" width="1080" height="144" rx="18" fill="#fff1e0"/>
  <path d="M94 1014h46m-19-20 20 20-20 20" fill="none" stroke="#9f3600" stroke-width="7" stroke-linecap="round" stroke-linejoin="round"/>
  ${svgText(166,1010,entry.label,38,700,'#1b1b20','Onest')}
  ${svgText(60,1150,card.note,28,500,'#56555f')}
  ${svgText(60,1180,card.result_scope,21,500,'#56555f')}
  </svg>`;
}
const options={fitTo:{mode:'original'},font:{fontFiles:[path.join(dir,'fonts/Oswald-650.ttf'),path.join(dir,'fonts/Onest-500.ttf'),path.join(dir,'fonts/Onest-700.ttf')],loadSystemFonts:false,defaultFontFamily:'Onest'}};
const voice=card.voice;
const median=a=>{const s=[...a].sort((x,y)=>x-y);return (s[(s.length>>1)-1]+s[s.length>>1])/2;};
function renderOnce(){const svg=buildSvg();return new Resvg(svg,options).render().asPng();}
let output;
for(let i=0;i<5;i++)output=renderOnce();
const samples=[];
for(let i=0;i<40;i++){const t=performance.now();output=renderOnce();samples.push(performance.now()-t);}
samples.sort((a,b)=>a-b);
const out=path.join(root,'reports/bop-v3-html/alternative-hard-resvg.png');
fs.writeFileSync(out,output);
const dirBytes=d=>fs.readdirSync(d,{withFileTypes:true}).reduce((n,e)=>{const p=path.join(d,e.name);return n+(e.isDirectory()?dirBytes(p):fs.statSync(p).size);},0);
const dependencyBytes=dirBytes(path.join(dir,'node_modules'));
const fontBytes = dirBytes(path.join(dir, 'fonts'));
const report = {
  dimensions: [1200, 1200],
  pngBytes: output.length,
  payloadFixtureExtractionMs: +payloadFixtureMs.toFixed(2),
  svgAssemblyAndRaster: {
    warmups: 5, samples: 40, medianMs: +median(samples).toFixed(2),
    p95Ms: +samples[Math.floor(samples.length * .95) - 1].toFixed(2),
  },
  dependencyBytes,
  staticFontBytes: fontBytes,
  poseAssetBytes: fs.statSync(artPath).size,
  renderer: 'resvg-js 2.6.2',
  fontFiles: ['Oswald-650.ttf', 'Onest-500.ttf', 'Onest-700.ttf'],
  selected: { id: voice.id, text: voice.text, asset: voice.asset, pose },
};
fs.writeFileSync(path.join(root, 'reports/bop-v3-html/alternative-resvg.json'),
                 JSON.stringify(report, null, 2) + '\n');
console.log(report);
