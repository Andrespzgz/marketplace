# Servidor de aplicación para el backend (reemplaza al servidor de desarrollo de Flask).
bind = "0.0.0.0:8000"
workers = 2
threads = 2
timeout = 30
accesslog = "-"
errorlog = "-"
loglevel = "info"


def post_worker_init(worker):
    from mysql.connector import Error

    from app.ejecuciones import recuperar_vencidas

    app = worker.wsgi
    if app.config["CASO"]["clave"] == "marketplace":
        with app.app_context():
            try:
                recuperar_vencidas()
            except Error:
                worker.log.exception("No se pudo recuperar reservas al iniciar.")
