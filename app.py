import json
import random
import os
import string
import unicodedata
from flask import Flask, render_template, jsonify, send_from_directory, request
from flask_socketio import SocketIO, join_room, emit

app = Flask(__name__)
app.config['SECRET_KEY'] = 'clave_secreta_lexico_2026'
socketio = SocketIO(app, cors_allowed_origins="*")

RUTA_DICCIONARIO = os.path.join(os.path.dirname(__file__), "diccionario_juego.json")
with open(RUTA_DICCIONARIO, "r", encoding="utf-8") as f:
    DICCIONARIO_COMPLETO = json.load(f)

# Clasificación automática de dificultad
MARCAS_TECNICAS = ("bot.", "zool.", "quím.", "med.", "ant.", "desus.", "p. us.", "geom.", "anat.", "miner.", "arq.")

for item in DICCIONARIO_COMPLETO:
    palabra = item["palabra"]
    definicion = item["definicion"].lower()
    es_tecnica = any(marca in definicion for marca in MARCAS_TECNICAS)

    if len(palabra) <= 6 and not es_tecnica:
        item["nivel"] = "facil"
    elif len(palabra) <= 9 and not es_tecnica:
        item["nivel"] = "medio"
    else:
        item["nivel"] = "dificil"

ABECEDARIO = list("ABCDEFGHIJKLMNÑOPQRSTUVWXYZ")

def quitar_tildes(texto):
    texto = texto.upper()
    resultado = []
    for c in texto:
        if c == "Ñ":
            resultado.append("Ñ")
        else:
            c_norm = unicodedata.normalize("NFD", c)
            resultado.append("".join(ch for ch in c_norm if unicodedata.category(ch) != "Mn"))
    return "".join(resultado)

def filtrar_diccionario(nivel):
    if not nivel or nivel in ("todos", "dificil"):
        return DICCIONARIO_COMPLETO
    filtradas = [item for item in DICCIONARIO_COMPLETO if item.get("nivel") == nivel]
    return filtradas if filtradas else DICCIONARIO_COMPLETO

def crear_lista_rosco(cantidad=27, nivel="medio"):
    base = filtrar_diccionario(nivel)
    por_letra = {letra: [] for letra in ABECEDARIO}
    for item in base:
        inicial = quitar_tildes(item["palabra"])[0]
        if inicial in por_letra:
            por_letra[inicial].append(item)

    rosco = []
    for letra in ABECEDARIO:
        candidatas = por_letra.get(letra, [])
        if not candidatas:
            candidatas = [x for x in DICCIONARIO_COMPLETO if quitar_tildes(x["palabra"])[0] == letra]
        if candidatas:
            elegida = random.choice(candidatas)
            rosco.append({
                "letra": letra,
                "palabra": elegida["palabra"],
                "definicion": elegida["definicion"]
            })
    return rosco[:cantidad]

salas = {}

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/manifest.json")
def manifest():
    return send_from_directory("static", "manifest.json")

@app.route("/sw.js")
def service_worker():
    return send_from_directory("static", "sw.js", mimetype="application/javascript")

@app.route("/api/aleatoria")
def palabra_aleatoria():
    nivel = request.args.get("nivel", "medio")
    return jsonify(random.choice(filtrar_diccionario(nivel)))

@app.route("/api/rosco")
def generar_rosco():
    nivel = request.args.get("nivel", "medio")
    return jsonify(crear_lista_rosco(27, nivel))

# --- EVENTOS MULTIJUGADOR ONLINE ---
@socketio.on("crear_sala")
def handle_crear_sala(data):
    codigo = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    nivel = data.get("nivel", "medio")
    rosco_compartido = crear_lista_rosco(15, nivel)
    salas[codigo] = {
        "jugadores": [{"nombre": data.get("nombre", "Jugador 1"), "aciertos": 0, "terminado": False}],
        "rosco": rosco_compartido
    }
    join_room(codigo)
    emit("sala_creada", {"codigo": codigo, "rosco": rosco_compartido})

@socketio.on("unirse_sala")
def handle_unirse_sala(data):
    codigo = data.get("codigo", "").upper()
    if codigo not in salas:
        emit("error_sala", {"msg": "La sala no existe."})
        return
    if len(salas[codigo]["jugadores"]) >= 2:
        emit("error_sala", {"msg": "La sala ya está llena."})
        return

    salas[codigo]["jugadores"].append({
        "nombre": data.get("nombre", "Jugador 2"),
        "aciertos": 0,
        "terminado": False
    })
    join_room(codigo)
    emit("iniciar_duelo_online", {
        "codigo": codigo,
        "jugadores": salas[codigo]["jugadores"],
        "rosco": salas[codigo]["rosco"]
    }, room=codigo)

@socketio.on("progreso_online")
def handle_progreso(data):
    codigo = data.get("codigo")
    idx_jugador = data.get("jugador")
    if codigo in salas:
        salas[codigo]["jugadores"][idx_jugador]["aciertos"] = data.get("aciertos", 0)
        salas[codigo]["jugadores"][idx_jugador]["terminado"] = data.get("terminado", False)
        emit("actualizar_rival", salas[codigo]["jugadores"], room=codigo)

if __name__ == "__main__":
    socketio.run(app, debug=True)
