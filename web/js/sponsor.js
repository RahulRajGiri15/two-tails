import { SHELTER } from './settings.js';
import { $, cleanTrial, ringgit, sponsor, stopTrial, trySponsor, worker } from './ui.js';

const form = $('form'), now = sponsor();
if (now.trial) { $('name').value = now.name; $('per').value = now.perGame.toFixed(2); $('stop').hidden = false; }

const typed = () => ({ name: $('name').value, perGame: $('per').valueAsNumber });

function show() {
  const day = cleanTrial({ ...typed(), name: $('name').value.trim() || $('name').placeholder }), most = $('most').valueAsNumber;
  if (!day || !$('most').checkValidity()) { $('sum').textContent = 'A game can cost RM 0.05 to RM 1, and a day RM 10 to RM 10,000, in whole ringgit.'; return; }
  $('line').textContent = `${day.name} pays ${ringgit(day.perGame)} to ${SHELTER} for your game.`;
  $('sum').textContent = `That pays for up to ${Math.floor(most / day.perGame + 1e-9).toLocaleString('en')} finished games. If fewer people play, you pay less.`;
}

form.addEventListener('input', show);
form.addEventListener('submit', (e) => {
  e.preventDefault();
  const day = cleanTrial(typed());
  if (!day) { $('name').focus(); return; }
  if (trySponsor({ name: day.name, perGame: day.perGame })) location.href = './';
  else $('sum').textContent = 'This browser does not allow saving, so the game cannot show your name.';
});
$('stop').addEventListener('click', () => { stopTrial(); $('stop').hidden = true; $('name').value = ''; show(); $('name').focus(); });
show();
worker();
