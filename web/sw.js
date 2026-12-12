/* Offline shell only. NMPAS history, tokens and API responses are NEVER cached. */
'use strict';
const VERSION='nmpas-pwa-v12-model-lab-width';
const SHELL=['/','/style.css?v=12','/app.js?v=12','/university-logo.png?v=12','/icons/nmpas-192.png','/icons/nmpas-512.png'];
self.addEventListener('install',event=>{
 event.waitUntil(caches.open(VERSION).then(cache=>cache.addAll(SHELL)).then(()=>self.skipWaiting()));
});
self.addEventListener('activate',event=>{
 event.waitUntil(caches.keys().then(keys=>Promise.all(keys.filter(k=>k.startsWith('nmpas-pwa-')&&k!==VERSION).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));
});
self.addEventListener('fetch',event=>{
 const request=event.request;
 if(request.method!=='GET'||new URL(request.url).origin!==self.location.origin)return;
 const url=new URL(request.url);
 if(url.pathname.startsWith('/api/')||url.pathname==='/manifest.webmanifest'||url.pathname==='/sw.js')return;
 if(request.mode==='navigate'){
  event.respondWith(fetch(request).catch(()=>caches.match('/')));
  return;
 }
 if(SHELL.includes(url.pathname+url.search)){
  event.respondWith(fetch(request).then(response=>{if(response.ok){const copy=response.clone();caches.open(VERSION).then(cache=>cache.put(url.pathname+url.search,copy));}return response;}).catch(()=>caches.match(url.pathname+url.search)));
 }
});
