// Small helpers that every page shares.
import { SPONSOR } from './settings.js';

export const $ = (id) => document.getElementById(id);

/** Build an element. Text always goes in as text, never as HTML. */
export function h(tag, props = {}, ...kids) {
  const el = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null || v === false) continue;
    if (k.startsWith('on')) el.addEventListener(k.slice(2), v);
    else if (k === 'style') for (const [n, x] of Object.entries(v)) el.style.setProperty(n, x);
    else el.setAttribute(k, v === true ? '' : v);
  }
  el.append(...kids.flat().filter((x) => x != null && x !== false));
  return el;
}

export const looks = (pet) => `${pet.name}, a ${pet.species}, ${pet.facts.coat.toLowerCase()}`;
export const photo = (pet, extra = {}) => h('img', { src: `img/${pet.id}.webp`, width: 480, height: 600, alt: looks(pet), ...extra });
export const percent = (x) => `${Math.round(x * 100)}%`;
export const ringgit = (x) => `RM\u00a0${x.toLocaleString('en', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

export async function load(...files) {
  return Promise.all(files.map(async (f) => { const r = await fetch(f); if (!r.ok) throw new Error(`${f}: ${r.status}`); return r.json(); }));
}

/** What this browser remembers. In a private window nothing is kept, and the page still works. */
export const keep = {
  read(key) { try { return JSON.parse(localStorage.getItem(key)); } catch { return null; } },
  write(key, v) { try { localStorage.setItem(key, JSON.stringify(v)); return true; } catch { return false; } },
  drop(key) { try { localStorage.removeItem(key); } catch { /* nothing was kept */ } },
};

const TRIAL = 'two-tails.sponsor';
/** A sponsor typed in on the sponsor page, kept in this browser only. Anything odd is ignored. */
export function cleanTrial(x) {
  const name = typeof x?.name === 'string' ? x.name.trim().replace(/\s+/g, ' ').slice(0, 30) : '';
  return name && Number.isFinite(x.perGame) && x.perGame >= 0.05 && x.perGame <= 1 ? { name, perGame: Math.round(x.perGame * 100) / 100, trial: true } : null;
}
export const sponsor = () => cleanTrial(keep.read(TRIAL)) ?? SPONSOR;
export const trySponsor = (x) => keep.write(TRIAL, x);
export const stopTrial = () => keep.drop(TRIAL);

/** Asks the offline copy to save these days and their photos, and asks again when a newer copy takes over. With data saver on, only today. */
export function keepOffline(days) {
  const copy = navigator.serviceWorker, wanted = navigator.connection?.saveData ? days.slice(0, 1) : days;
  if (!copy) return;
  const ask = () => copy.controller?.postMessage({ days: wanted });
  ask(); copy.addEventListener('controllerchange', ask);
}

export function worker() {
  const local = /^(localhost|127\.)/.test(location.hostname);
  if ('serviceWorker' in navigator && (!local || new URLSearchParams(location.search).has('offline'))) navigator.serviceWorker.register('sw.js');
}
