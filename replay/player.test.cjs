// Only the reviewed player script runs. No generated HTML or recordings are read.
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const { JSDOM } = require('../dashboard/node_modules/jsdom');
const template = fs.readFileSync(path.join(__dirname, 'player.html'), 'utf8');

function openPage(report) {
  const { window } = new JSDOM(template, { runScripts: 'outside-only' });
  const $ = selector => window.document.querySelector(selector);
  $('#data').textContent = JSON.stringify(report);
  let media, frame;
  window.requestAnimationFrame = callback => { frame = callback; return 1; };
  window.cancelAnimationFrame = () => { frame = null; };
  window.Audio = class {
    constructor() { media = this; this.paused = true; }
    pause() { this.paused = true; this.onpause?.(); }
    async play() { this.paused = false; this.onplaying(); }
    advance(seconds) {
      this.currentTime += seconds * this.playbackRate;
      frame();
    }
    finish() { this.paused = this.ended = true; this.onended(); }
  };
  window.eval($('script:not([type])').textContent);
  return { window, $, media: () => media };
}

const turns = [
  { speaker:'caller', text:'Guten Tag', start:0, duration:1.5, audio:'UklGRg==', peaks:[5,9] },
  { speaker:'bot', text:'Hallo', start:1.5, duration:0 },
  { speaker:'caller', text:'Termin?', start:1.5, duration:1, audio:'UklGRg==', peaks:[3] },
  { speaker:'bot', text:'Gerne', start:2.5, duration:2, audio:'UklGRg==', peaks:[4] },
].map(t => ({ ...t, state:'received', timestamp_ms:t.start*1000 }));
const {window: player, $, media} = openPage({demo:true, turns, duration:4.5, status:'completed'});
for (const locale of ['en-US', 'de-DE']) {
  const page = openPage({locale, turns, duration:4.5, status:'completed'});
  assert.equal(page.$('#caption').lang, locale);
  assert.equal(page.$('.row span').lang, locale);
  assert.equal(page.$('.row small').lang, 'en');
  page.window.close();
}
// The file-like jsdom origin denies storage. Theme changes must still work.
$('#theme').click();
assert.equal($('#theme').getAttribute('aria-pressed'), 'true');
assert.ok(player.document.documentElement.classList.contains('dark'));
$('#theme').click();
assert.equal($('#theme').getAttribute('aria-pressed'), 'false');
assert.ok(!player.document.documentElement.classList.contains('dark'));
assert.equal($('#synthetic').hidden, false);
assert.equal($('#mode').textContent, 'Scripted Demo');
assert.match($('#status').textContent,/No evaluation performed/);
assert.match($('.row small').textContent,/Script/);
assert.equal($('.row:nth-child(2)').disabled,true);
assert.equal($('#caption').textContent, turns[0].text);
assert.equal($('output').getAttribute('aria-live'),'off');
$('.row').focus();
$('#list').scrollTop = 42;
$('.row').click();
const first = media();
assert.match(first.src,/^data:audio\/wav;base64,UklGR/);
assert.ok($('article:first-child.talking'));
const clockNode = $('output').firstChild;
first.advance(0.75);
assert.equal($('output').firstChild,clockNode);
assert.equal(Number($('input').value),0.75);
first.onwaiting();
assert.equal($('.talking'),null);
first.onplaying();
first.advance(0.5);
assert.equal($('output').textContent,'0:01 / 0:04');
first.finish();
assert.equal($('#caption').textContent, turns[2].text);
assert.equal(Number($('input').value),1.5);
media().finish();
assert.ok($('article:last-child.talking'));
assert.equal($('#caption').textContent, turns[3].text);
assert.equal($('#list').scrollTop,42);
assert.equal(player.document.activeElement,$('.row'));
first.onwaiting();
first.onended();
assert.ok($('article:last-child.talking'));
$('select').value = '1.5';
$('select').onchange();
media().advance(0.5);
assert.equal(Number($('input').value),3.25);
$('#play').click();
assert.ok(media().paused);
$('input').value = 1.75;
$('input').oninput();
assert.equal(media().currentTime,0.25);
assert.equal(media().playbackRate,1.5);
assert.ok(media().paused);
assert.equal($('#caption').textContent,turns[2].text);
$('.row:last-child').click();
media().finish();
assert.equal($('.talking'),null);
$('#restart').click();
assert.ok($('article:first-child.talking'));
player.close();

for (const status of ['completed', 'interrupted']) {
  const measured = openPage({synthetic:true, demo:false, status, duration:4.5,
    outcome:status === 'completed' ? 'failed' : null,
    turns:turns.map(t => ({...t, timestamp_ms:t.timestamp_ms + 1234}))});
  const get = measured.$;
  assert.equal(get('#mode').textContent, 'Measured Evaluation');
  assert.equal(get('#synthetic').textContent, 'Synthetic Conversation');
  assert.equal(get('#synthetic').hidden, false);
  assert.match(get('#status').textContent, status === 'completed'
    ? /Execution: completed.*Task: failed/ : /Execution: interrupted .*incomplete evaluation.*Task: unassessed/);
  assert.match(get('.row small').textContent, /Evaluation \+1\.234 s/);
  get('#play').click();
  measured.media().finish();
  assert.equal(get('#synthetic').hidden, false);
  measured.window.close();
}

const empty = openPage({turns:[], duration:0, status:'running'});
assert.equal(empty.$('#synthetic').hidden, true);
assert.equal(empty.$('#mode').textContent, 'Measured Evaluation');
assert.ok(empty.$('#play').disabled);
assert.match(empty.$('#status').textContent,/incomplete/);
empty.window.close();
console.log('Replay simulated timing, controls, focus, captions and empty state passed');

const integrated = openPage({bundle:true, turns, duration:4.5, status:'completed'});
let transitions = 0, pending;
integrated.window.setTimeout = (callback, ms) => {
  assert.equal(ms,800);
  pending = callback;
  return 1;
};
integrated.window.clearTimeout = () => { pending = undefined; };
integrated.window.addEventListener('show-results', () => transitions++);
integrated.$('#play').click();
integrated.media().finish();
integrated.media().finish();
assert.equal(transitions,0);
integrated.media().finish();
assert.equal(transitions,0);
assert.equal(integrated.$('#completion').textContent, 'Conversation completed');
integrated.$('#restart').click();
assert.equal(pending,undefined);
assert.equal(integrated.$('#completion').textContent,'');
integrated.$('.row:last-child').click();
integrated.media().finish();
pending();
assert.equal(transitions,1);
integrated.$('#restart').click();
integrated.$('#results').click();
assert.ok(integrated.media().paused);
assert.equal(transitions,2);
integrated.window.close();
