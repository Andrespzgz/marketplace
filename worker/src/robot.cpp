// Robot periódico (servicio "worker").
//
// Cada WORKER_INTERVAL_SECONDS segundos revisa perfiles pendientes y solicita
// la aprobación de los elegibles. También procesa correos y reservas vencidas.

#include <curl/curl.h>

#include <chrono>
#include <csignal>
#include <cstdlib>
#include <iostream>
#include <sstream>
#include <string>
#include <unistd.h>

static volatile std::sig_atomic_t detener = 0;

static void manejar_senal(int) { detener = 1; }

static size_t acumular(char* datos, size_t tam, size_t n, void* destino) {
    static_cast<std::string*>(destino)->append(datos, tam * n);
    return tam * n;
}

static std::string solicitar(const std::string& url, const std::string& token,
                             long* codigo, bool post = false) {
    std::string cuerpo;
    CURL* curl = curl_easy_init();
    if (!curl) return cuerpo;

    std::string encabezado = "X-Internal-Token: " + token;
    curl_slist* encabezados = curl_slist_append(nullptr, encabezado.c_str());
    curl_easy_setopt(curl, CURLOPT_URL, url.c_str());
    curl_easy_setopt(curl, CURLOPT_HTTPHEADER, encabezados);
    curl_easy_setopt(curl, CURLOPT_TIMEOUT, 15L);
    curl_easy_setopt(curl, CURLOPT_WRITEFUNCTION, acumular);
    curl_easy_setopt(curl, CURLOPT_WRITEDATA, &cuerpo);
    if (post) {
        curl_easy_setopt(curl, CURLOPT_POST, 1L);
        curl_easy_setopt(curl, CURLOPT_POSTFIELDS, "");
    }

    CURLcode resultado = curl_easy_perform(curl);
    if (resultado == CURLE_OK) {
        curl_easy_getinfo(curl, CURLINFO_RESPONSE_CODE, codigo);
    } else {
        *codigo = 0;
        std::cerr << "[robot] Error de transporte: " << curl_easy_strerror(resultado) << std::endl;
    }
    curl_slist_free_all(encabezados);
    curl_easy_cleanup(curl);
    return cuerpo;
}

static void ejecutar_ciclo(const std::string& backend, const std::string& token) {
    const std::string ruta = backend + "/api/internal/aprobaciones";
    long codigo = 0;
    solicitar(backend + "/api/internal/ejecuciones/recuperar", token, &codigo, true);
    if (codigo != 200 && codigo != 404) {
        std::cout << "[robot] Recuperación de ejecuciones: HTTP " << codigo << std::endl;
    }
    std::string respuesta = solicitar(ruta + "/candidatos", token, &codigo);
    if (codigo == 404) {
        std::cout << "[robot] Verificación de Marketplace deshabilitada." << std::endl;
        return;
    }
    if (codigo != 200) {
        std::cout << "[robot] El backend respondió " << codigo << std::endl;
        return;
    }

    std::istringstream candidatos(respuesta);
    unsigned long long id;
    unsigned int longitud;
    bool correo_valido, rol_valido;
    while (!detener && candidatos >> id >> longitud >> correo_valido >> rol_valido) {
        if (longitud < 3 || !correo_valido || !rol_valido) continue;
        solicitar(ruta + "/" + std::to_string(id), token, &codigo, true);
        std::cout << "[robot] Solicitud #" << id << ": HTTP " << codigo << std::endl;
    }
    for (int i = 0; i < 10 && !detener; ++i) {
        respuesta = solicitar(ruta + "/correos", token, &codigo, true);
        if (codigo != 200 || respuesta.find("sin_pendientes") != std::string::npos) break;
    }
    std::cout << "[robot] Ciclo terminado." << std::endl;
}

static void ejecutar_despacho(const std::string& backend, const std::string& token) {
    long codigo = 0;
    std::string respuesta = solicitar(
        backend + "/api/internal/programaciones/despachar", token, &codigo, true);
    if (codigo != 200) {
        std::cout << "[despachador] El backend respondió " << codigo << std::endl;
    } else if (respuesta.find("sin_pendientes") == std::string::npos
               && respuesta.find("no_aplica") == std::string::npos) {
        std::cout << "[despachador] " << respuesta << std::endl;
    }
}

int main() {
    signal(SIGTERM, manejar_senal);
    signal(SIGINT, manejar_senal);

    const char* backend = getenv("BACKEND_URL");
    const char* token = getenv("WORKER_TOKEN");
    const char* intervalo_txt = getenv("WORKER_INTERVAL_SECONDS");
    const char* modo_txt = getenv("WORKER_MODE");
    std::string url_backend = backend ? backend : "http://backend:8000";
    std::string token_worker = token ? token : "worker-token";
    std::string modo = modo_txt ? modo_txt : "aprobaciones";
    int intervalo = intervalo_txt ? atoi(intervalo_txt) : 60;
    if (intervalo < 1) intervalo = 60;

    curl_global_init(CURL_GLOBAL_DEFAULT);
    std::cout << "[" << (modo == "despacho" ? "despachador" : "robot")
              << "] Iniciado. Intervalo: " << intervalo << " s" << std::endl;

    while (!detener) {
        const auto siguiente = std::chrono::steady_clock::now() + std::chrono::seconds(intervalo);
        if (modo == "despacho") {
            ejecutar_despacho(url_backend, token_worker);
        } else {
            ejecutar_ciclo(url_backend, token_worker);
        }
        while (!detener && std::chrono::steady_clock::now() < siguiente) {
            usleep(200000);
        }
    }

    curl_global_cleanup();
    std::cout << "[" << (modo == "despacho" ? "despachador" : "robot")
              << "] Detenido." << std::endl;
    return 0;
}
