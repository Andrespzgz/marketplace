"""API privada de invocación y consulta de ejecuciones."""
from datetime import date, timedelta

from flask import Blueprint, abort, current_app, g, jsonify, request

from . import ejecuciones, proveedor_ejecuciones
from .db import revertir
from .seguridad import rol_requerido, usuario_actual
from .seguridad_api import credencial_api_requerida

bp = Blueprint("ejecuciones", __name__, url_prefix="/api")


@bp.before_request
def solo_marketplace():
    if current_app.config["CASO"]["clave"] != "marketplace":
        abort(404)


def _publicar(fila, detalle=False):
    campos = (
        "id", "agente_id", "agente_nombre", "agente_version", "estado",
        "resultado_resumen", "motivo_fallo", "cobro_centavos",
    )
    salida = {campo: fila[campo] for campo in campos}
    for campo in ("creada_en", "finalizada_en"):
        salida[campo] = fila[campo].isoformat() + "Z" if fila[campo] else None
    if detalle:
        salida["resultado"] = fila["resultado"]
    return salida


@bp.after_request
def impedir_cache(respuesta):
    respuesta.headers["Cache-Control"] = "no-store"
    return respuesta


@bp.post("/agentes/<int:agente_id>/ejecuciones")
@credencial_api_requerida
def ejecutar_agente(agente_id):
    return _ejecutar(g.cuenta_api_id, agente_id, request.get_json(silent=True))


def _cuenta_web():
    cuenta_id = usuario_actual()["id"]
    # La autenticación por sesión hizo una lectura previa a la transacción de admisión.
    revertir()
    return cuenta_id


@bp.get("/web/agentes/<int:agente_id>/ejecuciones")
@rol_requerido("desarrollador", "empresa")
def preparar_agente_web(agente_id):
    if not 0 < agente_id <= ejecuciones.MAX_ID:
        abort(404)
    agente, saldo = ejecuciones.preparar(_cuenta_web(), agente_id)
    return jsonify(nombre=agente["nombre"], precio_centavos=str(agente["precio_centavos"]),
                   saldo_disponible_centavos=str(saldo))


@bp.post("/web/agentes/<int:agente_id>/ejecuciones")
@rol_requerido("desarrollador", "empresa")
def ejecutar_agente_web(agente_id):
    datos = request.get_json(silent=True)
    if not isinstance(datos, dict) or set(datos) != {"mensaje", "precio_centavos"}:
        abort(400, description="Confirma el precio y envía el mensaje.")
    precio = datos["precio_centavos"]
    if (not isinstance(precio, str) or not 1 <= len(precio) <= 20 or not precio.isascii()
            or not precio.isdigit() or int(precio) > ejecuciones.MAX_ID):
        abort(400, description="Precio confirmado inválido.")
    return _ejecutar(_cuenta_web(), agente_id, {"mensaje": datos["mensaje"]}, precio_confirmado=int(precio))


def _ejecutar(cuenta_id, agente_id, datos, *, precio_confirmado=None):
    clave = request.headers.get("Idempotency-Key", "")
    mensaje, huella = ejecuciones.validar_invocacion(agente_id, clave, datos)
    fila, nueva = ejecuciones.admitir(
        cuenta_id, agente_id, clave, huella, proveedor_ejecuciones.resolver_modelo,
        precio_confirmado=precio_confirmado,
    )
    if nueva:
        fila = ejecuciones.ver_ejecucion(cuenta_id, fila["id"])
        if fila["estado"] == "pendiente":
            try:
                resultado = proveedor_ejecuciones.invocar(fila["proveedor"], fila["modelo_efectivo"], mensaje)
            except proveedor_ejecuciones.FalloProveedor as error:
                fila = ejecuciones.cerrar_ejecucion(cuenta_id, fila["id"], motivo_fallo=str(error))
            else:
                resumen = resultado.replace(mensaje, "[entrada omitida]")[:280]
                fila = ejecuciones.cerrar_ejecucion(cuenta_id, fila["id"], resultado=resultado, resumen=resumen)
    return jsonify(ejecucion=_publicar(fila, detalle=True)), 202 if fila["estado"] == "pendiente" else 200


def _entero_paginacion(nombre, defecto, maximo):
    valor = request.args.get(nombre)
    if valor is None:
        return defecto
    if not valor.isascii() or not valor.isdigit() or len(valor) > 20 or not 0 < int(valor) <= maximo:
        abort(400, description=f"Parámetro {nombre} inválido.")
    return int(valor)


@bp.get("/ejecuciones")
@credencial_api_requerida
def historial():
    return _historial(g.cuenta_api_id)


@bp.get("/web/ejecuciones")
@rol_requerido("desarrollador", "empresa")
def historial_web():
    return _historial(_cuenta_web())


def _historial(cuenta_id):
    limite = _entero_paginacion("limite", 20, 100)
    antes_de = _entero_paginacion("antes_de", None, ejecuciones.MAX_ID)
    filas, saldo = ejecuciones.listar(cuenta_id, antes_de, limite + 1)
    return jsonify(
        ejecuciones=[_publicar(fila) for fila in filas[:limite]],
        saldo_disponible_centavos=saldo,
        siguiente_antes_de=filas[limite - 1]["id"] if len(filas) > limite else None,
    )


@bp.get("/ejecuciones/<int:ejecucion_id>")
@credencial_api_requerida
def detalle(ejecucion_id):
    return _detalle(g.cuenta_api_id, ejecucion_id)


@bp.get("/web/ejecuciones/<int:ejecucion_id>")
@rol_requerido("desarrollador", "empresa")
def detalle_web(ejecucion_id):
    return _detalle(_cuenta_web(), ejecucion_id)


def _detalle(cuenta_id, ejecucion_id):
    if not 0 < ejecucion_id <= ejecuciones.MAX_ID:
        abort(404)
    fila = ejecuciones.ver_ejecucion(cuenta_id, ejecucion_id)
    if fila is None:
        abort(404)
    return jsonify(ejecucion=_publicar(fila, detalle=True))


def _fecha(nombre):
    valor = request.args.get(nombre, "")
    try:
        dia = date.fromisoformat(valor)
    except ValueError:
        abort(400, description="Indica fechas UTC válidas en formato AAAA-MM-DD.")
    if dia.isoformat() != valor or dia.year < 1000 or dia == date.max:
        abort(400, description="Indica fechas UTC válidas en formato AAAA-MM-DD.")
    return dia


@bp.get("/web/agentes/<int:agente_id>/actividad")
@rol_requerido("desarrollador")
def actividad_web(agente_id):
    if not 0 < agente_id <= ejecuciones.MAX_ID:
        abort(404)
    desde, hasta = _fecha("desde"), _fecha("hasta")
    if desde > hasta:
        abort(400, description="La fecha inicial debe ser anterior o igual a la fecha final.")
    filas = ejecuciones.actividad(usuario_actual()["id"], agente_id, desde, hasta + timedelta(days=1))
    return jsonify(dias=[
        {"fecha": fila["dia"].isoformat(), "total": fila["total"],
         "exitosas": fila["exitosas"], "fallidas": fila["fallidas"]}
        for fila in filas
    ])
