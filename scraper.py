import json, sys, time, threading, datetime as dt
from zoneinfo import ZoneInfo
from fast_flights import FlightQuery, Passengers, create_query, get_flights

ELLA = ["2027-02-26", "2027-02-27", "2027-02-28", "2027-03-01"]
MAYO = [f"2027-05-{d:02d}" for d in range(1, 32)]
ORIGENES = ["SDQ", "PUJ"]
VISA = set("MIA FLL MCO JFK EWR BOS IAD DCA ORD ATL CLT PHL IAH DFW SJU LAX YUL YYZ".split())

def con_limite(q, segundos=45):
    caja = {}
    def tarea():
        try:
            caja["ok"] = list(get_flights(q))
        except Exception as e:
            caja["error"] = e
    hilo = threading.Thread(target=tarea, daemon=True)
    hilo.start()
    hilo.join(segundos)
    if "error" in caja:
        raise caja["error"]
    if "ok" not in caja:
        raise TimeoutError("sin respuesta en %s s" % segundos)
    return caja["ok"]

seguidos = 0

def buscar(origen, fecha):
    global seguidos
    print("Consultando", origen, fecha, flush=True)
    q = create_query(flights=[FlightQuery(date=fecha, from_airport=origen, to_airport="MAD")],
                     passengers=Passengers(adults=1), language="en-US", currency="USD")
    enlace = f"https://www.google.com/travel/flights?q=one%20way%20flights%20from%20{origen}%20to%20MAD%20on%20{fecha}%20for%201%20adult&curr=USD&hl=es"
    for intento in range(2):
        try:
            res = []
            for f in con_limite(q):
                if not f.price or not f.flights:
                    continue
                escalas = [t.to_airport.code for t in f.flights[:-1]]
                h, m = f.flights[0].departure.time, f.flights[-1].arrival.time
                res.append({"fecha": fecha, "origen": origen, "aerolinea": ", ".join(f.airlines),
                            "sale": "%02d:%02d" % (h[0] or 0, (list(h) + [0])[1] or 0),
                            "llega": "%02d:%02d" % (m[0] or 0, (list(m) + [0])[1] or 0),
                            "escalas": ", ".join(escalas) or "Directo",
                            "visa": bool(VISA & set(escalas)), "precio": f.price, "enlace": enlace})
            print("  resultados:", len(res), flush=True)
            if res:
                seguidos = 0
                return sorted(res, key=lambda r: r["precio"])
        except Exception as e:
            print(origen, fecha, type(e).__name__, str(e)[:150], flush=True)
        time.sleep(5)
    seguidos += 1
    if seguidos >= 5:
        sys.exit("5 consultas seguidas sin resultados (posible bloqueo). Detenido.")
    return []

def main():
    try:
        datos = json.load(open("data.json"))
    except (OSError, ValueError):
        datos = {"ella": [], "mayo": {}, "historial": []}
    ahora = dt.datetime.now(ZoneInfo("America/Santo_Domingo")).strftime("%Y-%m-%d %H:%M")
    ella, fallos, total = [], 0, 0
    for o in ORIGENES:
        for f in ELLA:
            r = buscar(o, f); total += 1; fallos += not r
            previos = [x for x in datos["ella"] if x["origen"] == o and x["fecha"] == f]
            ella += [dict(x, visto=ahora) for x in r[:4]] if r else previos
            time.sleep(2)
        for f in MAYO:
            r = [x for x in buscar(o, f) if not x["visa"]]; total += 1; fallos += not r
            if r:
                datos["mayo"].setdefault(f, {})[o] = dict(r[0], visto=ahora)
            time.sleep(2)
    if fallos == total:
        sys.exit("Ninguna consulta devolvio resultados (posible bloqueo de Google). data.json sin cambios.")
    datos.update(ella=ella, actualizado=ahora, fallos=fallos, total=total)
    mejor = lambda xs: min((x["precio"] for x in xs if x.get("visto") == ahora and not x["visa"]), default=None)
    datos["historial"].append({"fecha": ahora, "ella": mejor(ella),
        **{o: mejor([d[o] for d in datos["mayo"].values() if o in d]) for o in ORIGENES}})
    json.dump(datos, open("data.json", "w"), ensure_ascii=False, indent=1)
    print(f"OK: {total - fallos}/{total} consultas")

if __name__ == "__main__":
    main()
