"""Page de relecture locale : on regarde le reel, on sélectionne un passage et on laisse une
note (changer, couper, garder, question). Les notes vont dans review.json, que Claude applique."""
from __future__ import annotations

import json
import os
import re
import threading
import time
import uuid
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .util import ecrire_json, info, lire_json

PAGE = r"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Relecture — __TITRE__</title><style>
:root{--f:#111114;--c:#1b1b20;--b:#2a2a31;--t:#ececf1;--g:#9a9aa6;--a:#ff7a45}
*{box-sizing:border-box}body{margin:0;background:var(--f);color:var(--t);font:15px/1.45 -apple-system,system-ui,sans-serif}
.app{display:grid;grid-template-columns:minmax(300px,420px) 1fr;gap:28px;max-width:1200px;margin:24px auto;padding:0 20px}
video{width:100%;aspect-ratio:9/16;background:#000;border-radius:18px;display:block}
h1{font-size:20px;margin:0 0 4px}.sub{color:var(--g);margin:0 0 18px}
.tl{position:relative;height:46px;background:var(--c);border:1px solid var(--b);border-radius:10px;margin:14px 0;cursor:pointer}
.tl .sel{position:absolute;top:0;bottom:0;background:#ff7a4533;border-left:2px solid var(--a);border-right:2px solid var(--a)}
.tl .mk{position:absolute;top:6px;bottom:6px;border-radius:4px;opacity:.85}.tl .ph{position:absolute;top:-4px;bottom:-4px;width:2px;background:#fff}
.row{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin:10px 0}
button,select,textarea{font:inherit;color:var(--t);background:var(--c);border:1px solid var(--b);border-radius:10px;padding:9px 13px}
button{cursor:pointer}button.p{background:var(--a);border-color:var(--a);color:#111;font-weight:700}
textarea{width:100%;min-height:80px;resize:vertical}.t{font-variant-numeric:tabular-nums;color:var(--g)}
.n{background:var(--c);border:1px solid var(--b);border-radius:12px;padding:12px 14px;margin:8px 0;display:flex;gap:12px;align-items:flex-start}
.n .k{font-size:12px;font-weight:700;padding:3px 8px;border-radius:999px;white-space:nowrap}.n p{margin:2px 0 0}.n .x{margin-left:auto;padding:4px 9px}
.fait{opacity:.45}.vide{color:var(--g)}
@media(max-width:820px){.app{grid-template-columns:1fr}}
</style></head><body><div class="app"><div><video id="v" src="/video" controls playsinline></video></div><div>
<h1>Review of “__TITRE__”</h1><p class="sub">Select a passage, pick an action and write your note. Claude will apply everything in the next version.</p>
<div class="tl" id="tl"><div class="sel" id="sel"></div><div class="ph" id="ph"></div></div>
<div class="row"><button id="bd">⟦ Start here</button><button id="bf">End here ⟧</button><span class="t" id="lab">No passage selected</span></div>
<div class="row"><select id="ty"><option value="changer">✎ Change</option><option value="couper">✂ Cut</option><option value="garder">♥ Keep</option><option value="question">? Question</option></select></div>
<textarea id="tx" placeholder="E.g. the text covers my face, move it up / remove this sentence / more zoom here…"></textarea>
<div class="row"><button class="p" id="add">Add note</button><span class="t" id="ok"></span></div>
<h1 style="margin-top:26px">Notes</h1><div id="liste"></div></div></div>
<script>
const v=document.getElementById('v'),tl=document.getElementById('tl'),sel=document.getElementById('sel'),ph=document.getElementById('ph');
let a=null,b=null,notes=[];const C={changer:'#ffb020',couper:'#ff4d5e',garder:'#3ddc84',question:'#5aa9ff'};
const L={changer:'Change',couper:'Cut',garder:'Keep',question:'Question'};
const f=s=>{s=Math.max(0,s);const m=Math.floor(s/60);return m+':'+(s%60).toFixed(1).padStart(4,'0')};
function dessine(){const d=v.duration||1;ph.style.left=(v.currentTime/d*100)+'%';
 if(a!=null){const x=a,y=b??v.currentTime;sel.style.left=(Math.min(x,y)/d*100)+'%';sel.style.width=(Math.abs(y-x)/d*100)+'%';
 document.getElementById('lab').textContent=f(Math.min(x,y))+' → '+f(Math.max(x,y));}else{sel.style.width=0}
 requestAnimationFrame(dessine)}
requestAnimationFrame(dessine);
tl.onclick=e=>{const r=tl.getBoundingClientRect();v.currentTime=(e.clientX-r.left)/r.width*(v.duration||0)};
document.getElementById('bd').onclick=()=>{a=v.currentTime;b=null};document.getElementById('bf').onclick=()=>{if(a==null)a=0;b=v.currentTime};
async function charge(){notes=await (await fetch('/notes')).json();rend()}
function rend(){tl.querySelectorAll('.mk').forEach(x=>x.remove());const d=v.duration||1;
 for(const n of notes){const m=document.createElement('div');m.className='mk';m.style.left=(n.debut/d*100)+'%';m.style.width=Math.max(.6,(n.fin-n.debut)/d*100)+'%';m.style.background=C[n.type];tl.appendChild(m)}
 const li=document.getElementById('liste');li.innerHTML=notes.length?'':'<p class="vide">No notes yet.</p>';
 for(const n of notes){const e=document.createElement('div');e.className='n'+(n.statut==='fait'?' fait':'');
  e.innerHTML=`<span class="k" style="background:${C[n.type]}33;color:${C[n.type]}">${L[n.type]}</span><div><span class="t">${f(n.debut)} → ${f(n.fin)}${n.statut==='fait'?' · applied':''}</span><p></p></div><button class="x">✕</button>`;
  e.querySelector('p').textContent=n.texte;e.querySelector('.t').onclick=()=>{v.currentTime=n.debut;v.play()};
  e.querySelector('.x').onclick=async()=>{await fetch('/notes/'+n.id,{method:'DELETE'});charge()};li.appendChild(e)}}
document.getElementById('add').onclick=async()=>{const t=document.getElementById('tx').value.trim();if(!t&&document.getElementById('ty').value!=='couper'&&document.getElementById('ty').value!=='garder')return;
 const x=a??v.currentTime,y=b??Math.min((v.duration||0),x+2);
 await fetch('/notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({debut:+Math.min(x,y).toFixed(2),fin:+Math.max(x,y).toFixed(2),type:document.getElementById('ty').value,texte:t})});
 document.getElementById('tx').value='';a=b=null;document.getElementById('ok').textContent='Note added ✓';setTimeout(()=>document.getElementById('ok').textContent='',1500);charge()};
v.addEventListener('loadedmetadata',rend);charge();
</script></body></html>"""


def _notes_path(projet: Path) -> Path:
    return projet / "review.json"


def lire_notes(projet: Path) -> list[dict]:
    return lire_json(_notes_path(projet), {"notes": []}).get("notes", [])


def ecrire_notes(projet: Path, notes: list[dict]):
    ecrire_json(_notes_path(projet), {"notes": notes})


def servir(projet: Path, video: Path, port: int = 4700, ouvrir: bool = True):
    titre = projet.name

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, data, code=200):
            b = json.dumps(data, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                b = PAGE.replace("__TITRE__", titre).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif self.path.startswith("/video"):
                taille = video.stat().st_size
                debut, fin = 0, taille - 1
                rg = self.headers.get("Range")
                if rg:
                    m = re.match(r"bytes=(\d*)-(\d*)", rg)
                    if m:
                        debut = int(m.group(1) or 0)
                        fin = int(m.group(2) or taille - 1)
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {debut}-{fin}/{taille}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(fin - debut + 1))
                self.end_headers()
                with open(video, "rb") as f:
                    f.seek(debut)
                    reste = fin - debut + 1
                    while reste > 0:
                        bloc = f.read(min(1 << 16, reste))
                        if not bloc:
                            break
                        try:
                            self.wfile.write(bloc)
                        except (BrokenPipeError, ConnectionResetError):
                            break
                        reste -= len(bloc)
            elif self.path == "/notes":
                self._json(lire_notes(projet))
            else:
                self._json({"erreur": "introuvable"}, 404)

        def do_POST(self):
            if self.path == "/notes":
                n = int(self.headers.get("Content-Length", 0))
                d = json.loads(self.rfile.read(n) or b"{}")
                notes = lire_notes(projet)
                notes.append({"id": uuid.uuid4().hex[:8], "debut": float(d.get("debut", 0)), "fin": float(d.get("fin", 0)),
                              "type": d.get("type", "changer"), "texte": d.get("texte", ""), "statut": "a_faire",
                              "cree": time.strftime("%Y-%m-%d %H:%M")})
                ecrire_notes(projet, notes)
                self._json({"ok": True})

        def do_DELETE(self):
            if self.path.startswith("/notes/"):
                nid = self.path.split("/")[-1]
                ecrire_notes(projet, [n for n in lire_notes(projet) if n["id"] != nid])
                self._json({"ok": True})

    srv = ThreadingHTTPServer(("127.0.0.1", port), H)
    url = f"http://127.0.0.1:{port}/"
    info(f"Review page: {url}  (Ctrl+C to stop)")
    if ouvrir:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
