import asyncio
import base64
import hashlib
import io
import json
import os
import re
import secrets
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from urllib.parse import unquote

import docx
import edge_tts
import py3langid
import pypdf
import requests
import streamlit as st
from PIL import Image, ImageOps

BOT_ADI = "YZO 205 Sohbet Botu"
ACILIS = "Gece"  # "Gündüz" ya da "Gece"
KARSILAMA = "Bugün ne konuşalım?"
API = "http://gemma:8080/v1/chat/completions"
VERI = "/veri"  # sohbetler burada durur, bot yeniden kurulsa da silinmez

KURAL = (
    "Her zaman kullanıcının en son mesajının dilinde cevap ver, "
    "önceki mesajların dili önemli değil. "
    "Sadece sorulanı bir iki kısa cümleyle cevapla, istenmeden ek bilgi verme. "
    "Ayrıntı istenirse uzun anlat."
)

# ---------- Ses ayarları ----------
# Dil: (ülke, kadın sesi, erkek sesi). Listede olmayan dilde o dilin ilk uygun sesi seçilir.
SESLER = {
    "tr": ("tr-TR", "Emel", "Ahmet"), "en": ("en-US", "Aria", "Guy"), "de": ("de-DE", "Katja", "Conrad"),
    "fr": ("fr-FR", "Denise", "Henri"), "es": ("es-ES", "Elvira", "Alvaro"), "it": ("it-IT", "Elsa", "Diego"),
    "pt": ("pt-BR", "Francisca", "Antonio"), "nl": ("nl-NL", "Colette", "Maarten"), "ja": ("ja-JP", "Nanami", "Keita"),
    "ko": ("ko-KR", "SunHi", "InJoon"), "zh": ("zh-CN", "Xiaoxiao", "Yunxi"), "ru": ("ru-RU", "Svetlana", "Dmitry"),
    "ar": ("ar-EG", "Salma", "Shakir"), "az": ("az-AZ", "Banu", "Babek"), "el": ("el-GR", "Athina", "Nestoras"),
    "fa": ("fa-IR", "Dilara", "Farid"), "hi": ("hi-IN", "Swara", "Madhur"), "pl": ("pl-PL", "Zofia", "Marek"),
    "uk": ("uk-UA", "Polina", "Ostap"), "sv": ("sv-SE", "Sofie", "Mattias"),
    "da": ("da-DK", "", ""), "no": ("nb-NO", "", ""), "fi": ("fi-FI", "", ""), "cs": ("cs-CZ", "", ""),
    "ro": ("ro-RO", "", ""), "hu": ("hu-HU", "", ""), "bg": ("bg-BG", "", ""), "he": ("he-IL", "", ""),
    "id": ("id-ID", "", ""), "vi": ("vi-VN", "", ""), "th": ("th-TH", "", ""), "ur": ("ur-PK", "", ""),
}
MIK_DILLERI = {"TR": "tr-TR", "EN": "en-US", "DE": "de-DE", "JA": "ja-JP"}
SES_MODLARI = {"Sakin": (-14, -5), "Normal": (0, 0), "Enerjik": (12, 14)}  # hız (%), ses inceliği (Hz)

RESIMLER = ["png", "jpg", "jpeg", "webp"]
BELGELER = ["pdf", "docx", "txt"]
BELGE_SINIRI = 8000  # harf; uzun belgenin sadece başı okunur
DOSYA_SINIRI = 10  # MB

KELIME_HIZI = 25  # saniyede yazılan kelime
DUSUNME_SURESI = 20  # saniye; bu süre dolana kadar cevap birikir, sonra hızlıca yazılır

TEMALAR = {
    "Gece": {
        "yazi": "#eef4ff", "yan": "rgba(4,10,38,.5)", "cizgi": "rgba(130,170,255,.2)", "kutu": "rgba(28,58,128,.88)",
        "mesaj": "#2a5bb8", "bot": "rgba(84,126,210,.27)", "secili": "rgba(70,120,220,.36)",
        "vurgu": "#ffe6a3", "ok": "#081240", "dalga": "#8fbcff", "gok": "#050b2b",
    },
    "Gündüz": {
        "yazi": "#17304f", "yan": "rgba(255,255,255,.5)", "cizgi": "rgba(70,140,190,.28)", "kutu": "rgba(255,255,255,.92)",
        "mesaj": "#fff1c9", "bot": "rgba(255,255,255,.8)", "secili": "rgba(255,255,255,.75)",
        "vurgu": "#ffc93c", "ok": "#17304f", "dalga": "#3b8dc0", "gok": "#86c6f0",
    },
}

SEKME_SIMGESI = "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"
RESIM = r'''// Sayfanın arkasındaki resim: gökyüzü, bulutlar, yıldızlar ve deniz tek fırçayla çizilir.
// p: 0 gündüz, 1 gece. Aradaki değerler gün batımıdır.
const RESIM = (() => {
  const TAU = Math.PI * 2;
  let tohum = 7;
  const rast = (a = 0, b = 1) => { tohum = (tohum * 16807) % 2147483647; return a + (b - a) * tohum / 2147483647; };
  const sinir = x => Math.max(0, Math.min(1, x)), yum = x => { x = sinir(x); return x * x * (3 - 2 * x); };
  const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const kar = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
  const yaz = (c, a = 1) => `rgba(${c.map(v => Math.round(v)).join(',')},${a})`;
  // gündüz, ikindi, gün batımı, alacakaranlık, gece
  const RENK = {
    ust:   ['#86C6F0', '#A7A8DE', '#CF8198', '#3A3280', '#050B2B'],
    orta:  ['#BBE1F8', '#DFC8E2', '#F2A58E', '#755299', '#0C2160'],
    ufuk:  ['#F3FAFD', '#FFE8D3', '#FFD79F', '#D88BA6', '#2F57AC'],
    uzak:  ['#B5E0EE', '#CDC3E2', '#F3AE9C', '#9569AB', '#2F57A8'],
    deniz: ['#5DB4D8', '#8E95D0', '#B5709A', '#5C4494', '#143A85'],
    yakin: ['#2583B4', '#5265AE', '#6F4788', '#30256A', '#06123F'],
    isik:  ['#FFFFFF', '#FFF6EA', '#FFE7BF', '#F3C6DA', '#A8CBFF'],
  };
  for (const k in RENK) RENK[k] = RENK[k].map(hex);
  // Bulut: gürültüden doğar, ışığı sol üstten alır
  const kare = new Float32Array(4096).map(() => rast());
  const gur = (x, y) => {
    const a = Math.floor(x), b = Math.floor(y), u = x - a, v = y - b, f = u * u * (3 - 2 * u), h = v * v * (3 - 2 * v), n = (i, j) => kare[((i & 63) + (j & 63) * 64)];
    return (n(a, b) * (1 - f) + n(a + 1, b) * f) * (1 - h) + (n(a, b + 1) * (1 - f) + n(a + 1, b + 1) * f) * h;
  };
  const kabarik = (x, y) => { let t = 0, a = .5, s = 0; for (let i = 0; i < 5; i++) { t += a * (1 - Math.abs(2 * gur(x, y) - 1)); s += a; a *= .46; x = x * 2.03 + 11.3; y = y * 2.03 + 5.7; } return t / s; };
  const bulutYap = (en, tepe, ek) => {
    const c = document.createElement('canvas'), b = c.getContext('2d'), boy = Math.round(en * .5); c.width = en; c.height = boy;
    const veri = b.createImageData(en, boy);
    const yogun = (x, y) => {
      const u = (x / en) * 2.3 - 1.15, h = 1 - y / (boy * .86);
      const ust = tepe.reduce((m, [m0, m1, m2]) => m + m1 * Math.exp(-((u - m0) ** 2) / m2), 0) * .74;
      return (ust - Math.abs(h) * (h < 0 ? 5 : 1)) * 2.5 + (kabarik(x / en * 4.6 + ek, y / en * 5.6 + ek) - .6) * 1.25 - .02 - 2.5 * Math.max(0, Math.abs(u) - .85);
    };
    for (let y = 0; y < boy; y++) for (let x = 0; x < en; x++) {
      const q = yogun(x, y); if (q <= 0) continue;
      const o = (y * en + x) * 4, h = sinir(1 - y / (boy * .86));
      const isik = sinir(.46 + (q - yogun(x - en * .018, y - en * .026)) * .75 + h * .42);
      const k = kar([170, 201, 228], [255, 255, 255], yum(isik));
      veri.data[o] = k[0]; veri.data[o + 1] = k[1]; veri.data[o + 2] = k[2];
      veri.data[o + 3] = 255 * yum(q / .55) * (.35 + .65 * yum(h / .16 + .15));
    }
    b.putImageData(veri, 0, 0); return c;
  };
  // Tepesi sivrice, dibi yayvan dalga: gerçek suyun biçimi
  const dalga = (k, x, z) => {
    const th = TAU * (x - k.v * z + k.f) / k.L, o = TAU * (x - k.v * .62 * z + k.f * 3) / (k.L * 2.63), u = TAU * (x - k.v * .45 * z) / (k.L * .43);
    const guc = .62 + .38 * Math.sin(o * .5 + k.f);
    return -k.A * (guc * (Math.cos(th) + .24 * Math.cos(2 * th)) + .42 * Math.sin(o) + .13 * Math.sin(u));
  };
  const mercek = (c, k, z, x, en, kalin, ust) => { // iki ucu incelen fırça izi, suyun eğrisini izler
    const n = 9; c.beginPath();
    for (let i = 0; i <= n; i++) { const q = x - en / 2 + en * i / n; c.lineTo(q, ust + dalga(k, q, z)); }
    for (let i = n; i >= 0; i--) { const q = x - en / 2 + en * i / n; c.lineTo(q, ust + dalga(k, q, z) + kalin * Math.sin(Math.PI * i / n)); }
    c.fill();
  };
  const GEMI = [ // katlar: yol, gündüz rengi, gece rengi
    ['M20 50L76 46 66 68Z', '#B9D0E8', '#5F86C8'], ['M180 50L124 46 134 68Z', '#A9C4E0', '#4C72B6'],
    ['M100 4L63 66 100 77Z', '#FFFFFF', '#DCE9FF'], ['M100 4L137 66 100 77Z', '#DCE8F4', '#9DBBE8'],
    ['M20 50L100 76 52 118Z', '#FFFFFF', '#D2E2FD'], ['M180 50L100 76 148 118Z', '#EAF2FA', '#AFC9F0'], ['M100 76L52 118H148Z', '#D3E2F1', '#86A8DE'],
  ].map(([y, a, b]) => [new Path2D(y), hex(a), hex(b)]);

const sahneYap = (secenek) => {
  const durgun = matchMedia('(prefers-reduced-motion: reduce)').matches;
  let p = 0, W = 0, H = 0, oran = 1, R = {}, denizY = 0, hedefY = 0, gemiVar = 1, gemiHedef = 1;
  const kap = secenek.kap || document.body, tuval = z => {
    const c = document.createElement('canvas');
    c.setAttribute('aria-hidden', 'true');
    c.style.cssText = `position:fixed;inset:0;width:100%;height:100%;pointer-events:none;z-index:${z}`;
    kap.prepend(c); return c;
  };
  const gokT = tuval(-2), denizT = tuval(secenek.denizZ ?? -1), g = gokT.getContext('2d'), d = denizT.getContext('2d');

  const BULUT = [
    { c: bulutYap(460, [[-.45, .5, .1], [-.02, .8, .1], [.48, .52, .1]], 3.1), x: .34, y: .05, b: 1, hiz: 3.2, a: .96 },
    { c: bulutYap(380, [[-.25, .7, .13], [.36, .5, .14]], 17.4), x: .86, y: .15, b: 1, hiz: 2.4, a: .92 },
    { c: bulutYap(320, [[.12, .5, .2], [-.45, .34, .1]], 29.8), x: .62, y: .03, b: .75, hiz: 1.5, a: .75 },
    { c: bulutYap(320, [[.36, .4, .12], [-.25, .5, .16]], 41.2), x: .12, y: .33, b: .7, hiz: 1.2, a: .7 },
  ];
  const YILDIZ = Array.from({ length: 210 }, () => {
    const u = rast();
    return { x: rast(), y: rast() ** 1.25, r: .45 + 1.25 * u ** 5, a: rast(.35, 1), f: rast(0, TAU), h: rast(.5, 1.6), renk: rast() > .8 ? [255, 236, 205] : rast() > .5 ? [205, 216, 255] : [255, 255, 255], parlak: u > .955 };
  });
  // Samanyolu: çok silik, bulanık lekeler
  const SIS = Array.from({ length: 26 }, (_, i) => ({ t: i / 25, s: rast(-.07, .07), r: rast(.09, .2), a: rast(.02, .055), mor: rast() > .5 }));

  const N = 9, KAT = Array.from({ length: N }, (_, i) => {
    const t = i / (N - 1);
    return { t, A: 1 + 8.5 * t ** 1.5, L: 70 + 400 * t ** 1.25, v: 9 + 24 * t, f: rast(0, 1000),
      firca: Array.from({ length: Math.round(15 - 6 * t) }, () => ({ x: rast(), y: rast(), en: rast(.5, 1.3), f: rast(0, TAU), h: rast(.25, .6), ac: rast() > .38 })) };
  });
  const gok = z => {
    const f = Math.max(denizY + 30, H * .4), q = g.createLinearGradient(0, 0, 0, f);
    q.addColorStop(0, yaz(R.ust)); q.addColorStop(.55, yaz(R.orta)); q.addColorStop(1, yaz(R.ufuk));
    g.fillStyle = q; g.fillRect(0, 0, W, H);
    const gece = yum((p - .55) / .45), gun = 1 - yum(p / .5), sohbet = secenek.sohbet?.() ? 1 : 0;
    if (gece > 0) {
      g.globalCompositeOperation = 'lighter';
      for (const s of SIS) {
        const x = W * (.05 + s.t * .95), y = H * (.62 - s.t * .6 + s.s), r = Math.max(W, H) * s.r, k = g.createRadialGradient(x, y, 0, x, y, r), c = s.mor ? [84, 92, 214] : [48, 112, 224];
        k.addColorStop(0, yaz(c, s.a * gece)); k.addColorStop(1, yaz(c, 0)); g.fillStyle = k; g.fillRect(x - r, y - r, r * 2, r * 2);
      }
      for (const s of YILDIZ) {
        const x = s.x * W, y = s.y * f * .96, a = gece * s.a * (.72 + .28 * Math.sin(z * s.h + s.f)) * (1 - .55 * yum((s.y - .6) / .4)) * (sohbet ? .7 : 1);
        if (s.parlak) {
          const k = g.createRadialGradient(x, y, 0, x, y, 11);
          k.addColorStop(0, yaz(s.renk, a * .5)); k.addColorStop(.25, yaz(s.renk, a * .13)); k.addColorStop(1, yaz(s.renk, 0));
          g.fillStyle = k; g.fillRect(x - 11, y - 11, 22, 22);
        }
        g.fillStyle = yaz(s.renk, a); g.beginPath(); g.arc(x, y, s.r, 0, TAU); g.fill();
      }
      g.globalCompositeOperation = 'source-over';
    }
    if (gun > 0) for (const b of BULUT) {
      const o = Math.min(1.15, Math.max(.55, W / 1400)) * b.b, w = b.c.width * o, h = b.c.height * o, yol = W + w * 2;
      g.globalAlpha = gun * b.a * (sohbet ? .6 : 1);
      g.drawImage(b.c, ((b.x * W + b.hiz * z + w) % yol) - w - w / 2, b.y * H, w, h);
    }
    g.globalAlpha = 1;
  };
  const deniz = z => {
    d.clearRect(0, 0, W, H);
    const boy = H - denizY, olcek = Math.min(1, .55 + boy / 520);
    KAT.forEach((k, i) => {
      const y = denizY + boy * .74 * k.t ** 1.45, renk = k.t < .5 ? kar(R.uzak, R.deniz, k.t * 2) : kar(R.deniz, R.yakin, k.t * 2 - 1);
      const alt = y + 26 + 90 * k.t, q = d.createLinearGradient(0, y - k.A, 0, alt);
      q.addColorStop(0, yaz(kar(renk, R.isik, .2 - .07 * k.t))); q.addColorStop(.28, yaz(kar(renk, R.isik, .05))); q.addColorStop(1, yaz(renk));
      d.fillStyle = q; d.beginPath(); d.moveTo(-2, H + 2);
      const adim = 5 + 5 * k.t; for (let x = -2; x <= W + adim; x += adim) d.lineTo(x, y + dalga(k, x, z) * olcek);
      d.lineTo(W + 20, H + 2); d.fill();
      d.save(); d.translate(0, y); d.scale(1, olcek);
      // fırça izleri: açık ve koyu
      for (const f of k.firca) {
        const guc = Math.max(0, Math.sin(z * f.h + f.f)), en = k.L * .34 * f.en, x = ((f.x * (W + 300) + k.v * .8 * z) % (W + 300)) - 150;
        if (guc < .04) continue;
        d.fillStyle = yaz(f.ac ? kar(renk, R.isik, .75) : kar(renk, R.yakin, .8), guc * (f.ac ? .30 : .26));
        mercek(d, k, z, x, en, .8 + 2.6 * k.t, 3 + f.y * (6 + 34 * k.t));
      }
      // köpük: yalnız tepelerde
      if (k.t > .2) {
        const ilk = Math.floor((-k.v * z + k.f) / k.L) - 1;
        for (let m = ilk; m <= ilk + W / k.L + 3; m++) {
          const x = m * k.L + k.v * z - k.f; if (x < -k.L || x > W + k.L) continue;
          const s = Math.sin(m * 12.9898 + i * 4.1) * 43758.5453, a = s - Math.floor(s);
          if (a < .3) continue;
          d.fillStyle = yaz(R.isik, (.2 + .5 * a) * (.45 + .4 * k.t) * (1 - .35 * p)); mercek(d, k, z, x + k.L * .04, k.L * (.2 + .24 * a), 1 + 1.9 * k.t, -.4);
        }
      }
      d.restore();
      if (i === 5 && gemiVar > .01) gemiCiz(k, y, z, olcek);
    });
    // ufukta ince sis: gökle deniz birbirine karışır
    const s = d.createLinearGradient(0, denizY - 16, 0, denizY + 20);
    s.addColorStop(0, yaz(R.ufuk, 0)); s.addColorStop(.5, yaz(R.ufuk, .55)); s.addColorStop(1, yaz(R.ufuk, 0));
    d.fillStyle = s; d.fillRect(0, denizY - 16, W, 36);
  };
  const gemiCiz = (k, y, z, olcek) => {
    const sol = secenek.sol?.() || 0, alan = W - sol, en = Math.min(150, alan * .3), o = en / 200, x = sol + alan * .5 + Math.sin(z * .11) * alan * .06;
    const w = q => dalga(k, q, z) * olcek, yy = y + (w(x - en * .2) + w(x) + w(x + en * .2)) / 3, egim = Math.atan2(w(x + en * .28) - w(x - en * .28), en * .56) * .85 + Math.sin(z * .9) * .02;
    const gece = yum(p);
    const govde = (ters) => {
      d.rotate(egim); d.scale(o, ters ? -o * .75 : o); d.translate(-100, -101);
      d.lineJoin = 'round'; d.lineWidth = 1.6;
      for (const [yol, a, b] of GEMI) { const c = kar(a, b, gece); d.fillStyle = yaz(c); d.strokeStyle = yaz(kar(c, kar([36, 70, 112], [14, 34, 92], gece), .55)); d.fill(yol); d.stroke(yol); }
    };
    // sudaki yansıma, sonra su çizgisine kadar gemi
    d.save(); d.globalAlpha = gemiVar * .14; d.translate(x + Math.sin(z * 1.3) * 1.5, yy + 3); govde(true); d.restore();
    d.save(); d.globalAlpha = gemiVar;
    d.beginPath(); d.moveTo(x - en, yy - en * 1.5); for (let q = x - en; q <= x + en; q += 5) d.lineTo(q, y + w(q) + 2); d.lineTo(x + en, yy - en * 1.5); d.clip();
    d.translate(x, yy); govde(false); d.restore();
    d.save(); d.globalAlpha = gemiVar; d.translate(0, y); d.scale(1, olcek);
    d.fillStyle = yaz(R.yakin, .28); mercek(d, k, z, x, en * .72, 7, 2);
    d.fillStyle = yaz(R.isik, .75); mercek(d, k, z, x - en * .02, en * .74, 2.4, 0); d.fillStyle = yaz(R.isik, .35); mercek(d, k, z, x + en * .06, en * 1.02, 2, 7);
    d.restore();
  };

  const olc = () => {
    oran = Math.min(1.5, devicePixelRatio || 1); W = innerWidth; H = innerHeight;
    for (const [c, x] of [[gokT, g], [denizT, d]]) { c.width = W * oran; c.height = H * oran; x.setTransform(oran, 0, 0, oran, 0, 0); }
    denizY = 0;
  };
  let son = 0;
  const ciz = ms => {
    const s = secenek.sohbet?.(), z = durgun ? 3 : ms / 1000 + 40;
    hedefY = H - (s ? secenek.altBoy() + 34 : Math.max(150, H * .27)); gemiHedef = s ? 0 : 1;
    if (!denizY || durgun) { denizY = hedefY; gemiVar = gemiHedef; }
    denizY += (hedefY - denizY) * .07; gemiVar += (gemiHedef - gemiVar) * .1;
    gok(z); deniz(z);
  };
  const boya = yeni => {
    p = yeni; const i = Math.min(3, Math.floor(p * 4)), k = p * 4 - i;
    for (const ad in RENK) R[ad] = kar(RENK[ad][i], RENK[ad][i + 1], k);
    document.documentElement.style.setProperty('--gok', yaz(R.ust));
    if (durgun && W) ciz(0);
  };
  boya(secenek.p || 0); olc(); addEventListener('resize', () => { olc(); ciz(performance.now()); });
  const don = ms => { if (ms - son > 30) { son = ms; ciz(ms); } requestAnimationFrame(don); };
  durgun ? (ciz(0), setInterval(() => ciz(0), 400)) : requestAnimationFrame(don);
  return { boya };
};

// Gece gündüz düğmesi: arkadaki resmin küçüğü. Güneş batar, ay doğar, gemi karşıya geçer.
// Tıklanınca "degisti", her renk değişiminde "boyandi" olayı gelir.
const GUN_SURE = 1500, GEMI_SURE = 2400; // ms
class GeceGunduz extends HTMLElement {
  static get observedAttributes() { return ['gece']; }
  connectedCallback() {
    if (!this.c) this.kur();
    this.son = 0; this.haber(); this.kare = requestAnimationFrame(z => this.don(z));
  }
  disconnectedCallback() { cancelAnimationFrame(this.kare); }
  attributeChangedCallback() { if (this.dugme) this.dugme.setAttribute('aria-checked', this.hasAttribute('gece')); }
  kur() {
    const h = this.h = +(this.getAttribute('boyut') || 36), w = this.w = Math.round(h * 76 / 36), kok = this.attachShadow({ mode: 'open' }), stil = document.createElement('style');
    stil.textContent = `:host{display:inline-block;flex:none;vertical-align:middle}
      button{all:unset;box-sizing:border-box;display:flex;align-items:center;min-height:44px;cursor:pointer;-webkit-tap-highlight-color:transparent}
      canvas{display:block;width:${w}px;height:${h}px;border-radius:999px;box-shadow:0 0 0 1.5px rgba(255,255,255,.6),0 3px 10px rgba(5,15,60,.22);transition:transform .2s}
      button:hover canvas{transform:scale(1.04)}button:active canvas{transform:scale(.96)}button:focus-visible canvas{outline:2px solid #FFC93C;outline-offset:4px}`;
    this.dugme = document.createElement('button'); this.dugme.type = 'button';
    for (const [a, b] of [['role', 'switch'], ['aria-label', 'Gece modu'], ['aria-checked', this.hasAttribute('gece')]]) this.dugme.setAttribute(a, b);
    const c = this.c = document.createElement('canvas'), o = Math.max(2, devicePixelRatio || 1) * 1.5; // küçük olduğu için keskin çizilir
    c.width = w * o; c.height = h * o; this.x = c.getContext('2d'); this.o = h * o / 36;
    this.dugme.append(c); kok.append(stil, this.dugme);
    this.p = this.q = this.hasAttribute('gece') ? 1 : 0;
    this.bulut = DUGME_BULUT || (DUGME_BULUT = [bulutYap(150, [[-.35, .55, .14], [.2, .75, .16]], 7.7), bulutYap(120, [[0, .6, .25]], 23.1)]);
    this.dugme.addEventListener('click', () => {
      const g = this.toggleAttribute('gece');
      this.dispatchEvent(new CustomEvent('degisti', { bubbles: true, detail: { gece: g } }));
    });
  }
  haber() { this.dispatchEvent(new CustomEvent('boyandi', { detail: this.p })); }
  don(ms) {
    this.kare = requestAnimationFrame(z => this.don(z));
    if (this.son && ms - this.son < 15) return;
    const dt = this.son ? Math.min(ms - this.son, 50) : 0, uc = this.hasAttribute('gece') ? 1 : 0, durgun = matchMedia('(prefers-reduced-motion: reduce)').matches;
    this.son = ms;
    const git = (v, sure) => durgun ? uc : v + Math.sign(uc - v) * Math.min(Math.abs(uc - v), dt / sure);
    if (this.p !== uc) { this.p = git(this.p, GUN_SURE); this.haber(); }
    this.q = git(this.q, GEMI_SURE);
    this.ciz(durgun ? 3 : ms / 1000);
  }
  ciz(z) {
    const x = this.x, p = this.p, e = yum(p), i = Math.min(3, Math.floor(p * 4)), k = p * 4 - i, R = {}, gece = yum((p - .55) / .45), gun = 1 - yum(p / .5);
    for (const ad in RENK) R[ad] = kar(RENK[ad][i], RENK[ad][i + 1], k);
    x.setTransform(this.o, 0, 0, this.o, 0, 0);
    const SUYA = 23.5, isinli = (cx, cy, r, renkler) => { const g = x.createRadialGradient(cx, cy, 0, cx, cy, r); renkler.forEach(([d, c]) => g.addColorStop(d, c)); x.fillStyle = g; x.beginPath(); x.arc(cx, cy, r, 0, TAU); x.fill(); };
    const g = x.createLinearGradient(0, 0, 0, SUYA + 2); g.addColorStop(0, yaz(kar(R.ust, R.orta, .25))); g.addColorStop(.6, yaz(R.orta)); g.addColorStop(1, yaz(R.ufuk));
    x.fillStyle = g; x.fillRect(0, 0, 77, 37);
    if (gece > 0) for (const [a, b, r, f] of [[10, 8, .55, 0], [17, 14.5, .4, 1], [25, 6, .75, 2], [33, 12, .45, 3], [39, 5, .5, 4], [7, 17, .4, 5], [28, 18, .35, 6], [43, 16, .4, 2.5], [21, 10, .3, 4.4]]) {
      const s = gece * (.7 + .3 * Math.sin(z * 1.4 + f * 1.9));
      if (r > .5) isinli(a, b, r * 4.5, [[0, `rgba(190,215,255,${.45 * s})`], [1, 'rgba(190,215,255,0)']]);
      x.fillStyle = `rgba(255,255,255,${s})`; x.beginPath(); x.arc(a, b, r, 0, TAU); x.fill();
    }
    // Güneş ve ay aynı yolu izler: biri suya iner, öteki sudan çıkar
    const cx = 17.5 + 41 * e, cy = 12.7 + 25 * Math.sin(Math.PI * e), gunes = e < .5;
    if (gunes) {
      isinli(cx, cy, 19, [[0, 'rgba(255,232,160,.75)'], [.42, 'rgba(255,224,140,.38)'], [1, 'rgba(255,220,130,0)']]);
      x.save(); x.translate(cx, cy); x.rotate(z * .12);
      for (let n = 0; n < 12; n++) {
        const u = n % 2 ? 9.3 : 10.7; x.rotate(TAU / 12);
        const s = x.createLinearGradient(0, -7, 0, -u); s.addColorStop(0, 'rgba(255,176,40,1)'); s.addColorStop(1, 'rgba(255,205,92,.95)'); x.fillStyle = s;
        x.beginPath(); x.moveTo(-1.5, -6.2); x.quadraticCurveTo(-.7, -u * .93, 0, -u); x.quadraticCurveTo(.7, -u * .93, 1.5, -6.2); x.fill();
      }
      x.restore();
      const s = x.createRadialGradient(cx - 2, cy - 2.4, .5, cx, cy, 6.9); s.addColorStop(0, '#FFE27A'); s.addColorStop(.55, '#FFCB3F'); s.addColorStop(1, '#FBA927');
      x.fillStyle = s; x.beginPath(); x.arc(cx, cy, 6.9, 0, TAU); x.fill();
    } else {
      isinli(cx, cy, 21, [[0, 'rgba(196,218,255,.55)'], [.38, 'rgba(170,200,255,.30)'], [.65, 'rgba(150,185,255,.10)'], [1, 'rgba(150,185,255,0)']]);
      const s = x.createRadialGradient(cx - 3, cy - 3.4, 1, cx - .6, cy - .8, 9.6); s.addColorStop(0, '#FFFFFF'); s.addColorStop(.6, '#EEF3FB'); s.addColorStop(1, '#BCCBE4');
      x.save(); x.beginPath(); x.arc(cx, cy, 8.6, 0, TAU); x.clip(); x.fillStyle = s; x.fillRect(cx - 9, cy - 9, 18, 18);
      for (const [a, b, r, c] of [[-3, -2.6, 2.3, .5], [2.8, 1.9, 1.9, .5], [3.2, -4.2, 1.2, .4], [-2.4, 3.6, 1.3, .42], [.4, -.4, .8, .3], [-6, .9, 1, .3], [5.9, -.9, .8, .3]]) {
        isinli(cx + a, cy + b, r, [[0, `rgba(150,170,205,${c})`], [.75, `rgba(158,178,212,${c * .85})`], [1, 'rgba(165,185,218,0)']]);
      }
      x.restore();
    }
    if (gun > 0) {
      x.globalAlpha = gun * .97; const kay = Math.sin(z * .16) * 1.6 + 12 * (1 - gun);
      x.drawImage(this.bulut[0], 38 + kay, 2.2, 25, 12.5); x.globalAlpha = gun * .85; x.drawImage(this.bulut[1], 57 + kay * .6, 9.5, 18, 9); x.globalAlpha = 1;
    }
    const KATLAR = [{ t: 0, A: .22, L: 9, v: 1.1, f: 0 }, { t: .3, A: .42, L: 14, v: 1.7, f: 5 }, { t: .62, A: .68, L: 21, v: 2.5, f: 13 }, { t: 1, A: .95, L: 30, v: 3.4, f: 22 }], Y = [SUYA, SUYA + 2, SUYA + 4.8, SUYA + 8.6];
    KATLAR.forEach((d, n) => {
      const renk = d.t < .5 ? kar(R.uzak, R.deniz, d.t * 2) : kar(R.deniz, R.yakin, d.t * 2 - 1), q = x.createLinearGradient(0, Y[n] - 1, 0, Y[n] + 6);
      q.addColorStop(0, yaz(kar(renk, R.isik, .22))); q.addColorStop(.35, yaz(kar(renk, R.isik, .04))); q.addColorStop(1, yaz(renk));
      x.fillStyle = q; x.beginPath(); x.moveTo(-1, 38); for (let a = -1; a <= 78; a += .7) x.lineTo(a, Y[n] + dalga(d, a, z)); x.lineTo(78, 38); x.fill();
      // suya vuran ışık: gökteki neyse onun altında kırık kırık parlar
      const guc = Math.abs(Math.cos(Math.PI * e)) ** 2, ren = gunes ? [255, 226, 140] : [205, 224, 255];
      x.save(); x.translate(0, Y[n]);
      for (let m = 0; m < 2; m++) { x.fillStyle = yaz(ren, guc * (.62 - .1 * n) * (.7 + .3 * Math.sin(z * 2.1 + n * 2 + m * 3))); mercek(x, d, z, cx + Math.sin(z * .9 + n * 1.7 + m * 2.4) * (1 + n * .4), 6.5 + 1.2 * n - 2.5 * m, .55 + .1 * n, .55 + m * 1.5); }
      x.fillStyle = yaz(R.isik, .5 - .15 * p); const uz = d.L, ilk = Math.floor(-d.v * z / uz); if (n > 0) for (let m = ilk; m < ilk + 80 / uz + 2; m++) mercek(x, d, z, m * uz + d.v * z - d.f + uz * .04, uz * .3, .32 + .1 * n, -.05);
      x.restore();
      if (n === 2) {
        const en = 19, o = en / 200, bx = 57 - 38 * yum(this.q), w = a => dalga(d, a, z), by = Y[n] + (w(bx - 4) + w(bx) + w(bx + 4)) / 3, hiz = (this.q > 0 && this.q < 1) ? Math.sin(Math.PI * this.q) * (this.hasAttribute('gece') ? 1 : -1) : 0;
        x.save(); x.beginPath(); x.moveTo(bx - en, -5); for (let a = bx - en; a <= bx + en; a += .8) x.lineTo(a, Y[n] + w(a) + .35); x.lineTo(bx + en, -5); x.clip();
        x.translate(bx, by); x.rotate(Math.atan2(w(bx + 5) - w(bx - 5), 10) * .8 + hiz * .07); x.scale(o, o); x.translate(-100, -101); x.lineJoin = 'round'; x.lineWidth = 4.2;
        for (const [yol, a, b] of GEMI) { const c = kar(a, b, e * .55); x.fillStyle = yaz(c); x.strokeStyle = yaz(kar(c, kar([36, 70, 112], [14, 34, 92], e), .7)); x.fill(yol); x.stroke(yol); }
        x.restore();
        x.save(); x.translate(0, Y[n]); x.fillStyle = yaz(R.isik, .8); mercek(x, d, z, bx, en * .74, .42, .1);
        if (Math.abs(hiz) > .1) { x.fillStyle = yaz(R.isik, .6 * Math.abs(hiz)); mercek(x, d, z, bx + Math.sign(hiz) * en * .62, en * .6, .5, .5); }
        x.restore();
      }
    });
    // kenarlara çok hafif gölge: cam gibi dursun
    const u = x.createLinearGradient(0, 0, 0, 36); u.addColorStop(.5, 'rgba(0,10,50,0)'); u.addColorStop(1, 'rgba(0,10,50,.10)'); x.fillStyle = u; x.fillRect(0, 0, 77, 37);
  }
}
let DUGME_BULUT = null;
if (!customElements.get('gece-gunduz')) customElements.define('gece-gunduz', GeceGunduz);
return { sahneYap };
})();'''

GEMI = r'''// kagit-gemi dusunuyor>/kagit-gemi  bot düşünürken: gemi dalgada yüzer
// kagit-gemi/kagit-gemi            cevap gelince: hiçbir şey görünmez, yer kaplamaz
// "dusunuyor" kaldırılınca: gemi batar, su durulur, çizgi sola çekilip yok olur.
// Çizgi çekilmeye başlarken "hazir" olayı gelir, cevabı o anda göster.
(() => {
  const NS = 'http://www.w3.org/2000/svg', TAU = Math.PI * 2;
  const SU = 35, ORTA = 24;                 // su çizgisi, çizginin çekildiği yükseklik
  const BOY = 72, YUKSEK = 2.3, HIZ = 2800; // dalga: iki tepe arası, yükseklik, geçiş süresi (ms)
  const ONDE = 6, GECIKME = .1;             // öndeki dalga: ne kadar aşağıda, tepesi ne kadar geç gelir
  const BOSLUK = 12;                        // gemiyle yazı arasındaki boşluk (px), sonda kapanır
  // Cevap geldikten sonraki anlar (ms)
  const BATTI = 600, DURULMA = [560, 830], CEKILME = [2500, 2800];
  const RENK = ['var(--gemi-kagit,#FFFFFF)', 'var(--gemi-golge,#DFEAF5)', 'var(--gemi-koyu,#A9C5E0)'];
  const CIZGI = 'var(--gemi-cizgi,#1C3350)', DALGA = 'var(--gemi-dalga,#3B7DB8)';

  // Geminin katları: 3 boyutlu noktalar, neredeyse tam karşıdan bakış
  const Y = 7 * Math.PI / 180, P = 14 * Math.PI / 180;
  const n = (x, y, z) => {
    const a = x * Math.cos(Y) - z * Math.sin(Y), b = x * Math.sin(Y) + z * Math.cos(Y);
    const q = 130 / (130 - (y * Math.sin(P) + b * Math.cos(P)));
    return [48 + a * q, 29.5 - (y * Math.cos(P) - b * Math.sin(P)) * q];
  };
  const SOL = n(-25, 8, 0), SAG = n(25, 8, 0), ON = n(0, 1, 5), ARKA = n(0, 3.4, -5);
  const AS = n(-14, -9, 1.5), AG = n(14, -9, 1.5);
  const TEPE = n(0, 18.5, 0), YS = n(-11, 3, 1), YG = n(11, 3, 1), KS = n(-.9, 1.4, 4.4), KG = n(.9, 1.4, 4.4);
  const PARCA = [
    { dis: [SOL, ARKA, SAG, ON], yuz: [[[SOL, ARKA, SAG, ON], 2]], kat: [] },
    { dis: [TEPE, YS, ON, YG], yuz: [[[TEPE, YS, KS], 0], [[TEPE, KG, YG], 1], [[TEPE, KS, ON, KG], 2]], kat: [[TEPE, KS], [TEPE, KG]] },
    { dis: [SOL, ON, SAG, AG, AS], yuz: [[[ON, AG, AS], 1], [[SOL, ON, AS], 0], [[ON, SAG, AG], 0]], kat: [[AS, ON, AG]] }
  ];

  const yap = (ad, stil, ust, oz = {}) => {
    const e = document.createElementNS(NS, ad);
    if (stil) e.style.cssText = stil;
    for (const k in oz) e.setAttribute(k, oz[k]);
    ust.append(e);
    return e;
  };
  const oran = (x, [a, b]) => Math.max(0, Math.min(1, (x - a) / (b - a)));
  const yumusak = (x) => x * x * (3 - 2 * x);
  const nokta = (p) => p.map(q => q[0].toFixed(2) + ',' + q[1].toFixed(2)).join(' ');
  let sayac = 0;

  class Gemi extends HTMLElement {
    static get observedAttributes() { return ['dusunuyor']; }
    connectedCallback() {
      if (!this.svg) this.kur();
      this.ciz(); this.basla();
    }
    disconnectedCallback() { cancelAnimationFrame(this.kare); this.kare = 0; }
    attributeChangedCallback() { if (this.svg) this.basla(); }
    kur() {
      this.h = +(this.getAttribute('boyut') || 44);
      this.style.cssText += ';display:inline-block;position:relative;flex:none';
      this.svg = yap('svg', `position:absolute;left:0;top:50%;margin-top:${-this.h / 2}px;width:${this.h * 2}px;height:${this.h}px;overflow:visible`,
        this, { viewBox: '0 0 96 48', 'aria-hidden': 'true' });
      const buyuk = this.h > 80, w = buyuk ? 1.9 : 1, kimlik = 'gemi-su-' + (++sayac);
      const kalem = (r, k) => `fill:none;stroke:${r};stroke-width:${(k * w).toFixed(2)}px;stroke-linejoin:round;stroke-linecap:round;vector-effect:non-scaling-stroke`;
      this.kes = yap('path', '', yap('clipPath', '', yap('defs', '', this.svg), { id: kimlik }));
      this.kap = yap('g', '', this.svg, { 'clip-path': `url(#${kimlik})` });
      this.gemi = yap('g', '', this.kap);
      PARCA.forEach(k => {
        k.yuz.forEach(([p, r]) => yap('polygon', 'fill:' + RENK[r], this.gemi, { points: nokta(p) }));
        k.kat.forEach(p => yap('polyline', kalem(CIZGI, .55), this.gemi, { points: nokta(p) }));
        yap('polygon', kalem(CIZGI, 1.15), this.gemi, { points: nokta(k.dis) });
      });
      this.ikinci = yap('path', kalem(DALGA, 1.1), this.svg);
      this.dalga = yap('path', kalem(DALGA, 1.7), this.svg);
      this.t = 0;                                            // dalganın evresi
      this.k = this.hasAttribute('dusunuyor') ? -1 : CEKILME[1];  // -1 yüzüyor, 0 ve sonrası batıyor
    }
    basla() { if (!this.kare) { this.son = 0; this.kare = requestAnimationFrame(z => this.adim(z)); } }
    adim(z) {
      const dt = this.son ? Math.min(z - this.son, 50) : 0, yuz = this.hasAttribute('dusunuyor'), once = this.k;
      this.son = z;
      if (yuz) this.k = -1;
      else if (matchMedia('(prefers-reduced-motion: reduce)').matches) this.k = CEKILME[1];
      else this.k = Math.min(CEKILME[1], Math.max(0, this.k) + dt);
      this.t += dt / HIZ;
      this.ciz();
      if (once < CEKILME[0] && this.k >= CEKILME[0]) this.dispatchEvent(new CustomEvent('hazir', { bubbles: true }));
      const sakin = matchMedia('(prefers-reduced-motion: reduce)').matches;
      this.kare = (yuz && !sakin) || (!yuz && this.k < CEKILME[1]) ? requestAnimationFrame(q => this.adim(q)) : 0;
    }
    ciz() {
      const k = Math.max(0, this.k), t = this.t;
      const bat = oran(k, [0, BATTI]), cek = yumusak(oran(k, CEKILME));
      const guc = YUKSEK * (1 - yumusak(oran(k, DURULMA)));
      const x0 = 4 * (1 - cek), x1 = 92 * (1 - cek), y0 = SU + (ORTA - SU) * cek, K = TAU / BOY;
      // Tek su yüzeyi: her su parçacığı küçük bir daire çizer, dalga bu dairelerin toplamıdır.
      // Öndeki çizgi aynı yüzeyin biraz daha yakındaki kesitidir.
      const parcacik = (x, geri = 0, a = x0, b = x1) => {
        const kenar = yumusak(Math.max(0, Math.min(1, Math.min(x - a, b - x) / 15)));
        const f = K * (x - 48) - TAU * (t - geri), g = guc * kenar;
        return [x + g * Math.cos(f), -g * Math.sin(f)];
      };
      const yol = (a, b, y, geri) => {
        let d = '';
        for (let i = 0; i <= 80; i++) {
          const q = parcacik(a + (b - a) * i / 80, geri, a, b);
          d += (i ? 'L' : 'M') + q[0].toFixed(2) + ' ' + (y + q[1]).toFixed(2);
        }
        return d;
      };
      const d = yol(x0, x1, y0, 0);
      this.dalga.setAttribute('d', d);
      this.dalga.style.opacity = 1 - oran(cek, [.86, 1]);
      this.ikinci.setAttribute('d', yol(20, 76, SU + ONDE, GECIKME));
      this.ikinci.style.opacity = .45 * (1 - yumusak(oran(k, [BATTI * .6, DURULMA[1] - 60])));
      this.kap.style.display = bat < 1 ? '' : 'none';
      if (bat < 1) {
        this.kes.setAttribute('d', d + `L140 ${SU}L140 -60L-60 -60L-60 ${SU}Z`);
        // Gemi, altındaki suyla aynı daireyi çizer ve suyun eğimine yatar
        const p = parcacik(48), sol = parcacik(39), sag = parcacik(57);
        const egim = Math.atan2(sag[1] - sol[1], sag[0] - sol[0]) * 180 / Math.PI;
        const yat = yumusak(oran(bat, [0, .7])), in_ = bat * bat * (1.5 - .5 * bat);
        const aci = .7 * egim * (1 - yat) - 24 * yat;
        this.gemi.setAttribute('transform', `translate(${(p[0] - 48).toFixed(2)} ${(p[1] + 1.3 + 36 * in_).toFixed(2)}) rotate(${aci.toFixed(2)} 48 ${SU})`);
      }
      // Kutu çizgiyle birlikte kapanır, cevap sola yerleşir
      this.style.width = (this.h * 2 * (1 - cek)).toFixed(1) + 'px';
      this.style.marginRight = (BOSLUK * (1 - cek)).toFixed(1) + 'px';
      this.style.height = (cek === 1 ? 0 : this.h + ((this.h > 80 ? this.h : Math.min(26, this.h)) - this.h) * cek).toFixed(1) + 'px';
    }
  }
  if (!customElements.get('kagit-gemi')) customElements.define('kagit-gemi', Gemi);
})();'''


# ---------- Görünüm ----------
def css_yazisi(metin):
    """Metni CSS içine güvenle koyar."""
    for eski, yeni in (("\\", "\\5C "), ('"', "\\22 "), ("<", "\\3C "), ("\n", " ")):
        metin = metin.replace(eski, yeni)
    return metin


def gece_gunduz_anahtari(gece):
    """Arkadaki gökyüzü ve denizi, sağ üstteki düğmeyi çizer. Düğme gizli "tema" düğmesine basar."""
    st.html(f"""<div class="aygunes-yer"></div><script>(() => {{
        const yer = document.querySelector(".aygunes-yer");
        if (!yer || yer.firstChild) return;
        {RESIM}
        const bul = s => document.querySelector(s), kutu = () => bul('[data-testid="stBottom"] [data-testid="stChatInput"]');
        const mod = () => getComputedStyle(bul(".stApp")).getPropertyValue("--mod").trim(), sayfa = () => mod() === "gece";
        const a = document.createElement("gece-gunduz");
        a.setAttribute("boyut", "32");
        a.toggleAttribute("gece", mod() ? sayfa() : {"true" if gece else "false"});
        if (!window.yzoSahne) window.yzoSahne = RESIM.sahneYap({{
            p: a.hasAttribute("gece") ? 1 : 0, denizZ: 50, sohbet: () => !!kutu(),
            altBoy: () => innerHeight - kutu().getBoundingClientRect().top,
            sol: () => innerWidth > 768 ? Math.max(0, bul('[data-testid="stSidebar"]')?.getBoundingClientRect().right || 0) : 0,
        }});
        let son = 0;
        a.addEventListener("click", o => {{  // sayfa henüz renk değiştirmediyse bekle
            if (sayfa() === a.hasAttribute("gece")) {{ son = Date.now(); return; }}
            o.stopImmediatePropagation();
            if (Date.now() - son > 3000) a.toggleAttribute("gece", sayfa());
        }}, true);
        a.addEventListener("boyandi", o => window.yzoSahne.boya(o.detail));
        a.addEventListener("degisti", () => bul(".st-key-tema button").click());
        yer.append(a);
    }})();</script>""", unsafe_allow_javascript=True)


def gemi(boyut, sinif):
    """Dalgada yüzen kâğıt gemiyi sayfaya koyar."""
    st.html(f"""<div class="{sinif}" role="img" aria-label="Kâğıt gemi"></div><script>{GEMI}
    document.querySelectorAll(".{sinif}").forEach(yer => {{
        if (!yer.firstChild) {{
            const g = document.createElement("kagit-gemi");
            g.setAttribute("boyut", "{boyut}"); g.setAttribute("dusunuyor", ""); yer.append(g);
        }}
    }});</script>""", unsafe_allow_javascript=True)


def gemiyi_batir():
    st.html("""<script>document.querySelectorAll(".gemi-dusunen kagit-gemi")
        .forEach(g => g.removeAttribute("dusunuyor"));</script>""", unsafe_allow_javascript=True)


def boya(t, ust_yazi):
    st.html(f"""<style>
    html {{ background: var(--gok, {t["gok"]}); }}
    body, .stApp, [data-testid="stHeader"], [data-testid="stBottom"], [data-testid="stBottom"] > div {{ background: transparent; }}
    .stApp:has([data-testid="stBottom"]) [data-testid="stHeader"] {{ background: linear-gradient(var(--gok) 50%, transparent); }}
    .stApp, .stApp h1, .stApp h2, .stApp h3, .stApp p, .stApp li, .stApp label,
    .stApp [data-testid="stSidebar"] *, [data-testid="stHeader"] * {{ color: {t["yazi"]}; }}
    [data-testid="stSidebar"] {{ background: {t["yan"]}; border-right: 1px solid {t["cizgi"]}; backdrop-filter: blur(10px); }}
    @media (max-width: 768px) {{ [data-testid="stSidebar"] {{ background: var(--gok); }} }}
    .stApp button[kind="secondary"] {{ background: {t["kutu"]}; border: 1px solid {t["cizgi"]}; }}
    [data-testid="stAppDeployButton"], [data-testid="stStatusWidget"],
    [data-testid="stMainMenu"], [data-testid="stToolbarActions"] {{ display: none !important; }}
    [data-testid="stHeader"]::after {{ content: "{css_yazisi(ust_yazi)}"; position: absolute;
        left: 1.5rem; top: 0; line-height: 3.75rem; font-weight: 600; color: {t["yazi"]};
        max-width: 60%; overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }}
    [data-testid="stHeader"]:has([data-testid="stExpandSidebarButton"])::after {{ left: 4.25rem; }}
    .st-key-aygunes {{ position: fixed; top: .5rem; right: 1rem; width: auto; z-index: 999991; }}
    .st-key-tema {{ display: none; }}
    .st-key-karsilama {{ margin-top: 15vh; }}
    .stApp {{ --gemi-dalga: {t["dalga"]}; --mod: {"gece" if t is TEMALAR["Gece"] else "gunduz"}; }}
    [data-testid="stSidebar"], [data-testid="stTextInputRootElement"], [data-testid="stChatInput"], [data-testid="stChatInput"] > div,
    [class*="st-key-kullanici_"], [class*="st-key-cevap_"], .stApp button {{ transition: background-color 1.2s ease; }}
    .st-key-karsilama h1 {{ text-align: center; font-size: 2rem; }}
    .st-key-sohbetler button, .st-key-sohbetler button > div {{ justify-content: flex-start; text-align: left; }}
    .st-key-sohbetler button {{ padding: 6px 10px; border-radius: 8px; }}
    .st-key-sohbetler button p {{ overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }}
    .st-key-sohbetler button:hover, .st-key-acik_sohbet button {{ background: {t["secili"]}; }}
    [data-testid="stTextInputRootElement"] {{ background: {t["kutu"]}; border-color: {t["cizgi"]} !important; box-shadow: none !important; }}
    [data-testid="stTextInputRootElement"] * {{ background: transparent; box-shadow: none !important; }}
    .stApp input::placeholder, .stApp textarea::placeholder {{ color: {t["yazi"]} !important; opacity: .6; }}
    [data-testid="stChatInput"], [data-testid="stChatInput"] > div, [data-testid="stChatInput"] textarea {{
        background: transparent; color: {t["yazi"]}; caret-color: {t["yazi"]};
        border-color: transparent !important; box-shadow: none !important; }}
    .stApp [data-testid="stChatInput"] {{ background: {t["kutu"]}; box-shadow: 0 6px 24px rgba(5,10,50,.12) !important; }}
    .stApp [data-testid="stChatInput"]:focus-within {{ box-shadow: 0 0 0 2px {t["vurgu"]} !important; }}
    [data-testid="stChatInput"], [data-testid="stChatInput"] > div {{ border-radius: 28px; }}
    [data-testid="stChatInput"] * {{ color: {t["yazi"]}; }}
    [data-testid="stChatInput"] button {{ background: transparent; border-radius: 50%; }}
    .stApp [data-testid="stChatInputSubmitButton"] {{ background: {t["vurgu"]}; }}
    .stApp [data-testid="stChatInputSubmitButton"] * {{ color: {t["ok"]}; }}
    [data-testid="stBottom"]:has(.st-key-durdur) [data-testid="stChatInputSubmitButton"] {{ visibility: hidden; }}
    .st-key-durdur {{ height: 0; position: relative; }}
    .st-key-durdur > div {{ position: absolute; right: 16px; bottom: 41px; width: auto; }}
    .stApp .st-key-durdur button {{ width: 32px; height: 32px; min-height: 32px; padding: 0;
        border-radius: 50%; border: none; background: {t["vurgu"]}; }}
    .stApp .st-key-durdur button * {{ color: {t["ok"]}; font-size: 1.5rem; }}
    [class*="st-key-kullanici_"] {{ width: fit-content; max-width: 80%; padding: 10px 18px;
        border-radius: 24px; background: {t["mesaj"]}; align-self: flex-end; margin-left: auto; }}
    [class*="st-key-cevap_"] {{ width: fit-content; max-width: 88%; min-width: 0; padding: 10px 18px; border-radius: 24px;
        background: {t["bot"]}; box-shadow: inset 0 0 0 1px {t["cizgi"]}; overflow: hidden; }}
    [class*="st-key-cevap_"] code, [class*="st-key-cevap_"] pre {{ background: {t["bot"]}; color: {t["yazi"]}; }}
    /* Gemi battıktan sonra su çizgisi uzar, açılır ve cevap kutusu olur */
    [class*="st-key-cevap_dogan"] {{ min-width: 270px; min-height: 46px; transition: min-width .45s ease, background-color 1.2s ease; }}
    [class*="st-key-cevap_dogan_cizgi"] {{ animation: kutu-ol .95s cubic-bezier(.45,0,.2,1) backwards; }}
    [class*="st-key-bot_"]:has([class*="st-key-cevap_dogan_cizgi"]) .gemi-dusunen {{ display: none; }}
    @keyframes kutu-ol {{
        0% {{ min-width: 81px; max-width: 81px; height: 2px; min-height: 2px; padding: 0; border-radius: 2px;
            background: {t["dalga"]}; transform: translate(4px, 32px); }}
        50% {{ min-width: 270px; max-width: 270px; height: 2px; min-height: 2px; padding: 0; border-radius: 2px;
            background: {t["dalga"]}; transform: translate(0, 32px); }}
        100% {{ min-width: 270px; max-width: 270px; height: 46px; min-height: 46px; padding: 10px 18px; border-radius: 24px;
            background: {t["bot"]}; transform: none; }} }}
    /* Sesli okuma */
    [class*="st-key-bot_"], [class*="st-key-insan_"] {{ gap: .15rem; }}
    [class*="st-key-araclar_"] {{ padding: 0 8px; }}
    [class*="st-key-araclar_"] button {{ min-height: 32px; width: 34px; padding: 0; border-radius: 50%; opacity: .6; }}
    [class*="st-key-araclar_"] button:disabled {{ opacity: .25; }}
    [class*="st-key-araclar_"] button:hover:not(:disabled), [class*="st-key-dinle_"][data-ses] button,
    [class*="st-key-kopya_"][data-kopya] button {{ opacity: 1; background: {t["secili"]}; }}
    [class*="st-key-araclar_"] button * {{ color: {t["yazi"]}; }}
    [class*="st-key-araclar_"] [data-testid="stIconMaterial"] {{ font-size: 1.15rem; }}
    [class*="st-key-araclar_"] [data-testid="stCaptionContainer"] {{ margin: 0; line-height: 1; }}
    [class*="st-key-araclar_"] [data-testid="stCaptionContainer"] p {{ margin: 0; line-height: 32px; }}
    [class*="st-key-kopya_"][data-kopya] [data-testid="stIconMaterial"] {{ font-size: 0; }}
    [class*="st-key-kopya_"][data-kopya] [data-testid="stIconMaterial"]::after {{ content: "check"; font-size: 1.25rem; }}
    [class*="st-key-duzen_"]:not(button) textarea {{ background: transparent; color: {t["yazi"]}; caret-color: {t["yazi"]}; }}
    .stApp [data-testid="stTextAreaRootElement"] {{ background: {t["kutu"]}; border-color: {t["vurgu"]}; border-radius: 18px; }}
    .stApp [data-testid="stTextAreaRootElement"] > div {{ background: transparent; }}
    .st-key-duzen_gonder button, .stApp .st-key-duzen_gonder button {{ background: {t["vurgu"]} !important; }}
    .stApp .st-key-duzen_gonder button * {{ color: {t["ok"]}; }}
    .st-key-acik_sohbet {{ background: {t["secili"]}; border-radius: 8px; }}
    .stApp .st-key-acik_sohbet button[kind="tertiary"] {{ background: transparent; }}
    .stApp [class*="st-key-sil_evet"] button > div, .stApp [class*="st-key-sil_hayir"] button > div {{ justify-content: center; }}
    .stApp [data-testid="stChatInput"] textarea {{ padding-right: 44px; }}
    [class*="st-key-sil_"] button {{ opacity: .5; padding: 4px !important; justify-content: center !important; }}
    [class*="st-key-sil_"] button:hover, [class*="st-key-sil_evet"] button, [class*="st-key-sil_hayir"] button {{ opacity: 1; }}
    .stApp [class*="st-key-sil_evet"] button {{ background: #c2404c; border-color: #c2404c; }}
    .stApp [class*="st-key-sil_evet"] button * {{ color: #fff; }}
    .st-key-mik {{ height: 0; margin-top: -1rem; position: relative; }}
    .st-key-mik > div {{ position: absolute; right: 56px; bottom: 26px; width: auto; }}
    .st-key-mik button {{ width: 36px; height: 36px; min-height: 36px; padding: 0; border-radius: 50%; }}
    .stApp .st-key-mik button * {{ color: {t["yazi"]}; font-size: 1.4rem; }}
    .st-key-mik[data-mik] button {{ background: #d9485a; animation: nabiz-mik 1.1s ease-in-out infinite alternate; }}
    .stApp .st-key-mik[data-mik] button * {{ color: #fff; }}
    @keyframes nabiz-mik {{ from {{ box-shadow: 0 0 0 0 rgba(217,72,90,.55); }} to {{ box-shadow: 0 0 0 9px rgba(217,72,90,0); }} }}
    .yzo-bilgi {{ position: fixed; z-index: 999999; left: 50%; bottom: 130px; transform: translateX(-50%); max-width: 90vw;
        padding: 10px 18px; border-radius: 14px; background: #17304f; color: #fff; font: 15px "Source Sans", sans-serif;
        box-shadow: 0 6px 24px rgba(5,10,50,.35); }}
    [class*="st-key-dinle_"][data-ses="hazirlaniyor"] button {{ animation: nabiz .8s ease-in-out infinite alternate; }}
    @keyframes nabiz {{ from {{ opacity: .35; }} to {{ opacity: 1; }} }}
    [class*="st-key-dinle_"][data-ses="caliyor"] [data-testid="stIconMaterial"] {{ font-size: 0; }}
    [class*="st-key-dinle_"][data-ses="caliyor"] [data-testid="stIconMaterial"]::after {{ content: "stop_circle"; font-size: 1.35rem; }}
    .stApp [data-testid="stExpander"] details {{ background: {t["kutu"]}; border-color: {t["cizgi"]}; border-radius: .5rem; }}
    .stApp [data-testid="stExpander"] summary {{ background: transparent; }}
    .stApp [data-testid="stSidebar"] [data-testid="stButtonGroup"] button {{ background: transparent; border-color: {t["cizgi"]}; padding: 4px 6px; }}
    .stApp [data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"] {{ background: {t["vurgu"]}; border-color: {t["vurgu"]}; }}
    .stApp [data-testid="stSidebar"] [data-testid="stButtonGroup"] button[aria-checked="true"] * {{ color: {t["ok"]}; }}
    .stApp [data-testid="stSidebar"] [data-testid="stCheckbox"] label > div:not([data-testid]) {{ background: {t["secili"]}; box-shadow: 0 0 0 1px {t["cizgi"]}; }}
    .stApp [data-testid="stSidebar"] [data-testid="stCheckbox"] label:has(input:checked) > div:not([data-testid]) {{ background: {t["vurgu"]}; }}
    .stApp [data-testid="stSidebar"] [data-testid="stCheckbox"] label:has(input:checked) > div:not([data-testid]) > div {{ background: {t["ok"]}; }}
    @media (prefers-reduced-motion: reduce) {{ [class*="st-key-cevap_dogan"] {{ animation: none; }} }}
    </style>""")


def tema_degistir():
    kayit["mod"] = "Gündüz" if kayit["mod"] == "Gece" else "Gece"


# ---------- Fotoğraf ve belge ----------
def dosya_oku(dosya):
    """Yüklenen dosyayı modele verilebilecek hâle getirir."""
    ad, veri = dosya.name, dosya.getvalue()
    tur = ad.rsplit(".", 1)[-1].lower()
    if len(veri) > DOSYA_SINIRI * 1024 * 1024:
        raise ValueError(f"{ad} çok büyük, en fazla {DOSYA_SINIRI} MB olabilir.")
    try:
        if tur in RESIMLER:
            resim = ImageOps.exif_transpose(Image.open(io.BytesIO(veri))).convert("RGB")
            resim.thumbnail((768, 768))  # küçük resim daha hızlı incelenir
            kutucuk = io.BytesIO()
            resim.save(kutucuk, "JPEG", quality=85)
            return {"tur": "resim", "ad": ad, "veri": kutucuk.getvalue()}
        if tur == "pdf":
            yazi = "\n".join(s.extract_text() or "" for s in pypdf.PdfReader(io.BytesIO(veri)).pages)
        elif tur == "docx":
            belge = docx.Document(io.BytesIO(veri))
            parcalar = [p.text for p in belge.paragraphs]
            for tablo in belge.tables:
                parcalar += [" | ".join(h.text for h in satir.cells) for satir in tablo.rows]
            yazi = "\n".join(parcalar)
        else:
            yazi = veri.decode("utf-8", errors="replace")
    except Exception as hata:
        raise ValueError(f"{ad} açılamadı, dosya bozuk ya da şifreli olabilir.") from hata
    yazi = "\n".join(satir.strip() for satir in yazi.splitlines() if satir.strip())
    if not yazi:
        raise ValueError(f"{ad} içinde yazı bulunamadı. Taranmış belgeyse fotoğraf olarak yükleyin.")
    return {"tur": "belge", "ad": ad, "veri": yazi[:BELGE_SINIRI], "kesildi": len(yazi) > BELGE_SINIRI}


def girdiyi_al(girdi):
    """Soru kutusundan geleni mesaja çevirir."""
    if not girdi:
        return None
    if isinstance(girdi, str):
        return {"role": "user", "content": girdi, "ekler": []}
    try:
        ekler = [dosya_oku(dosya) for dosya in girdi.files]
    except ValueError as hata:
        st.error(str(hata))
        return None
    return {"role": "user", "content": girdi.text or "Bunu kısaca açıkla.", "ekler": ekler}


def uzunluk(mesaj):
    ekler = mesaj.get("ekler", [])
    return len(mesaj["content"]) + sum(len(e["veri"]) if e["tur"] == "belge" else 1000 for e in ekler)


def modele_cevir(mesaj):
    """Mesajı ve eklerini API'nin beklediği biçime sokar."""
    metin, resimler = mesaj["content"], []
    for ek in mesaj.get("ekler", []):
        if ek["tur"] == "belge":
            metin = f"Belge: {ek['ad']}\n{ek['veri']}\n\n{metin}"
        else:
            adres = "data:image/jpeg;base64," + base64.b64encode(ek["veri"]).decode()
            resimler.append({"type": "image_url", "image_url": {"url": adres}})
    icerik = resimler + [{"type": "text", "text": metin}] if resimler else metin
    return {"role": mesaj["role"], "content": icerik}


def mesaj_yaz(mesaj):
    for ek in mesaj.get("ekler", []):
        if ek["tur"] == "resim":
            st.image(ek["veri"], width=240)
        else:
            st.markdown(f":material/description: {ek['ad']}")
            if ek["kesildi"]:
                st.caption("Belge uzun, sadece baş kısmı okundu.")
    if mesaj["content"]:
        st.markdown(mesaj["content"])
    if mesaj.get("hata"):
        st.markdown(f"*{mesaj['hata']}*")


def soru_kutusu(anahtar):
    return girdiyi_al(st.chat_input("Sorunuzu yazınız...", key=anahtar, accept_file="multiple",
                                    file_type=RESIMLER + BELGELER))


# ---------- Sesli okuma ----------
@st.cache_resource
def dil_tanici():
    py3langid.set_languages(list(SESLER))
    return py3langid


def dili_bul(metin, soru=""):
    """Cevabın dilini tanır. Çok kısa cevapta soruya da bakar."""
    if re.search(r"[\u3040-\u30ff]", metin):
        return "ja"
    if len(metin) < 25:
        metin = f"{metin} {soru}"
    return dil_tanici().classify(metin)[0]


@st.cache_data(ttl=86400, show_spinner=False)
def ses_listesi():
    return [(v["ShortName"], v["Locale"], v["Gender"]) for v in asyncio.run(edge_tts.list_voices())]


def ses_sec(dil, kadin):
    ulke, *adlar = SESLER[dil]
    ad = adlar[0 if kadin else 1]
    if ad:
        return f"{ulke}-{ad}Neural"
    cins = "Female" if kadin else "Male"
    return next(v for v, u, c in ses_listesi() if u == ulke and c == cins)


def okunacak_yazi(metin):
    """Yıldız, bağlantı, kod ve emoji gibi okunmayacak şeyleri ayıklar."""
    metin = re.sub(r"```.*?```", " ", metin, flags=re.S)
    metin = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", metin)
    metin = re.sub(r"https?://\S+", " ", metin)
    metin = re.sub(r"^\s*(#+|[-*•]|\|)\s*", "", metin, flags=re.M)
    metin = re.sub(r"[*_`#|~<>]|[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F]", "", metin)
    return re.sub(r"[ \t]+", " ", metin).strip()


def seslendir(metin, soru, ayar):
    """Cevabı ses dosyasına çevirir. Olmazsa tarayıcının kendi sesine bırakır."""
    yazi = okunacak_yazi(metin)
    if not yazi:
        return None
    try:
        dil = dili_bul(yazi, soru)
    except Exception as hata:
        print("Dil tanınamadı, Türkçe sayıldı:", repr(hata), flush=True)
        dil = "tr"
    kadin = ayar["kim"] == "Kadın"
    hiz, incelik = SES_MODLARI[ayar["mod"]]
    sonuc = {"dil": SESLER[dil][0], "kadin": kadin, "hiz": 1 + hiz / 100, "incelik": 1 + incelik / 100}

    async def topla():
        konusma = edge_tts.Communicate(yazi, ses_sec(dil, kadin), rate=f"{hiz:+d}%", pitch=f"{incelik:+d}Hz")
        return b"".join([p["data"] async for p in konusma.stream() if p["type"] == "audio"])

    try:
        veri = asyncio.run(asyncio.wait_for(topla(), timeout=20))
        return sonuc | {"veri": base64.b64encode(veri).decode()}
    except Exception as hata:
        print("Ses hazırlanamadı, tarayıcının sesi kullanılacak:", repr(hata), flush=True)
        return sonuc | {"yazi": yazi}


def sesi_al(mesajlar, sira, ayar):
    """Aynı cevap ikinci kez dinlenince sesi yeniden hazırlamaz."""
    mesaj = mesajlar[sira]
    anahtar = (ayar["kim"], ayar["mod"])
    kutuk = mesaj.setdefault("sesler", {})
    if anahtar not in kutuk:
        ses = seslendir(mesaj["content"], mesajlar[sira - 1]["content"], ayar)
        if not ses or "yazi" in ses:
            return ses  # geçici aksaklık olabilir, saklama
        kutuk[anahtar] = ses
    return kutuk[anahtar]


SES_KODU = r'''
if (!window.yzoSes) {
  const S = window.yzoSes = { sira: null, ses: null };
  const kap = n => document.querySelector(`.st-key-dinle_${n}`);
  const isaret = d => { document.querySelectorAll('[data-ses]').forEach(e => { delete e.dataset.ses; }); if (d && kap(S.sira)) kap(S.sira).dataset.ses = d; };
  S.sus = () => { if (S.ses) { S.ses.onended = null; S.ses.pause(); } speechSynthesis.cancel(); clearInterval(S.saat); S.ses = null; S.sira = null; isaret(); };
  S.basla = (n, v) => {
    S.sus(); S.sira = n; S.saat = setInterval(() => isaret('caliyor'), 250); isaret('caliyor');
    const yedek = () => {
      const u = new SpeechSynthesisUtterance(v.yazi || ''), hepsi = speechSynthesis.getVoices().filter(x => x.lang.replace('_', '-').slice(0, 2) === v.dil.slice(0, 2));
      const ad = v.kadin ? /female|emel|filiz|aria|jenny|zira|katja|hedda|denise|elvira|elsa|nanami|haruka|xiaoxiao|huihui/i : /(^|[^e])male|ahmet|tolga|guy|david|conrad|stefan|henri|alvaro|diego|keita|yunxi|kangkang/i;
      u.lang = v.dil; u.rate = v.hiz; u.pitch = v.incelik; u.voice = hepsi.find(x => ad.test(x.name)) || hepsi[0] || null; u.onend = u.onerror = S.sus; speechSynthesis.speak(u);
    };
    if (!v.veri) return yedek();
    S.ses = new Audio('data:audio/mpeg;base64,' + v.veri); S.ses.onended = S.sus; S.ses.play().catch(e => { console.log('ses', e.name); S.sus(); });
  };
  // Çalarken aynı düğmeye basılırsa susar, sunucuya gitmez
  document.addEventListener('click', e => {
    if (e.target.closest?.('[class*="st-key-ac_"], .st-key-yeni_sohbet')) return S.sus();
    const k = e.target.closest?.('[class*="st-key-dinle_"]'); if (!k) return;
    const n = k.className.match(/st-key-dinle_(\d+)/)[1], ayni = String(S.sira) === n; S.sus();
    if (ayni) { e.stopPropagation(); e.preventDefault(); } else k.dataset.ses = 'hazirlaniyor';
  }, true);
}
if (!window.yzoArac) {
  const A = window.yzoArac = { tani: null };
  const kopyala = y => { // http sayfada da çalışan yol
    const t = document.createElement('textarea'); t.value = y; t.style.cssText = 'position:fixed;top:0;left:-999px'; document.body.append(t); t.select();
    let oldu = false; try { oldu = document.execCommand('copy'); } catch (e) {} t.remove(); return oldu;
  };
  const kutuyaYaz = y => {
    const t = document.querySelector('[data-testid="stChatInput"] textarea'); if (!t) return;
    Object.getOwnPropertyDescriptor(HTMLTextAreaElement.prototype, 'value').set.call(t, y); t.dispatchEvent(new Event('input', { bubbles: true })); return t;
  };
  const mik = d => { const k = document.querySelector('.st-key-mik'); if (k) { if (d) k.dataset.mik = d; else delete k.dataset.mik; } };
  A.bilgi = y => {
    document.querySelector('.yzo-bilgi')?.remove(); const b = document.createElement('div'); b.className = 'yzo-bilgi'; b.textContent = y; document.body.append(b); setTimeout(() => b.remove(), 5000);
  };
  A.kapat = () => { A.tani?.stop(); };
  A.ac = () => {
    const T = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!window.isSecureContext) return A.bilgi('Mikrofon yalnızca https ile açılan sayfada çalışır.');
    if (!T) return A.bilgi('Bu tarayıcı konuşmayı yazıya çeviremiyor. Chrome ile dene.');
    window.yzoSes?.sus();
    const t = A.tani = new T(), once = (document.querySelector('[data-testid="stChatInput"] textarea')?.value || '').trim(); let kesin = '';
    t.lang = A.dil || 'tr-TR'; t.continuous = true; t.interimResults = true;
    t.onresult = e => {
      let ara = ''; for (let i = e.resultIndex; i < e.results.length; i++) { const y = e.results[i][0].transcript; if (e.results[i].isFinal) kesin += y; else ara += y; }
      kutuyaYaz([once, (kesin + ara).trim()].filter(Boolean).join(' '));
    };
    t.onerror = e => { if (e.error === 'not-allowed') A.bilgi('Mikrofona izin verilmedi. Adres çubuğundaki simgeden izin ver.'); else if (e.error === 'no-speech') A.bilgi('Ses duyamadım, tekrar dener misin?'); else if (e.error !== 'aborted') A.bilgi('Konuşma algılanamadı: ' + e.error); };
    t.onend = () => { if (A.tani === t) A.tani = null; mik(); document.querySelector('[data-testid="stChatInput"] textarea')?.focus(); };
    t.start(); mik('dinliyor');
  };
  document.addEventListener('click', e => {
    const m = e.target.closest?.('.st-key-mik button');
    if (m) { e.stopPropagation(); e.preventDefault(); return A.tani ? A.kapat() : A.ac(); }
    const k = e.target.closest?.('[class*="st-key-kopya_"]');
    if (k && e.target.closest('button')) {
      e.stopPropagation(); e.preventDefault();
      const y = k.closest('[class*="st-key-bot_"], [class*="st-key-insan_"]')?.querySelector('[class*="st-key-cevap_"], [class*="st-key-kullanici_"]');
      if (y && kopyala(y.innerText.trim())) { k.dataset.kopya = '1'; setTimeout(() => delete k.dataset.kopya, 1500); }
    }
    if (e.target.closest?.('[data-testid="stChatInputSubmitButton"]')) { A.tani?.abort(); }
  }, true);
  document.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && e.target.matches?.('[data-testid="stChatInput"] textarea')) A.tani?.abort(); }, true);
}
'''


def ses_kur():
    kod, dil = json.dumps(st.query_params["k"]).replace("<", "\\u003c"), MIK_DILLERI[kayit["ses"].get("mik", "TR")]
    st.html(f"<i></i><script>(() => {{{SES_KODU} window.yzoArac.dil = '{dil}';"
            f"document.cookie = 'yzo_k=' + encodeURIComponent({kod}) + '; max-age=31536000; path=/; samesite=lax';}})();</script>",
            unsafe_allow_javascript=True)


def cal(sira, ses):
    """Sesi sayfanın hep aynı köşesine koyar, böylece mesajların sırası kaymaz."""
    if ses:
        veri = json.dumps(ses, ensure_ascii=False).replace("<", "\\u003c")
        no = secrets.token_hex(4)  # her çalışta yeni öğe olsun
        ses_yeri.html(f"<i data-no='{no}'></i><script>window.yzoSes?.basla({sira}, {veri});</script>", unsafe_allow_javascript=True)


def ses_menusu():
    ayar = kayit["ses"]
    with st.expander("Ses", icon=":material/volume_up:"):
        ayar["kim"] = st.segmented_control("Kim okusun?", ["Kadın", "Erkek"], default=ayar["kim"],
                                           required=True, key="ses_kim", width="stretch")
        ayar["mod"] = st.segmented_control("Nasıl okusun?", list(SES_MODLARI), default=ayar["mod"],
                                           required=True, key="ses_mod", width="stretch")
        ayar["mik"] = st.segmented_control("Mikrofon dili", list(MIK_DILLERI), default=ayar.get("mik", "TR"),
                                           required=True, key="ses_mik", width="stretch")
        ayar["oto"] = st.toggle("Cevapları kendiliğinden oku", value=ayar["oto"], key="ses_oto")


def arac(anahtar, simge, **ayarlar):
    st.button("", key=anahtar, type="tertiary", icon=f":material/{simge}:", **ayarlar)


def temiz_yer(anahtar):
    """Önceki ekrandan kalanları gerçekten silen kutu. Kısa bekleme, boşaltmanın tarayıcıya ulaşması için."""
    yer = st.empty()
    time.sleep(0.12)
    return yer.container(key=anahtar)


def cevap_araclari(sohbet, sira):
    """Cevabın altındaki düğmeler: kopyala, dinle, yenile, sürümler arasında gez."""
    mesaj, surumler = sohbet["mesajlar"][sira], sohbet["mesajlar"][sira].get("surumler", [])
    with st.container(key=f"araclar_{sira}", horizontal=True, gap=None, vertical_alignment="center"):
        if mesaj["content"]:
            arac(f"kopya_{sira}", "content_copy")
            arac(f"dinle_{sira}", "volume_up")
        if sira == len(sohbet["mesajlar"]) - 1:
            arac(f"yenile_{sira}", "refresh", on_click=yenile, args=(sohbet,))
        if len(surumler) > 1:
            no = next(n for n, x in enumerate(surumler) if x is mesaj)
            arac(f"onceki_{sira}", "chevron_left", on_click=surum_sec, args=(sohbet, sira, no - 1), disabled=no == 0)
            st.caption(f"{no + 1}/{len(surumler)}", width="content")
            arac(f"sonraki_{sira}", "chevron_right", on_click=surum_sec, args=(sohbet, sira, no + 1),
                 disabled=no == len(surumler) - 1)


def soru_yaz(sohbet, sira):
    """Kullanıcının mesajı, altında kopyala ve düzenle düğmeleriyle."""
    mesaj = sohbet["mesajlar"][sira]
    if st.session_state.get("duzenlenen") == (kayit["aktif"], sira):
        with st.container(key=f"duzen_{sira}"):
            st.text_area("Mesajı düzenle", value=mesaj["content"], key="yeni_metin", label_visibility="collapsed")
            with st.container(horizontal=True, horizontal_alignment="right", gap="small"):
                st.button("Vazgeç", key="duzen_vazgec", on_click=duzenle, args=(None,))
                st.button("Gönder", key="duzen_gonder", on_click=duzeltip_gonder, args=(sohbet, sira))
        return
    with kutu("user", sira):
        mesaj_yaz(mesaj)
    with st.container(key=f"araclar_{sira}", horizontal=True, horizontal_alignment="right", gap=None):
        arac(f"kopya_{sira}", "content_copy")
        arac(f"duzenle_{sira}", "edit", on_click=duzenle, args=(sira,))


def yenile(sohbet):
    """Aynı soruya yeni bir cevap ister, eskisini de saklar."""
    eski, soru = sohbet["mesajlar"][-1], sohbet["mesajlar"][-2]
    if not eski["bitti"]:
        return
    cevap = yeni_cevap()
    cevap["surumler"] = eski.setdefault("surumler", [eski])
    cevap["surumler"].append(cevap)
    sohbet["mesajlar"][-1] = cevap
    uretmeye_basla(cevap, son_mesajlar(sohbet, sohbet["mesajlar"][:-2], soru), sicaklik=1.0)


def surum_sec(sohbet, sira, no):
    sohbet["mesajlar"][sira] = sohbet["mesajlar"][sira]["surumler"][no]


def duzenle(sira):
    st.session_state.duzenlenen = None if sira is None else (kayit["aktif"], sira)


def duzeltip_gonder(sohbet, sira):
    """Mesajı değiştirir, ondan sonrasını siler, bot yeniden cevaplar."""
    metin = st.session_state.yeni_metin.strip()
    if not metin:
        return
    durdur(sohbet["mesajlar"][-1])
    st.session_state.bekleyen = {**sohbet["mesajlar"][sira], "content": metin}
    del sohbet["mesajlar"][sira:]
    st.session_state.duzeltilen = sira
    if sira == 0:
        sohbet["ad"] = ad_bul(metin)
    duzenle(None)


def mikrofon():
    with st.container(key="mik"):
        st.button("", key="mik_dugme", type="tertiary", icon=":material/mic:")


# ---------- Kayıtlar ----------
@st.cache_resource
def tum_kayitlar():
    """Açık kayıtlar bellekte durur, her değişiklikte diske de yazılır."""
    os.makedirs(VERI, exist_ok=True)
    return {"kilit": threading.Lock(), "yazilan": {}, "kayit": {}}


def dosya_yolu(kod):
    return os.path.join(VERI, hashlib.sha256(kod.encode()).hexdigest()[:32] + ".json")


def diske_cevir(mesaj, ic=False):
    sade_hali = {a: b for a, b in mesaj.items() if a not in ("dur", "sesler", "surumler", "ekler", "gorunen")}
    sade_hali["ekler"] = [{**e, "veri": base64.b64encode(e["veri"]).decode()} if e["tur"] == "resim" else e
                          for e in mesaj.get("ekler", [])]
    if not ic and len(mesaj.get("surumler", [])) > 1:
        sade_hali["surumler"] = [diske_cevir(m, True) for m in mesaj["surumler"]]
        sade_hali["secili"] = next(n for n, m in enumerate(mesaj["surumler"]) if m is mesaj)
    return sade_hali


def diskten_cevir(mesaj):
    if mesaj.get("surumler"):
        surumler = [diskten_cevir(m) for m in mesaj["surumler"]]
        for m in surumler:
            m["surumler"] = surumler
        return surumler[mesaj["secili"]]
    for e in mesaj["ekler"]:
        if e["tur"] == "resim":
            e["veri"] = base64.b64decode(e["veri"])
    if mesaj["role"] == "assistant":
        mesaj["dur"] = threading.Event()
        if not mesaj["bitti"]:  # cevap yazılırken sunucu kapanmış
            mesaj["bitti"] = True
            if not mesaj["content"]:
                mesaj["hata"] = "Cevap yarım kaldı, yenileyebilirsiniz."
    return mesaj


def sakla(kod):
    """Kaydı diske yazar. Önce yan dosyaya yazıp sonra yer değiştirir, yarım dosya kalmaz."""
    depo = tum_kayitlar()
    with depo["kilit"]:
        k = depo["kayit"][kod]
        sohbetler = {n: {**x, "mesajlar": [diske_cevir(m) for m in list(x["mesajlar"])]}
                     for n, x in list(k["sohbetler"].items())}
        metin = json.dumps({**k, "sohbetler": sohbetler}, ensure_ascii=False)
        yol, iz = dosya_yolu(kod), hash(metin)
        if depo["yazilan"].get(kod) == iz or (not sohbetler and not os.path.exists(yol)):
            return
        try:
            with open(yol + ".yeni", "w", encoding="utf-8") as d:
                d.write(metin)
            os.replace(yol + ".yeni", yol)
            depo["yazilan"][kod] = iz
        except OSError as hata:
            print("Sohbet diske yazılamadı:", repr(hata), flush=True)


def kaydim():
    """Her ziyaretçinin kendi kaydı. Anahtarı adresteki ?k= değeri, yoksa tarayıcıdaki çerezdir."""
    if not st.query_params.get("k"):
        st.query_params["k"] = unquote(st.context.cookies.get("yzo_k", "")) or secrets.token_urlsafe(9)
    kod, depo = st.query_params["k"], tum_kayitlar()
    if kod not in depo["kayit"]:
        bos = {"sohbetler": {}, "aktif": None, "mod": ACILIS,
               "ses": {"kim": "Kadın", "mod": "Normal", "oto": False, "mik": "TR"}}
        try:
            with open(dosya_yolu(kod), encoding="utf-8") as d:
                bos |= json.load(d)
            for x in bos["sohbetler"].values():
                x["mesajlar"] = [diskten_cevir(m) for m in x["mesajlar"]]
        except FileNotFoundError:
            pass
        except (OSError, ValueError, KeyError) as hata:
            print("Kayıt okunamadı:", repr(hata), flush=True)
        depo["kayit"].setdefault(kod, bos)
    return depo["kayit"][kod]


# ---------- Sohbet ----------
def selam():
    saat = datetime.now(timezone(timedelta(hours=3))).hour
    if 5 <= saat < 12:
        return "Günaydın"
    return "İyi günler" if 12 <= saat < 18 else "İyi akşamlar"


def ad_bul(soru):
    """Sohbetin adı ilk sorudan gelir."""
    soru = " ".join(soru.split())
    if len(soru) <= 40:
        return soru
    return (soru[:40].rsplit(" ", 1)[0] if " " in soru[:40] else soru[:40]) + "…"


def sade(metin):
    return metin.replace("İ", "i").replace("I", "ı").lower()


def son_mesajlar(sohbet, tum, yeni):
    """Hafıza dolunca eskileri tek seferde unutur, her soruda değil."""
    bas = min(sohbet["bas"], len(tum))

    def toplam(b):
        return sum(uzunluk(m) for m in tum[b:])

    if len(tum) - bas > 50 or toplam(bas) + uzunluk(yeni) > 16000:
        while bas < len(tum) and (len(tum) - bas > 20 or toplam(bas) + uzunluk(yeni) > 10000):
            bas += 2
    sohbet["bas"] = bas
    gidecek = []
    for soru, cevap in zip(tum[bas::2], tum[bas + 1 :: 2]):
        if cevap["content"]:  # cevapsız kalan soruları atla
            gidecek += [soru, cevap]
    return [modele_cevir(m) for m in gidecek + [yeni]]


def cevap_uret(mesajlar, sicaklik=None):
    """Modelden gelen cevabı parça parça verir."""
    istek = {
        "messages": [{"role": "system", "content": KURAL}] + mesajlar,
        "max_tokens": 800,
        "stream": True,
    }
    if sicaklik:  # yenilemede farklı cevap çıksın
        istek["temperature"] = sicaklik
    with requests.post(API, json=istek, stream=True, timeout=(10, 300)) as y:
        y.raise_for_status()
        for satir in y.iter_lines():
            satir = satir.decode("utf-8")
            if not satir.startswith("data: "):
                continue
            veri = satir[6:]
            if veri == "[DONE]":
                break
            secenekler = json.loads(veri).get("choices") or [{}]
            parca = secenekler[0].get("delta", {}).get("content")
            if parca:
                yield parca


def kutu(rol, sira):
    return st.container(key=f"{'kullanici' if rol == 'user' else 'bot'}_{sira}")


def yeni_cevap():
    return {"role": "assistant", "content": "", "bitti": False, "dur": threading.Event(), "basladi": time.time()}


def uretmeye_basla(cevap, mesajlar, sicaklik=None):
    threading.Thread(target=arka_planda_oku, args=(mesajlar, cevap, sicaklik, st.query_params["k"]), daemon=True).start()


def arka_planda_oku(mesajlar, cevap, sicaklik, kod):
    """Cevabı ayrı bir kolda toplar: sayfa yenilense ya da başka yere basılsa da kesilmez."""
    try:
        for parca in cevap_uret(mesajlar, sicaklik):
            if cevap["dur"].is_set():
                return
            cevap["content"] += parca
        if not cevap["content"]:
            cevap["hata"] = "Cevap üretilemedi, tekrar dener misiniz?"
    except Exception as hata:
        cevap["hata"] = hata_yazisi(hata)
    finally:
        cevap["bitti"] = True
        sakla(kod)


def durdur(cevap):
    if not cevap["bitti"]:
        cevap["dur"].set()
        cevap["bitti"] = True
        if not cevap["content"]:
            cevap["hata"] = "Cevap durduruldu."


def hata_yazisi(hata):
    if isinstance(hata, requests.HTTPError) and hata.response.status_code == 400:
        return "Bu sohbet ya da dosya bana uzun geldi. Yeni sohbet açıp tekrar deneyin."
    return "Model henüz hazır değil. Bir dakika bekleyip tekrar deneyin."


KELIME = re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]{1,2}|[^\s\u3040-\u30ff\u4e00-\u9fff]+\s*|\s+")


def cevapla(cevap, sira, mesajlar):
    """Önce düşünür (biriktirir), sonra kelime kelime hızlıca yazar. Uzun cevap cümle cümle gelir."""
    yazi_yeri, durum, nabiz = st.empty(), st.empty(), st.empty()
    ses = None
    with durum.container():
        gemi(44, "gemi-dusunen")
    gorunen, yazi = cevap.get("gorunen", 0), None
    if gorunen:
        yazi = yazi_yeri.container(key=f"cevap_{sira}").empty()
        yazi.markdown(cevap["content"][:gorunen])
    while True:
        nabiz.markdown("")  # başka bir düğmeye basıldıysa sayfa burada yenilenir
        bitti, metin, hedef = cevap["bitti"], cevap["content"], gorunen
        if bitti:
            hedef = len(metin)
        elif time.time() - cevap["basladi"] > DUSUNME_SURESI:
            sonlar = [m.end() for m in re.finditer(r"[.!?]\s|[。！？\n]", metin)]
            if sonlar and sonlar[-1] - gorunen > 100:
                hedef = sonlar[-1]
        if bitti and kayit["ses"]["oto"] and metin:  # yazı yazılırken ses hazırlanır
            ses = ThreadPoolExecutor(1).submit(sesi_al, mesajlar, sira, dict(kayit["ses"]))
        if bitti:  # gemi batar, su durulur
            with nabiz.container():
                gemiyi_batir()
            time.sleep(0.9)
        if yazi is None and (bitti or hedef > gorunen):
            # su çizgisi uzayıp cevap kutusuna dönüşür
            yazi = yazi_yeri.container(key=f"cevap_dogan{'_cizgi' if bitti else ''}_{sira}").empty()
            if bitti:
                durum.empty()
                time.sleep(1.0)
        for kelime in KELIME.finditer(metin, gorunen, hedef):
            cevap["gorunen"] = gorunen = kelime.end()
            yazi.markdown(metin[:gorunen])
            if ses and ses.done():
                cal(sira, ses.result())
                ses = None
            time.sleep(1 / KELIME_HIZI)
        if bitti:
            durum.empty()
            break
        time.sleep(0.1)
    if cevap.get("hata"):
        yazi.markdown("\n\n".join(x for x in (cevap["content"], f"*{cevap['hata']}*") if x))
    nabiz.html('<style>[class*="st-key-cevap_dogan"] { min-width: 0 !important; }</style>')  # kısa cevapta kutu yazıya iner
    if ses:
        cal(sira, ses.result())


def sohbet_ac(kimlik):
    kayit["aktif"] = kimlik


def sohbet_sil(kimlik):
    sohbet = kayit["sohbetler"].pop(kimlik, None)
    if sohbet and sohbet["mesajlar"]:
        durdur(sohbet["mesajlar"][-1])
    if kayit["aktif"] == kimlik:
        kayit["aktif"] = None
    st.session_state.silinecek = None


def silmeyi_sor(kimlik):
    st.session_state.silinecek = kimlik


def yan_menu():
    st.subheader(BOT_ADI)
    st.button("Yeni sohbet", key="yeni_sohbet", icon=":material/edit_square:", on_click=sohbet_ac,
              args=(None,), width="stretch")
    aranan = sade(st.text_input("Sohbet ara", placeholder="Sohbet ara",
                                icon=":material/search:", label_visibility="collapsed"))
    ses_menusu()
    st.caption("Sohbetler")
    sirali = sorted(kayit["sohbetler"].items(), key=lambda x: x[1]["zaman"], reverse=True)
    bulunan = 0
    with st.container(key="sohbetler", gap=None):
        for kimlik, sohbet in sirali:
            metin = sohbet["ad"] + " " + " ".join(m["content"] for m in sohbet["mesajlar"])
            if aranan not in sade(metin):
                continue
            bulunan += 1
            acik = kimlik == kayit["aktif"]
            with st.container(key="acik_sohbet" if acik else f"satir_{kimlik}", horizontal=True, gap=None,
                              vertical_alignment="center", wrap=False):
                if st.session_state.get("silinecek") == kimlik:
                    st.button("Sil", key=f"sil_evet_{kimlik}", on_click=sohbet_sil, args=(kimlik,), width="stretch")
                    st.button("Vazgeç", key=f"sil_hayir_{kimlik}", on_click=silmeyi_sor, args=(None,), width="stretch")
                    continue
                st.button(sohbet["ad"], key=f"ac_{kimlik}", type="tertiary",
                          on_click=sohbet_ac, args=(kimlik,), width="stretch")
                st.button("", key=f"sil_{kimlik}", type="tertiary", icon=":material/delete:",
                          on_click=silmeyi_sor, args=(kimlik,))
    bos = st.empty()
    if not bulunan:
        bos.caption("Sonuç bulunamadı." if aranan else "Henüz sohbet yok.")
    st.caption("Model: Gemma 4 E4B (Docker + AWS). Cevaplar hatalı olabilir.")


# ---------- Sayfa ----------
st.set_page_config(page_title=BOT_ADI, page_icon=Image.open(io.BytesIO(base64.b64decode(SEKME_SIMGESI))), initial_sidebar_state="auto")
kayit = kaydim()

with st.sidebar:
    yan_menu()

aktif = kayit["sohbetler"].get(kayit["aktif"])
boya(TEMALAR[kayit["mod"]], aktif["ad"] if aktif else "")
with st.container(key="aygunes"):
    gece_gunduz_anahtari(st.session_state.setdefault("ilk_mod", kayit["mod"]) == "Gece")
    st.button("tema", key="tema", on_click=tema_degistir)
    ses_kur()
    ses_yeri = st.empty()

acilis = st.empty()  # sohbet başlayınca tamamen boşalır
if aktif is None:
    with acilis.container(key="karsilama"):
        st.title(f"{selam()}! {KARSILAMA}", anchor=False)
        soru = soru_kutusu("giris_orta")
        mikrofon()
    if soru:
        kimlik = secrets.token_hex(4)
        kayit["sohbetler"][kimlik] = {
            "ad": ad_bul(soru["content"]), "mesajlar": [], "bas": 0, "zaman": time.time(),
        }
        kayit["aktif"] = kimlik
        st.session_state.bekleyen = soru
        st.rerun()
else:
    acilis.empty()
    yazilan = soru_kutusu("giris_alt")
    with st.bottom:
        mikrofon()
        durdurma = st.empty()
    yeni = st.session_state.pop("bekleyen", None) or yazilan
    if yeni:
        if aktif["mesajlar"]:
            durdur(aktif["mesajlar"][-1])  # önceki cevap sürüyorsa bitir
        cevap = yeni_cevap()
        gidecek = son_mesajlar(aktif, aktif["mesajlar"], yeni)
        aktif["mesajlar"] += [yeni, cevap]
        aktif["zaman"] = time.time()
        uretmeye_basla(cevap, gidecek)
        sakla(st.query_params["k"])

    son = aktif["mesajlar"][-1]
    istenen = next((n for n in range(1, len(aktif["mesajlar"]), 2) if st.session_state.get(f"dinle_{n}")), None)
    if istenen and not son["bitti"]:  # başka cevap yazılırken de dinlenebilir
        cal(istenen, sesi_al(aktif["mesajlar"], istenen, kayit["ses"]))
        istenen = None
    if not son["bitti"]:
        with durdurma.container(key="durdur"):
            st.button("", key="dur", icon=":material/stop:", on_click=durdur, args=(son,))
    for sira, mesaj in enumerate(aktif["mesajlar"]):
        if mesaj["role"] == "user":
            duzeltildi = st.session_state.pop("duzeltilen", None) if st.session_state.get("duzeltilen") == sira else None
            with temiz_yer(f"insan_{sira}") if duzeltildi is not None else st.container(key=f"insan_{sira}"):
                soru_yaz(aktif, sira)
            continue
        uretiliyor = mesaj is son and not son["bitti"]
        if uretiliyor and st.session_state.get("temizlenen") != id(mesaj):
            st.session_state.temizlenen = id(mesaj)
            yer = temiz_yer(f"bot_{sira}")
        else:
            yer = kutu(mesaj["role"], sira)
        if uretiliyor:  # düzenlemeden sonra artık olmayan mesajlar ekranda kalmasın
            for _ in range(st.session_state.get("gorunen_sayi", 0) - sira - 1):
                st.empty()
        else:
            st.session_state.gorunen_sayi = len(aktif["mesajlar"])
        with yer:
            if uretiliyor:
                cevapla(son, sira, aktif["mesajlar"])
                st.session_state.gorunen_sayi = len(aktif["mesajlar"])
            else:
                with st.container(key=f"cevap_{sira}"):
                    mesaj_yaz(mesaj)
            cevap_araclari(aktif, sira)
    durdurma.empty()
    if istenen:
        cal(istenen, sesi_al(aktif["mesajlar"], istenen, kayit["ses"]))
sakla(st.query_params["k"])
