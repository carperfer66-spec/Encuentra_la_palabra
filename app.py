import json
import random
import os
import unicodedata
from flask import Flask, render_template, jsonify

app = Flask(__name__)

# Cargar el diccionario al iniciar el servidor
RUTA_DICCIONARIO = os.path.join(os.path.dirname(__file__), "diccionario_juego.json")
with open(RUTA_DICCIONARIO, "r", encoding="utf-8") as f:
    DICCIONARIO = json.load(f)

# Agrupar palabras por letra inicial para el modo Rosco
ABECEDARIO = list("ABCDEFGHIJKLMNÑOPQRSTUVWXYZ")
PALABRAS_POR_LETRA = {letra: [] for letra in ABECEDARIO}

def quitar_tildes(texto):
    # Mantiene la Ñ intacta y quita tildes a vocales
    texto = texto.upper()
    resultado = []
    for c in texto:
        if c == "Ñ":
            resultado.append("Ñ")
        else:
            c_norm = unicodedata.normalize("NFD", c)
            resultado.append("".join(ch for ch in c_norm if unicodedata.category(ch) != "Mn"))
    return "".join(resultado)

for item in DICCIONARIO:
    palabra_norm = quitar_tildes(item["palabra"])
    inicial = palabra_norm[0]
    if inicial in PALABRAS_POR_LETRA:
        PALABRAS_POR_LETRA[inicial].append(item)

@app.route("/")
def index():
    return render_template("index.html")

@app.route("/api/aleatoria")
def palabra_aleatoria():
    item = random.choice(DICCIONARIO)
    return jsonify(item)

@app.route("/api/rosco")
def generar_rosco():
    rosco = []
    for letra in ABECEDARIO:
        candidatas = PALABRAS_POR_LETRA.get(letra, [])
        if candidatas:
            elegida = random.choice(candidatas)
            rosco.append({
                "letra": letra,
                "palabra": elegida["palabra"],
                "definicion": elegida["definicion"],
                "tipo": elegida.get("tipo", "")
            })
    return jsonify(rosco)

if __name__ == "__main__":
    app.run(debug=True)
