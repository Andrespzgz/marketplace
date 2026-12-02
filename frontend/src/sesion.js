import { reactive } from "vue";
import { api } from "./api.js";

try {
  localStorage.removeItem("usuario");
} catch {
  // El almacenamiento puede estar deshabilitado. La sesión funciona sin él.
}

let consultaPendiente;
let revisada = false;
let version = 0;

export const sesion = reactive({
  usuario: null,
  errorRecuperacion: "",

  iniciar(usuario) {
    version += 1;
    revisada = true;
    this.usuario = usuario ?? null;
    this.errorRecuperacion = "";
  },

  restaurar({ forzar = false } = {}) {
    if (consultaPendiente) return consultaPendiente;
    if (revisada && !forzar) return;

    const versionConsultada = version;
    consultaPendiente = api("/auth/yo")
      .then(({ usuario }) => {
        if (version === versionConsultada) this.iniciar(usuario);
      })
      .catch((error) => {
        if (version !== versionConsultada) return;
        this.iniciar(null);
        if (error.estado !== 401) {
          this.errorRecuperacion = "No se pudo comprobar la sesión. Intenta de nuevo.";
        }
      })
      .finally(() => {
        consultaPendiente = undefined;
      });
    return consultaPendiente;
  },

  async salir() {
    await api("/auth/salir", { metodo: "POST" });
    this.iniciar(null);
  },
});
