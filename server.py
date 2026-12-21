#!/usr/bin/env python3
# Buzzer Quiz Online - server multi-stanza per hosting (market)
# Python 3, solo libreria standard, nessuna dipendenza.
# Avvio locale:  python3 server.py        (porta 8765)
# Su hosting:    la porta arriva dalla variabile PORT.
# Molte partite contemporanee: chi crea sceglie il nome della
# partita (solo maiuscole e numeri), gli altri entrano con quel nome.
# Logica di gioco identica alla versione PC approvata da Leo.
import base64, json, os, re, threading, time, uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

PORT = int(os.environ.get("PORT", "8765"))
ROOM_TTL = int(os.environ.get("ROOM_TTL_SECONDS", "7200"))   # stanze inattive: 2 ore
MAX_ROOMS = int(os.environ.get("MAX_ROOMS", "1000"))
MAX_PLAYERS = 8                      # uno per colore
MAX_BODY = 16384                     # byte massimi per richiesta
COLORS = ["#e63946", "#2ec4b6", "#ffd166", "#4361ee",
          "#9b5de5", "#f15bb5", "#00bbf9", "#80ed99"]
LOCK = threading.RLock()  # dispatch e handle lo prendono in cascata
ROOMS = {}       # nome partita -> {"code","state","created","last_active"}
JOIN_FAILS = {}  # ip -> [tentativi sbagliati, bloccato_fino_a]

def validate_room_name(raw):
    """Ritorna (nome, None) se valido, altrimenti (None, messaggio).
    Regola: solo lettere maiuscole A-Z e numeri 0-9, 3-16 caratteri.
    Le minuscole vengono convertite in maiuscole automaticamente."""
    name = str(raw or "").strip().upper()
    if not name:
        return None, "Il nome della partita non puo essere vuoto"
    if not re.fullmatch(r"[A-Z0-9]+", name):
        return None, ("Nome non valido: usa solo maiuscole e numeri, "
                      "senza spazi, trattini o caratteri speciali")
    if not 3 <= len(name) <= 16:
        return None, "Nome non valido: deve avere da 3 a 16 caratteri"
    return name, None

def norm_code(c):
    return str(c or "").strip().upper()

def cleanup_rooms(now=None):
    """Rimuove le stanze inattive da piu di ROOM_TTL secondi."""
    now = now or time.time()
    dead = [c for c, r in ROOMS.items() if now - r["last_active"] > ROOM_TTL]
    for c in dead:
        del ROOMS[c]
    return len(dead)

def cleanup_loop():
    while True:
        time.sleep(300)
        with LOCK:
            cleanup_rooms()

def fresh_state():
    return {
        "phase": "lobby",  # lobby | playing | closing | finished
        "players": {},     # id -> {name,color,score,ready,close_ok}
        "round": 1,
        "buzzed_by": None,
        "buzz_id": 0,
        "point_id": 0,  # cresce a ogni punto assegnato (innesco suoni punto)
        "point_winner_id": None,    # chi ha fatto l'ultimo punto
        "point_winner_name": None,
        "judged": None,    # None | "correct" | "wrong"
        "judge_points": 0,
        "judge_votes": {},  # player_id -> True (esatta) / False (sbagliata)
        "last_result": "",
        "history": [],     # {round, player, result, points}
        "proposal": None,  # {proposer,target,new_score,approvals:[ids]}
        "end_proposal": None,  # {choice:"new"|"resume",proposer,approvals:[ids]}
    }


def ranking(S):
    return sorted(S["players"].items(), key=lambda kv: -kv[1]["score"])

def public_state(S, pid, room_code):
    if pid not in S["players"]:
        # Chi non e ancora entrato vede solo il minimo per la schermata
        # d'ingresso (colori occupati), niente nomi/punteggi.
        return {"phase": S["phase"], "players": [], "round": S["round"],
                "buzzed_by": None, "buzz_id": 0, "point_id": 0, "buzzed_name": None,
                "point_winner_id": None, "point_winner_name": None,
                "judged": None, "judge_points": 0, "judge_votes": {},
                "taken_colors": [p["color"] for p in S["players"].values()],
                "last_result": "", "history": [], "proposal": None, "end_proposal": None,
                "winner": None, "me": None, "room_code": room_code, "need_code": True}
    players = []
    for i, (id_, p) in enumerate(ranking(S)):
        players.append({"id": id_, "name": p["name"], "color": p["color"],
                        "score": p["score"], "ready": p["ready"],
                        "close_ok": p["close_ok"], "position": i + 1})
    prop = None
    if S["proposal"]:
        pr = S["proposal"]
        prop = {"proposer": pr["proposer"], "target": pr["target"],
                "new_score": pr["new_score"], "approvals": pr["approvals"],
                "proposer_name": S["players"].get(pr["proposer"], {}).get("name", "?"),
                "target_name": S["players"].get(pr["target"], {}).get("name", "?"),
                "old_score": S["players"].get(pr["target"], {}).get("score", 0)}
    end_prop = None
    if S["end_proposal"]:
        ep = S["end_proposal"]
        end_prop = {"choice": ep["choice"], "proposer": ep["proposer"],
                    "approvals": ep["approvals"],
                    "proposer_name": S["players"].get(ep["proposer"], {}).get("name", "?")}
    winner = None
    if S["phase"] == "finished" and players:
        winner = players[0]
    return {"phase": S["phase"], "players": players, "round": S["round"],
            "buzzed_by": S["buzzed_by"], "buzz_id": S["buzz_id"], "point_id": S["point_id"],
            "point_winner_id": S["point_winner_id"], "point_winner_name": S["point_winner_name"],
            "buzzed_name": S["players"].get(S["buzzed_by"], {}).get("name") if S["buzzed_by"] else None,
            "judged": S["judged"], "judge_points": S["judge_points"],
            "judge_votes": dict(S["judge_votes"]),
            "taken_colors": [p["color"] for p in S["players"].values()],
            "last_result": S["last_result"], "history": S["history"],
            "proposal": prop, "end_proposal": end_prop, "winner": winner, "me": pid,
            "room_code": room_code, "need_code": False}

def err(msg):
    return {"ok": False, "error": msg}

def apply_new_game(S):
    # Stessi giocatori, nomi e colori; punteggi, cronologia e round
    # azzerati; si torna in sala d'attesa e si riparte con OK unanime.
    keep = {i: {"name": p["name"], "color": p["color"], "score": 0,
                "ready": False, "close_ok": False} for i, p in S["players"].items()}
    keep_point = S["point_id"]  # contatore monotono: niente suoni retroattivi
    S.clear(); S.update(fresh_state()); S["players"] = keep; S["point_id"] = keep_point

def apply_resume_game(S):
    # Si continua la partita precedente: punteggi e cronologia restano.
    S["phase"] = "playing"
    S["end_proposal"] = None
    for p in S["players"].values():
        p["close_ok"] = False
    if S["buzzed_by"]:
        # L'ultimo round era gia iniziato: si riparte dal successivo.
        S["round"] += 1
        S["buzzed_by"] = None
        S["point_winner_id"] = None
        S["point_winner_name"] = None
        S["judged"] = None
        S["judge_points"] = 0
        S["judge_votes"] = {}
    S["last_result"] = "Si riprende la partita! Round " + str(S["round"]) + ": pronti al pulsante!"

def handle(room, action, data, client_ip=""):
    pid = data.get("player_id")
    S = room["state"]
    with LOCK:
        room["last_active"] = time.time()
        if action == "join":
            name = re.sub(r"[\x00-\x1f\x7f]", "", str(data.get("name") or "")).strip()[:24]
            color = str(data.get("color") or "")
            if not name:
                return err("Inserisci un nome")
            if color not in COLORS:
                return err("Colore non valido, scegline uno dalla lista")
            if len(S["players"]) >= MAX_PLAYERS:
                return err("Partita piena, massimo " + str(MAX_PLAYERS) + " giocatori")
            if any(p["name"].lower() == name.lower() for p in S["players"].values()):
                return err("Nome gia usato, scegline un altro")
            if any(p["color"].lower() == color.lower() for p in S["players"].values()):
                return err("Colore già preso, scegline un altro")
            pid = uuid.uuid4().hex[:12]
            S["players"][pid] = {"name": name, "color": color, "score": 0,
                                 "ready": False, "close_ok": False}
            return {"ok": True, "player_id": pid, "room": room["code"],
                    "state": public_state(S, pid, room["code"])}
        if pid not in S["players"]:
            return err("Giocatore non trovato, rientra con il tuo nome")
        me = S["players"][pid]
        if action == "ready":
            me["ready"] = bool(data.get("ok", True))
            if S["phase"] == "lobby" and len(S["players"]) >= 2 and all(p["ready"] for p in S["players"].values()):
                S["phase"] = "playing"
        elif action == "buzz":
            if S["phase"] != "playing":
                return err("La partita non e in corso")
            if S["buzzed_by"]:
                return err("Troppo tardi, si e gia prenotato un altro")
            S["buzzed_by"] = pid
            S["buzz_id"] += 1
            S["point_winner_id"] = None
            S["point_winner_name"] = None
            S["judged"] = None
            S["judge_votes"] = {}
            S["last_result"] = me["name"] + " si e prenotato!"
        elif action == "judge":
            if not S["buzzed_by"]:
                return err("Nessuno si e prenotato")
            if pid == S["buzzed_by"]:
                return err("Chi ha risposto non puo giudicarsi da solo")
            if S["judged"]:
                return err("Risposta gia giudicata")
            # Voto: tutti gli altri devono cliccare la stessa opzione.
            # Voti misti = attesa; si puo cambiare voto prima dell'unanimita.
            S["judge_votes"][pid] = bool(data.get("correct"))
            others = [i for i in S["players"] if i != S["buzzed_by"]]
            if others and all(i in S["judge_votes"] for i in others):
                votes = [S["judge_votes"][i] for i in others]
                if all(votes) or not any(votes):
                    correct = all(votes)
                    points = 1 if correct else 0
                    S["judged"] = "correct" if correct else "wrong"
                    S["judge_points"] = points
                    if correct:
                        S["players"][S["buzzed_by"]]["score"] += 1
                        S["point_id"] += 1  # evento punto, una volta sola
                        # Chi ha fatto il punto: sul suo telefono tada e
                        # "Hai vinto tu", sugli altri suono di delusione.
                        S["point_winner_id"] = S["buzzed_by"]
                        S["point_winner_name"] = S["players"][S["buzzed_by"]]["name"]
                    name = S["players"][S["buzzed_by"]]["name"]
                    S["last_result"] = (name + ": risposta ESATTA, +1 punto!") if correct else (name + ": risposta SBAGLIATA, 0 punti.")
                    S["history"].append({"round": S["round"], "player": name,
                                         "result": "ESATTA" if correct else "SBAGLIATA",
                                         "points": points})
        elif action == "next_round":
            if S["phase"] != "playing":
                return err("La partita non e in corso")
            if not S["buzzed_by"]:
                return err("Prima qualcuno deve schiacciare il bottone rosso")
            if not S["judged"]:
                return err("Prima giudicate la risposta, poi prossimo round")
            S["round"] += 1
            S["buzzed_by"] = None
            S["point_winner_id"] = None
            S["point_winner_name"] = None
            S["judged"] = None
            S["judge_points"] = 0
            S["judge_votes"] = {}
            S["last_result"] = "Round " + str(S["round"]) + ": pronti al pulsante!"
        elif action == "propose_score":
            if S["proposal"]:
                return err("C e gia una proposta in attesa")
            target = data.get("target_id")
            if target not in S["players"]:
                return err("Giocatore non trovato")
            try:
                new_score = max(-999, min(9999, int(data.get("new_score"))))
            except (TypeError, ValueError):
                return err("Punteggio non valido")
            others = [i for i in S["players"] if i != pid]
            if not others:
                S["players"][target]["score"] = new_score
            else:
                S["proposal"] = {"proposer": pid, "target": target,
                                 "new_score": new_score, "approvals": []}
        elif action == "vote_proposal":
            pr = S["proposal"]
            if not pr:
                return err("Nessuna proposta in attesa")
            if pid == pr["proposer"]:
                return err("Chi propone non vota: usa Annulla proposta")
            if not data.get("approve"):
                S["last_result"] = "Proposta di modifica punteggio rifiutata da " + me["name"] + "."
                S["proposal"] = None
            else:
                if pid not in pr["approvals"]:
                    pr["approvals"].append(pid)
                others = [i for i in S["players"] if i != pr["proposer"]]
                if all(i in pr["approvals"] for i in others):
                    S["players"][pr["target"]]["score"] = pr["new_score"]
                    S["last_result"] = "Punteggio aggiornato per " + S["players"][pr["target"]]["name"] + ": " + str(pr["new_score"]) + " punti."
                    S["proposal"] = None
        elif action == "cancel_proposal":
            if not S["proposal"] or S["proposal"]["proposer"] != pid:
                return err("Solo chi ha proposto puo annullare")
            S["proposal"] = None
        elif action == "start_close":
            if S["phase"] != "playing":
                return err("La partita non e in corso")
            S["phase"] = "closing"
            for p in S["players"].values():
                p["close_ok"] = False
            me["close_ok"] = True
        elif action == "cancel_close":
            if S["phase"] == "closing":
                S["phase"] = "playing"
                for p in S["players"].values():
                    p["close_ok"] = False
        elif action == "close_ok":
            if S["phase"] != "closing":
                return err("Chiusura non in corso")
            me["close_ok"] = bool(data.get("ok", True))
            if all(p["close_ok"] for p in S["players"].values()):
                S["phase"] = "finished"
        elif action == "propose_end":
            # Fine partita: uno propone Nuovo gioco o Riprendi, la
            # scelta vale per tutti solo con conferma unanime.
            if S["phase"] != "finished":
                return err("La partita non e finita")
            if S["end_proposal"]:
                return err("C e gia una scelta in attesa di conferma")
            choice = data.get("choice")
            if choice not in ("new", "resume"):
                return err("Scelta non valida")
            others = [i for i in S["players"] if i != pid]
            if not others:
                apply_new_game(S) if choice == "new" else apply_resume_game(S)
            else:
                S["end_proposal"] = {"choice": choice, "proposer": pid, "approvals": []}
        elif action == "vote_end":
            ep = S["end_proposal"]
            if not ep:
                return err("Nessuna scelta in attesa")
            if pid == ep["proposer"]:
                return err("Chi propone non vota: usa Annulla")
            if not data.get("approve"):
                S["end_proposal"] = None
            else:
                if pid not in ep["approvals"]:
                    ep["approvals"].append(pid)
                others = [i for i in S["players"] if i != ep["proposer"]]
                if all(i in ep["approvals"] for i in others):
                    apply_new_game(S) if ep["choice"] == "new" else apply_resume_game(S)
        elif action == "cancel_end":
            if not S["end_proposal"] or S["end_proposal"]["proposer"] != pid:
                return err("Solo chi ha proposto puo annullare")
            S["end_proposal"] = None
        elif action == "new_game":
            if S["phase"] != "finished":
                return err("La partita non e finita")
            apply_new_game(S)
        else:
            return err("Azione sconosciuta")
        return {"ok": True, "state": public_state(S, pid, room["code"])}


def rate_limited(client_ip):
    fails, blocked_until = JOIN_FAILS.get(client_ip, [0, 0])
    return time.time() < blocked_until

def note_fail(client_ip):
    fails, _ = JOIN_FAILS.get(client_ip, [0, 0])
    fails += 1
    JOIN_FAILS[client_ip] = [fails, time.time() + 300 if fails >= 8 else 0]

def dispatch(action, data, client_ip=""):
    """Crea/entra in una stanza, poi delega la logica di gioco."""
    if not isinstance(data, dict):
        return err("Richiesta non valida")
    code = norm_code(data.get("room") or data.get("code"))
    with LOCK:
        cleanup_rooms()
        if action == "create":
            name, problem = validate_room_name(code)
            if problem:
                return err(problem)
            if name in ROOMS:
                return err("Nome già preso, scegline un altro")
            if len(ROOMS) >= MAX_ROOMS:
                return err("Server pieno, riprova tra qualche minuto")
            room = {"code": name, "state": fresh_state(),
                    "created": time.time(), "last_active": time.time()}
            ROOMS[name] = room
            result = handle(room, "join", data, client_ip)
            if not result.get("ok"):
                del ROOMS[name]  # creazione fallita: niente stanza vuota
            return result
        room = ROOMS.get(code)
        if action == "join":
            if rate_limited(client_ip):
                return err("Troppi tentativi sbagliati, riprova tra qualche minuto")
            if room is None:
                note_fail(client_ip)
                return err("Partita non trovata, controlla il nome (solo maiuscole e numeri)")
            JOIN_FAILS.pop(client_ip, None)
            return handle(room, "join", data, client_ip)
        if room is None:
            return {"ok": False, "room_missing": True,
                    "error": "Questa partita non esiste piu, creane una nuova o rientra"}
        return handle(room, action, data, client_ip)

def state_for(code, pid):
    with LOCK:
        cleanup_rooms()
        room = ROOMS.get(norm_code(code))
        if room is None:
            return {"ok": False, "room_missing": True, "phase": "lobby",
                    "players": [], "taken_colors": [], "me": None}
        room["last_active"] = time.time()
        return public_state(room["state"], pid, room["code"])

HTML = r"""<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1, user-scalable=no">
<title>Buzzer Quiz</title>
<meta name="theme-color" content="#14142b">
<link rel="manifest" href="/manifest.webmanifest">
<link rel="icon" href="/icon-192.png">
<link rel="apple-touch-icon" href="/icon-192.png">
<style>
*{box-sizing:border-box;font-family:system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
body{margin:0;background:#14142b;color:#fff;min-height:100vh}
#strip{position:sticky;top:0;z-index:10;background:#1e1e3f;padding:10px 14px;border-bottom:3px solid #ffd166;display:none}
#strip .me{display:flex;justify-content:space-between;align-items:center}
#strip .score{font-size:42px;font-weight:800;line-height:1}
#strip .rank{font-size:14px;opacity:.9;margin-top:4px}
main{padding:16px;max-width:560px;margin:0 auto}
h1{text-align:center;color:#ffd166}
input,button{font-size:18px;border-radius:12px;border:0;padding:14px}
input{width:100%;margin:8px 0}
.colors{display:flex;gap:10px;justify-content:center;margin:12px 0;flex-wrap:wrap}
.colors button{width:48px;height:48px;border-radius:50%;padding:0;border:4px solid transparent}
.colors button.sel{border-color:#fff}
.btn{background:#ffd166;color:#14142b;font-weight:700;width:100%;margin:8px 0;cursor:pointer}
.btn.green{background:#2ec4b6;color:#fff}.btn.red{background:#e63946;color:#fff}
.btn.grey{background:#3a3a5e;color:#fff}.btn:disabled{opacity:.45}
.card{background:#23234a;border-radius:16px;padding:14px;margin:12px 0}
.player{display:flex;justify-content:space-between;align-items:center;padding:8px 0;border-bottom:1px solid #34345e}
.dot{width:18px;height:18px;border-radius:50%;display:inline-block;vertical-align:middle;margin-right:8px}
#buzz{width:230px;height:230px;border-radius:50%;background:radial-gradient(circle at 35% 30%,#ff8fa3,#e63946 65%);color:#fff;font-size:34px;font-weight:900;display:block;margin:24px auto;box-shadow:0 10px 0 #8d1d2c;cursor:pointer}
#buzz:active{transform:translateY(6px);box-shadow:0 4px 0 #8d1d2c}
#buzz:disabled{background:#555;box-shadow:0 10px 0 #333}
.big{text-align:center;font-size:24px;font-weight:700}
.judge{display:flex;gap:8px}.judge button{flex:1}
.proposal{background:#5e4b00;border:2px solid #ffd166}
.winbanner{background:linear-gradient(135deg,#ffd166,#f4a261);color:#14142b;border-radius:16px;padding:18px 14px;margin:12px 0;text-align:center;font-size:30px;font-weight:900}
.pointbanner{background:#23234a;border:2px solid #ffd166;border-radius:16px;padding:14px;margin:12px 0;text-align:center;font-size:24px;font-weight:800}
.small{font-size:14px;opacity:.85}
canvas#confetti{position:fixed;inset:0;pointer-events:none}
</style></head><body>
<div id="strip"></div><main id="app"><h1>🔔 Buzzer Quiz</h1><p style="text-align:center">Caricamento…</p></main><canvas id="confetti"></canvas>
<script>
// Se qualcosa va storto nel programma, mostra un messaggio invece
// di lasciare la pagina vuota (utile per capire il problema).
window.addEventListener('error',function(e){
 var app=document.getElementById('app');
 if(app&&!window.__bqRendered){
  app.innerHTML='<h1>🔔 Buzzer Quiz</h1><div class="card"><p class="big">Ops, qualcosa non ha funzionato.</p>'+
  '<p>Prova a ricaricare la pagina. Se continua, fai uno screenshot di questo messaggio e mandalo a Leo.</p>'+
  '<p class="small">'+(e.message||'Errore sconosciuto')+'</p></div>';
 }});
</script>
<script>
let me=localStorage.getItem('bq_id')||null, myName=localStorage.getItem('bq_name')||'', myCode=localStorage.getItem('bq_room')||'', myColor='#e63946', st=null, lastBuzz=0, lastPoint=null, audio=null;
const COLORS=['#e63946','#2ec4b6','#ffd166','#4361ee','#9b5de5','#f15bb5','#00bbf9','#80ed99'];
function beep(){try{audio=audio||new (window.AudioContext||window.webkitAudioContext)();
 const t=audio.currentTime,o=audio.createOscillator(),g=audio.createGain();
 o.type='sine';o.frequency.setValueAtTime(880,t);o.frequency.setValueAtTime(1320,t+0.15);
 g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.5,t+0.05);
 g.gain.setValueAtTime(0.5,t+1.1);g.gain.exponentialRampToValueAtTime(0.001,t+1.5);
 o.connect(g).connect(audio.destination);o.start(t);o.stop(t+1.55);}catch(e){}}

function tada(){try{audio=audio||new (window.AudioContext||window.webkitAudioContext)();
 if(audio.state==='suspended')audio.resume();
 // Fanfara originale in stile tada: note ascendenti e accordo finale.
 const notes=[[523.25,0,0.16],[659.25,0.14,0.16],[783.99,0.28,0.16],[1046.5,0.42,0.55],
              [659.25,0.42,0.55],[783.99,0.42,0.55],[1318.5,0.42,0.55]];
 notes.forEach(function(n){const t=audio.currentTime+n[1],o=audio.createOscillator(),g=audio.createGain();
  o.type='triangle';o.frequency.value=n[0];
  g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.35,t+0.03);
  g.gain.setValueAtTime(0.35,t+n[2]-0.08);g.gain.exponentialRampToValueAtTime(0.001,t+n[2]);
  o.connect(g).connect(audio.destination);o.start(t);o.stop(t+n[2]+0.05);});}catch(e){}}
function uaaa(){try{audio=audio||new (window.AudioContext||window.webkitAudioContext)();
 if(audio.state==='suspended')audio.resume();
 // Delusione originale in stile quiz TV: "uaaa" discendente, breve.
 const t=audio.currentTime,o=audio.createOscillator(),o2=audio.createOscillator(),
       g=audio.createGain(),f=audio.createBiquadFilter();
 o.type='sawtooth';o2.type='triangle';
 o.frequency.setValueAtTime(392,t);
 o.frequency.exponentialRampToValueAtTime(311,t+0.35);
 o.frequency.exponentialRampToValueAtTime(196,t+0.85);
 o2.frequency.setValueAtTime(196,t);
 o2.frequency.exponentialRampToValueAtTime(98,t+0.85);
 f.type='lowpass';f.frequency.setValueAtTime(900,t);
 f.frequency.exponentialRampToValueAtTime(400,t+0.85);
 g.gain.setValueAtTime(0.001,t);g.gain.exponentialRampToValueAtTime(0.22,t+0.06);
 g.gain.setValueAtTime(0.22,t+0.6);g.gain.exponentialRampToValueAtTime(0.001,t+0.9);
 o.connect(f);o2.connect(f);f.connect(g).connect(audio.destination);
 o.start(t);o2.start(t);o.stop(t+0.95);o2.stop(t+0.95);}catch(e){}}
function checkPoint(){if(!st||typeof st.point_id!=='number')return;
 if(lastPoint===null){lastPoint=st.point_id;return;}  // primo caricamento: niente suono retroattivo
 if(st.point_id>lastPoint){lastPoint=st.point_id;
  // Tada solo a chi ha fatto il punto, delusione a tutti gli altri.
  if(me&&st.point_winner_id===me)tada();else if(me)uaaa();}}
async function api(action,data){data=data||{};data.player_id=me;if(!data.room)data.room=myCode;
 const r=await fetch('/api/'+action,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)});
 const j=await r.json();if(j.room_missing&&me){me=null;localStorage.removeItem('bq_id');}
 if(!j.ok){alert(j.error||'Errore');} if(j.state){st=j.state;checkPoint();render();} return j;}
async function poll(){try{const r=await fetch('/api/state?room='+encodeURIComponent(myCode||'')+'&player_id='+(me||''));st=await r.json();
 if(st.room_missing&&me){me=null;localStorage.removeItem('bq_id');}
 if(st.buzz_id>lastBuzz){lastBuzz=st.buzz_id;if(st.buzzed_by)beep();}
 checkPoint();
 render();}catch(e){}}
setInterval(poll,600);
function esc(s){return String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]))}
function meObj(){return st?st.players.find(p=>p.id===me):null}
function render(){
 const app=document.getElementById('app'),strip=document.getElementById('strip');
 if(!me||!st||!meObj()){strip.style.display='none';
  const cur=document.getElementById('name'), curCode=document.getElementById('code');
  if(cur)myName=cur.value;  // il polling non deve cancellare nome/codice digitati
  if(curCode)myCode=curCode.value;
  const focusId=document.activeElement&&['name','code'].includes(document.activeElement.id)?document.activeElement.id:null;
  const taken=(st&&st.taken_colors)||[];
  app.innerHTML='<h1>🔔 Buzzer Quiz</h1><div class="card"><p>Nome della partita (solo maiuscole e numeri):</p>'+
  '<input id="code" maxlength="16" placeholder="Es. LEOKEN2026" value="'+esc(myCode)+'" oninput="this.value=this.value.toUpperCase().replace(/[^A-Z0-9]/g,\'\');myCode=this.value" style="text-transform:uppercase" autocapitalize="characters" autocomplete="off">'+
  '<p class="small">Crei tu la partita? Scegli un nome e dillo ai tuoi amici. Entri in una partita già creata? Scrivi il nome che ti hanno detto.</p>'+
  '<p>Come ti chiami?</p>'+
  '<input id="name" maxlength="24" placeholder="Il tuo nome" value="'+esc(myName)+'" oninput="myName=this.value">'+
  '<p>Scegli il tuo colore:</p><div class="colors">'+COLORS.map(c=>{const tk=taken.includes(c);
   return '<button style="background:'+c+(tk?';opacity:.25':'')+'" class="'+(c===myColor?'sel':'')+'" title="'+(tk?'Colore già preso':'')+'" onclick="pick(\''+c+'\')">'+(tk?'✕':'')+'</button>'}).join('')+'</div>'+
  '<button class="btn green" onclick="join(\'create\')">Crea partita</button>'+
  '<button class="btn" onclick="join(\'join\')">Entra in partita</button>'+
  '<p class="small" style="text-align:center">Se la pagina ci mette un po a partire, il server si sta svegliando: aspetta qualche secondo.</p></div>';
  if(focusId){const n=document.getElementById(focusId);n.focus();n.setSelectionRange(n.value.length,n.value.length);}
  window.__bqRendered=true;
  return;}
 const m=meObj();
 strip.style.display='block';
 strip.innerHTML='<div class="me"><div><span class="dot" style="background:'+m.color+'"></span><b>'+esc(m.name)+'</b><div class="small">Posizione '+m.position+' di '+st.players.length+'</div></div><div class="score">'+m.score+'</div></div>'+
 '<div class="rank">'+st.players.map(p=>esc(p.name)+' '+p.score).join(' · ')+(st.room_code?' &nbsp;·&nbsp; Partita: <b>'+esc(st.room_code)+'</b>':'')+'</div>';
 let h='';
 if(st.proposal){const pr=st.proposal;
  h+='<div class="card proposal"><b>Modifica punteggio proposta</b><p>'+esc(pr.proposer_name)+' propone: '+esc(pr.target_name)+' da '+pr.old_score+' a <b>'+pr.new_score+'</b> punti.</p>'+
  '<p class="small">Conferme: '+pr.approvals.length+' (servono tutti gli altri giocatori)</p>';
  if(pr.proposer===me)h+='<button class="btn grey" onclick="api(\'cancel_proposal\')">Annulla proposta</button>';
  else if(pr.approvals.includes(me))h+='<p>Hai confermato, in attesa degli altri…</p>';
  else h+='<div class="judge"><button class="btn green" onclick="api(\'vote_proposal\',{approve:true})">Conferma</button><button class="btn red" onclick="api(\'vote_proposal\',{approve:false})">Rifiuta</button></div>';
  h+='</div>';}
 if(st.phase==='lobby'){
  h+='<h1>Sala d’attesa</h1><div class="card"><p class="big">Nome della partita: '+esc(st.room_code||'')+'</p><p class="small" style="text-align:center">Dillo ai tuoi amici: aprono Buzzer Quiz, scrivono questo nome e sono dentro (solo maiuscole e numeri).</p></div><div class="card">'+playersHtml(true)+'</div>'+
  '<p class="small">La partita parte quando TUTTI cliccano OK (minimo 2 giocatori).</p>'+
  '<button class="btn '+(m.ready?'grey':'green')+'" onclick="api(\'ready\',{ok:'+(!m.ready)+'})">'+(m.ready?'Annulla il mio OK':'OK, sono pronto!')+'</button>';
 }else if(st.phase==='playing'){
  h+='<div class="card"><div class="big">🎙️ Presentatore — Round '+st.round+'</div><p class="big">'+esc(st.last_result||'Pronti…')+'</p>'+playersHtml(false)+'</div>';
  if(st.judged==='correct'&&st.point_winner_id){
   if(st.point_winner_id===me)h+='<div class="winbanner">🏆 Hai vinto tu, '+esc(st.point_winner_name||m.name)+'!</div>';
   else h+='<div class="pointbanner">Punto a '+esc(st.point_winner_name||'')+'</div>';}
  const locked=!!st.buzzed_by;
  h+='<button id="buzz" '+(locked?'disabled':'')+' onclick="api(\'buzz\')">'+(st.buzzed_by===me?'PRENOTATO!':locked?esc(st.buzzed_name||''):'PREMI!')+'</button>';
  if(st.buzzed_by&&!st.judged){
   const votes=st.judge_votes||{}, others=st.players.filter(p=>p.id!==st.buzzed_by);
   const nVotes=others.filter(p=>p.id in votes).length;
   if(st.buzzed_by!==me){
    const mine=votes[me];
    h+='<div class="card"><p class="big">La risposta di '+esc(st.buzzed_name)+' è…</p>'+
    '<div class="judge"><button class="btn green" style="'+(mine===true?'outline:4px solid #fff':'')+'" onclick="api(\'judge\',{correct:true})">Risposta esatta</button>'+
    '<button class="btn red" style="'+(mine===false?'outline:4px solid #fff':'')+'" onclick="api(\'judge\',{correct:false})">Risposta sbagliata</button></div>'+
    '<p class="small">Servono tutti d’accordo: '+nVotes+' di '+others.length+' hanno votato. Puoi cambiare voto finché non siete unanimi. Esatta = +1 punto.</p></div>';
   }else{
    h+='<p class="small" style="text-align:center">Gli altri stanno votando: '+nVotes+' di '+others.length+'…</p>';
   }}
  if(st.judged)h+='<p class="big">Vuoi fare il prossimo round?</p>';
  h+='<button class="btn" '+(st.judged?'':'disabled')+' onclick="api(\'next_round\')">Prossimo round</button>'+
     '<button class="btn grey" onclick="api(\'start_close\')">Chiudi la partita</button>';
 }else if(st.phase==='closing'){
  h+='<h1>Chiusura partita</h1><div class="card">'+playersHtml(false)+'</div>'+
  '<p class="small">La partita si chiude solo quando TUTTI cliccano OK.</p>'+
  '<button class="btn '+(m.close_ok?'grey':'green')+'" onclick="api(\'close_ok\',{ok:'+(!m.close_ok)+'})">'+(m.close_ok?'Annulla il mio OK':'OK, chiudiamo')+'</button>'+
  '<button class="btn grey" onclick="api(\'cancel_close\')">Torniamo a giocare</button>';
 }else if(st.phase==='finished'){
  h+='<h1>🏆 Vincitore: '+esc(st.winner?st.winner.name:'')+' 🎈</h1><div class="card"><p class="big">Classifica finale</p>'+playersHtml(false)+'</div>'+
  '<div class="card"><p class="big">Cronologia round</p>'+(st.history.length?st.history.map(x=>'<div class="player"><span>Round '+x.round+': '+esc(x.player)+'</span><b>'+x.result+' +'+x.points+'</b></div>').join(''):'<p>Nessun round giocato</p>')+'</div>';
  if(st.end_proposal){const ep=st.end_proposal;
   h+='<div class="card proposal"><b>'+esc(ep.proposer_name)+' propone: '+(ep.choice==='new'?'Nuovo gioco':'Riprendi partita precedente')+'</b>'+
   '<p class="small">Conferme: '+ep.approvals.length+' (servono tutti gli altri giocatori). Un Rifiuta annulla la proposta.</p>';
   if(ep.proposer===me)h+='<button class="btn grey" onclick="api(\'cancel_end\')">Annulla proposta</button>';
   else if(ep.approvals.includes(me))h+='<p>Hai confermato, in attesa degli altri…</p>';
   else h+='<div class="judge"><button class="btn green" onclick="api(\'vote_end\',{approve:true})">Conferma</button><button class="btn red" onclick="api(\'vote_end\',{approve:false})">Rifiuta</button></div>';
   h+='</div>';
  }else{
   h+='<p class="big">E adesso?</p>'+
   '<button class="btn green" onclick="api(\'propose_end\',{choice:\'new\'})">Nuovo gioco</button>'+
   '<p class="small" style="text-align:center">Stessi giocatori, punteggi azzerati, si riparte dalla sala d’attesa.</p>'+
   '<button class="btn" onclick="api(\'propose_end\',{choice:\'resume\'})">Riprendi partita precedente</button>'+
   '<p class="small" style="text-align:center">Si continua con punteggi e cronologia così come sono.</p>'+
   '<p class="small" style="text-align:center">La scelta vale per tutti: gli altri devono confermarla.</p>';
  }
  confetti();
 }
 app.innerHTML=h;
 window.__bqRendered=true;
}
function playersHtml(showReady){
 return st.players.map(p=>'<div><div class="player"><span><span class="dot" style="background:'+p.color+'"></span>'+p.position+'. '+esc(p.name)+(showReady?(p.ready?' ✅':' ⏳'):'')+(st.phase==='closing'?(p.close_ok?' ✅':' ⏳'):'')+'</span><b>'+p.score+' punti</b></div>'+
 '<button class="btn grey" style="padding:8px;font-size:15px" onclick="propose(\''+p.id+'\',\''+esc(p.name)+'\','+p.score+')">Modifica punteggio '+esc(p.name)+'</button></div>').join('');
}
function pick(c){const cur=document.getElementById('name');if(cur)myName=cur.value;const cc=document.getElementById('code');if(cc)myCode=cc.value;
 const taken=(st&&st.taken_colors)||[];
 if(taken.includes(c)){alert('Colore già preso, scegline un altro');return;}
 myColor=c;render();}
async function join(action){const n=document.getElementById('name').value.trim();if(!n){alert('Inserisci un nome');return;}
 const code=document.getElementById('code').value.trim().toUpperCase();
 if(code.length<3){alert('Nome della partita: da 3 a 16 caratteri, solo maiuscole e numeri');return;}
 const j=await api(action,{name:n,color:myColor,room:code});
 if(j.ok){me=j.player_id;myName=n;myCode=code;localStorage.setItem('bq_id',me);localStorage.setItem('bq_name',n);localStorage.setItem('bq_room',code);st=j.state;render();}}
function propose(id,name,score){const v=prompt('Nuovo punteggio totale per '+name+' (ora '+score+'). Gli altri dovranno confermare:',score);
 if(v===null)return;api('propose_score',{target_id:id,new_score:parseInt(v,10)});}
let confettiDone=false;
function confetti(){if(confettiDone)return;confettiDone=true;const c=document.getElementById('confetti'),x=c.getContext('2d');
 c.width=innerWidth;c.height=innerHeight;const ps=Array.from({length:160},()=>({x:Math.random()*c.width,y:-20-Math.random()*c.height*0.5,r:4+Math.random()*7,s:2+Math.random()*3,col:COLORS[Math.floor(Math.random()*COLORS.length)]}));
 (function anim(){x.clearRect(0,0,c.width,c.height);let alive=false;ps.forEach(p=>{p.y+=p.s;if(p.y<c.height+20)alive=true;
 x.fillStyle=p.col;x.beginPath();x.arc(p.x,p.y,p.r,0,7);x.fill();});if(alive)requestAnimationFrame(anim);})();}
render();poll();
if('serviceWorker' in navigator){navigator.serviceWorker.register('/sw.js').catch(function(){});}
</script></body></html>"""

MANIFEST = {
    "name": "Buzzer Quiz", "short_name": "Buzzer Quiz",
    "description": "Il pulsante quiz multiplayer: chi preme per primo si prenota.",
    "lang": "it", "start_url": "/", "scope": "/", "display": "standalone",
    "orientation": "portrait", "background_color": "#14142b",
    "theme_color": "#14142b",
    "icons": [
        {"src": "/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
        {"src": "/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"},
    ],
}

SERVICE_WORKER = """
// Buzzer Quiz: niente cache del gioco (serve sempre la versione fresca
// dal server), solo una pagina di cortesia se manca la rete.
self.addEventListener('install', function(e){ self.skipWaiting(); });
self.addEventListener('activate', function(e){ e.waitUntil(clients.claim()); });
self.addEventListener('fetch', function(e){
  e.respondWith(fetch(e.request).catch(function(){
    return new Response('<!DOCTYPE html><html lang="it"><meta charset="utf-8">' +
      '<meta name="viewport" content="width=device-width,initial-scale=1">' +
      '<body style="background:#14142b;color:#fff;font-family:system-ui;text-align:center;padding:40px 20px">' +
      '<h1>Buzzer Quiz</h1><p>Connessione assente. Controlla la rete e riprova.</p></body></html>',
      {headers: {'Content-Type': 'text/html; charset=utf-8'}});
  }));
});
"""

PRIVACY_HTML = """<!DOCTYPE html>
<html lang="it"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Buzzer Quiz - Privacy</title></head>
<body style="font-family:system-ui;max-width:640px;margin:24px auto;padding:0 16px;line-height:1.5">
<h1>Buzzer Quiz - Informativa privacy</h1>
<p>Buzzer Quiz non richiede account e non raccoglie dati personali.</p>
<ul>
<li>Il nome giocatore e il nome della partita che scrivi servono solo a
far funzionare la partita e restano nella memoria del server finche la
partita e attiva; le partite inattive vengono cancellate automaticamente.</li>
<li>Nessun tracciamento, nessuna pubblicita, nessun cookie di profilazione.</li>
<li>Sul tuo telefono l'app salva solo il tuo nome giocatore e il nome
dell'ultima partita, per farti rientrare piu in fretta.</li>
</ul>
<p>Se in futuro verranno aggiunte funzioni che trattano dati (per esempio
pubblicita), questa informativa verra aggiornata prima.</p>
<p>Per domande su questa informativa: <a href="mailto:leoken.channel@gmail.com">leoken.channel@gmail.com</a>.</p>
</body></html>"""

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Icone incorporate (base64): su hosting i file PNG possono mancare
# (es. repository senza binari), il server le serve da qui.
ICONS_B64 = {
    "icon-192.png": (
    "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"
    "lmQo+f9+vGIO8fJNygAAAABJRU5ErkJggg=="
    ),
    "icon-512.png": (
    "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"
    "6p6JSll/bc9EwdflCZ9CS4ElK8as2DpPKk6nayWU/lxDAOTOUAz0Dw11YhMs99zAQkkpiWNxHCbF5CsqaTodNkN78HA/DMLQnq6H"
    "ylHVsmYirdl1WIjEUvfQ8SKRQAuG/EMTAhKxjlNINhXO48WH4dzQ7KFX5dOVq7TW08JyT0TJ91OEgtAyUzuw7Y7VDm8b90qFwaK/"
    "2SNmahmyZCKbPO65sutZQiRWmIgrbvdw3/PHH31mEqU/txAAOZXEQNo24A/u2fLQfdtq24o0332qZPnPjC4kQiISW3IXhMGh92b2"
    "H2k6mp967lgQy8ysqTcNMxV8VfSVteQ43SkCZR9HGUiF3psG/p60rbaZdZtzx9leC+kHHHpLWqRVegGXUBDa5OudaRkrpBVfsdVv"
    "B3bXZ0Y/+5lRL5a992xZWPSptyi04jdq9c91F3XyXP/3nzrab+/ho/TnFAIg17qNwyKZnTef2FZ86L5tX79nS9o9Zpk9I89ukTAo"
    "KIpl9lhAvjp4pPH6u82RMffAu439h5ulsq7Xo/pMlGxXVMsOMwmRo/upQJyZLgx/rvP8GpgX+WhaJdeuUDq0FyLF1A5sJ7BCpBX/"
    "2oRPRL6r9t494Tjsu2rv3Vu05tGKQzWXjKX5eLWLfqLb57XQ6+z085mHn/7Vq2+dtkLlol7Q4A/yBQEA3XMD7cDOdwb7RyZd4wPL"
    "auUvo89KnhC1lpjJ8RQJka/IV8REM6Zej9yyfudQNwmCjn36halOYLXLjUZUb0acTFakN13olbNkzN8PiaV8BUz94j70xpmWST6a"
    "SLfWa83z7XjX9tGd19VMKy4W1N67J1xXKaLyhN/t3z1niIhiMUaIV7foU/bIXrl708Nj+yafeO749MmgHdhaxcVz/UAIAEglMRAZ"
    "abVjJtpz68bP7xjbe+emjVeWKLTSilfwqfOzSGqrtWJt9+JycphsLxKIyEprKjCx6KJ+51Bj/5FmqaDjWLigDx5u7D/cLBW1WKHu"
    "fjE3mpmQWMrLSIp7smfLlLwq8j21964J11PJebXkn56vTCS1mktVt9sWuWWSBScT2mTdaLUrfvdlJ3vvydUOIw6F9pU3Tr5+sPGP"
    "L0//z9F2pbzI7Q6QZwgAGJbuEgehverK0u/euenWHbU7bhknT1FrJc+dnqOhSKBklkDUnygk1UwzNaNmM0pePyUbnkV9sBcS9pwH"
    "vDxc64m4O/xXKjOoT6YYvVqfju6J+hOmC/Zt6p/NLmjy1akP559++cRPD9ZffONUJ7S1EcfHHi8sgACAxWnFrKgT2OacKXhqzy0b"
    "b9459nsLOs+s+JMq5yJd9O+mQu+RHMdhGhrpD4XEuRsq7hnpoD47tKcLWOuzFu/O9E79mZdP/NeH8wVPVUa0Vmm7VoABCAA4m941"
    "IzIzt3jvyeQMwcVKgoWGy1w2JJaeAYvufFwKX2e3X5tmcjnpCDTcn7XiFHwlFgv9cDYIADgnerHu87dfP3b99tGR2qWYBOtP/0RF"
    "pu5PTQf/8O8n9799phsaAM4GAQBLk94/1ZgzoyPO1s3+vbdlksBI9vwqXRrj5TVt+Ex1ZbDuH2meakSO5lJx6I42gP8fAgDOR7I0"
    "ZOLhJBjoYDNjSFbrUOv6tsjxaa/fVenNwbrvZVtoACwFAgCWZSAJZvs9LHfdOPbV2zeVigNtbSIjWhHzqj9LuhZlDzlnGyg1Anv4"
    "P2ZefTvTV9VVqPuwIhAAsDKSJEi72Eeh3TbhDze23ODRfJyuEV2wp+MvWQMn4FxFiqjskEhrOsy2UA2C+HTD1Kr9mxVQ92FFIABg"
    "hXHvvvJsa3vP17dcW/30pyqf/1Rlx/bRUU/RmJftiJA8Yq8UJy0W1qV0dT620n1oNe2BYaR1Mux04h++ODXbin/04tR8MHyJQuZu"
    "NYCVgQCA1TJ0uVU7tO1WvHGD53pq17XVfk+0gi6Pe+QwdSwFlhSRGZgf0NqcIiw8rNA9v8ZEJU2OovpgF7znj7eDeHI6tCKjZYdV"
    "7xq1RdsbAawEBABcCMnFZFpRNwwyXZGLBX3/PVtMLDdfW73+ulrUisfGXBrtdUw78yFbumSCYbjW04LjygVFsbSmAksURfap546H"
    "mt890tz/XqYPdkknRZ96OwEo/LDaEABwoTEP34syMx9bY8dG3bExd74V77pu9LPXjnqx3H/PlrO02aEzH8od+nTnbZESfJbjx7J4"
    "w6IDhxpvvjfjaH7queNBZInoo6kgjqVYUEV/+CYcFH24kBAAcDGlNyMmp8yMEaV6t6boMzTavGvC85S1pM/SlicrnT0s/SRwdxSf"
    "dYYGRMzMBXXwzC1Lu2N8JiLyPZW0G7KCx/bhYkIAwCUkadigVG9+cIZW+0qdsTFn2ruNiJKOx6OjLo26tNT+l9wdxSeD/UW7yw20"
    "IC0oYW40z3ZpQfroDoo+XCIQAHDpSpdZlBq4bEvO3Jq/372ZiFV39rBje0068dLWghRHoX36hakgtEp1Zw+L9JcevIQge0ENyj1c"
    "+hAAsMZk6/iil3NlpbOHpV8IT8z9UXz3Uw/dMEO9a8hsN3NQ62FtcS72CwBYmmyRNYMLO46zoMwLVcvOaKV3m+/SPtPi561EKDIL"
    "3o7SD2sQAgDWj0UH4LEVshf8pQCsBQsecgAAgHxAAAAA5BQCAAAgpxAAAAA5hQAAAMgpBAAAQE4hAAAAcgoBAACQUwgAAICcQgAA"
    "AOQUAgAAIKcQAAAAOYUAAADIKQQAAEBOIQAAAHIKAQAAkFMIAACAnEIAAADkFAIAACCnEAAAADmFAAAAyCkEAABATiEAAAByCgEA"
    "AJBTCAAAgJxCAAAA5BQCAAAgpxAAAAA5hQAAAMgpBAAAQE4hAAAAcgoBAACQUwgAAICcQgAAAOQUAgAAIKcQAAAAOYUAAADIKQQA"
    "AEBOIQAAAHIKAQAAkFMIAACAnEIAAADkFAIAACCnEAAAADmFAAAAyCkEAABATiEAAAByCgEAAJBTCAAAgJxCAAAA5BQCAAAgpxAA"
    "AAA59X8x/QM3gpsIAwAAAABJRU5ErkJggg=="
    ),
}

class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass
    def client_ip(self):
        # Dietro il proxy dell'hosting l'IP vero arriva in X-Forwarded-For.
        xff = self.headers.get("X-Forwarded-For", "")
        return xff.split(",")[0].strip() or self.client_address[0]
    def send_body(self, body, content_type, cache="no-store"):
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)
    def send_json(self, obj):
        self.send_body(json.dumps(obj).encode(), "application/json; charset=utf-8")
    def do_GET(self):
        u = urlparse(self.path)
        if u.path == "/healthz":
            self.send_body(b"ok", "text/plain")
        elif u.path == "/api/state":
            q = parse_qs(u.query)
            self.send_json(state_for(q.get("room", [""])[0],
                                     q.get("player_id", [None])[0]))
        elif u.path == "/manifest.webmanifest":
            self.send_body(json.dumps(MANIFEST).encode(),
                           "application/manifest+json; charset=utf-8")
        elif u.path == "/sw.js":
            self.send_body(SERVICE_WORKER.encode(), "application/javascript; charset=utf-8")
        elif u.path in ("/icon-192.png", "/icon-512.png"):
            path = os.path.join(BASE_DIR, u.path.lstrip("/"))
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except OSError:
                data = base64.b64decode(ICONS_B64[u.path.lstrip("/")])
            self.send_body(data, "image/png", cache="public, max-age=86400")
        elif u.path == "/.well-known/assetlinks.json":
            # Verifica app Android (TWA): contenuto dalla variabile
            # ASSETLINKS_JSON o dal file assetlinks.json accanto al server.
            content = os.environ.get("ASSETLINKS_JSON", "")
            if not content:
                try:
                    with open(os.path.join(BASE_DIR, "assetlinks.json")) as f:
                        content = f.read()
                except OSError:
                    content = "[]"
            self.send_body(content.encode(), "application/json; charset=utf-8")
        elif u.path == "/privacy":
            self.send_body(PRIVACY_HTML.encode(), "text/html; charset=utf-8")
        else:
            self.send_body(HTML.encode(), "text/html; charset=utf-8")
    def do_POST(self):
        u = urlparse(self.path)
        try:
            length = int(self.headers.get("Content-Length", 0))
        except ValueError:
            length = 0
        if length > MAX_BODY:
            self.send_json(err("Richiesta troppo grande"))
            return
        try:
            data = json.loads(self.rfile.read(length) or b"{}")
        except Exception:
            data = {}
        action = u.path.replace("/api/", "")
        self.send_json(dispatch(action, data, self.client_ip()))

if __name__ == "__main__":
    import sys
    sys.stdout.reconfigure(line_buffering=True)
    threading.Thread(target=cleanup_loop, daemon=True).start()
    print("Buzzer Quiz Online avviato sulla porta %d" % PORT)
    print("Apri http://127.0.0.1:%d - crea una partita e gioca." % PORT)
    ThreadingHTTPServer(("0.0.0.0", PORT), H).serve_forever()
