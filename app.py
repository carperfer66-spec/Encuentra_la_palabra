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

MARCAS_TECNICAS = ("bot.", "zool.", "quím.", "med.", "ant.", "desus.", "p. us.", "geom.", "anat.", "miner.", "arq.")
TERMINACIONES_VERBALES = ("ando", "endo", "iendo", "yendo", "ado", "ada", "ados", "adas", "ido", "ida", "idos", "idas")

def es_forma_verbal_derivada(palabra, definicion):
    p = palabra.lower()
    d = definicion.lower()
    if d.startswith(("part.", "ger.", "participio", "gerundio")):
        return True
    if p.endswith(TERMINACIONES_VERBALES) and len(p) > 5:
        if any(marca in d[:35] for marca in ("part.", "ger.", "acción", "efecto", "dicho de", "que ")):
            return True
    return False

for item in DICCIONARIO_COMPLETO:
    item["es_derivada"] = es_forma_verbal_derivada(item["palabra"], item["definicion"])
    if "nivel" not in item:
        item["nivel"] = "dificil"


ABECEDARIO = list("ABCDEFGHIJLMNÑOPQRSTUVXYZ")  # Sin K ni W
LETRAS_CONTIENE = {"G", "Ñ", "Y"}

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

def crear_lista_rosco(cantidad=25, nivel="medio"):
    base = filtrar_diccionario(nivel)
    por_letra = {letra: [] for letra in ABECEDARIO}

    for item in base:
        palabra_norm = quitar_tildes(item["palabra"])
        inicial = palabra_norm[0]
        if inicial in por_letra and inicial not in LETRAS_CONTIENE:
            por_letra[inicial].append(item)
        for letra_cont in LETRAS_CONTIENE:
            if letra_cont in palabra_norm:
                por_letra[letra_cont].append(item)

    letras_mezcladas = ABECEDARIO[:]
    random.shuffle(letras_mezcladas)

    max_derivadas = 2 if nivel in ("facil", "medio") else 25
    derivadas_usadas = 0
    seleccion_por_letra = {}
    palabras_usadas = set()

    for letra in letras_mezcladas:
        candidatas = [c for c in por_letra.get(letra, []) if c["palabra"] not in palabras_usadas]
        if not candidatas:
            if letra in LETRAS_CONTIENE:
                candidatas = [x for x in DICCIONARIO_COMPLETO if letra in quitar_tildes(x["palabra"]) and x["palabra"] not in palabras_usadas]
            else:
                candidatas = [x for x in DICCIONARIO_COMPLETO if quitar_tildes(x["palabra"])[0] == letra and x["palabra"] not in palabras_usadas]

        if candidatas:
            if derivadas_usadas >= max_derivadas:
                no_derivadas = [c for c in candidatas if not c.get("es_derivada")]
                if no_derivadas:
                    candidatas = no_derivadas

            elegida = random.choice(candidatas)
            palabras_usadas.add(elegida["palabra"])
            if elegida.get("es_derivada"):
                derivadas_usadas += 1

            seleccion_por_letra[letra] = {
                "letra": letra,
                "palabra": elegida["palabra"],
                "definicion": elegida["definicion"]
            }

    rosco = [seleccion_por_letra[l] for l in ABECEDARIO if l in seleccion_por_letra]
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

# Paquete de palabras etiquetadas por nivel para jugar SIN INTERNET
@app.route("/api/paquete-offline")
def paquete_offline():
    paquete = []
    for niv in ("facil", "medio", "dificil"):
        muestra = random.sample(filtrar_diccionario(niv), min(60, len(filtrar_diccionario(niv))))
        for item in muestra:
            paquete.append({
                "palabra": item["palabra"],
                "definicion": item["definicion"],
                "nivel": niv,
                "es_derivada": item.get("es_derivada", False)
            })
    return jsonify(paquete)

# --- SALAS MULTIJUGADOR ONLINE ---
@socketio.on("crear_sala")
def handle_crear_sala(data):
    codigo = ''.join(random.choices(string.ascii_uppercase + string.digits, k=4))
    nivel = data.get("nivel", "medio")
    tiempo = int(data.get("tiempo", 180))
    nombre = data.get("nombre", "Anfitrión").strip() or "Anfitrión"
    rosco_compartido = crear_lista_rosco(25, nivel)

    salas[codigo] = {
        "jugadores": [{"id": request.sid, "nombre": nombre, "aciertos": 0, "terminado": False}],
        "rosco": rosco_compartido,
        "tiempo": tiempo,
        "iniciada": False
    }
    join_room(codigo)
    emit("sala_actualizada", {
        "codigo": codigo,
        "jugadores": salas[codigo]["jugadores"],
        "es_anfitrion": True
    })

@socketio.on("unirse_sala")
def handle_unirse_sala(data):
    codigo = data.get("codigo", "").upper()
    nombre = data.get("nombre", "Invitado").strip() or "Invitado"
    if codigo not in salas:
        emit("error_sala", {"msg": "La sala no existe."})
        return
    if salas[codigo]["iniciada"]:
        emit("error_sala", {"msg": "La partida ya ha comenzado."})
        return

    salas[codigo]["jugadores"].append({
        "id": request.sid,
        "nombre": nombre,
        "aciertos": 0,
        "terminado": False
    })
    join_room(codigo)
    emit("sala_actualizada", {
        "codigo": codigo,
        "jugadores": salas[codigo]["jugadores"]
    }, room=codigo)

@socketio.on("comenzar_partida_sala")
def handle_comenzar(data):
    codigo = data.get("codigo")
    if codigo in salas:
        salas[codigo]["iniciada"] = True
        emit("iniciar_duelo_online", {
            "codigo": codigo,
            "jugadores": salas[codigo]["jugadores"],
            "rosco": salas[codigo]["rosco"],
            "tiempo": salas[codigo]["tiempo"]
        }, room=codigo)

@socketio.on("progreso_online")
def handle_progreso(data):
    codigo = data.get("codigo")
    if codigo in salas:
        for j in salas[codigo]["jugadores"]:
            if j["id"] == request.sid:
                j["aciertos"] = data.get("aciertos", 0)
                j["terminado"] = data.get("terminado", False)
                break
        emit("actualizar_ranking", salas[codigo]["jugadores"], room=codigo)

if __name__ == "__main__":
    socketio.run(app, debug=True)
