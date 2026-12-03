import { createRouter, createWebHistory } from "vue-router";
import { sesion } from "@/sesion";
import InicioView from "@/views/InicioView.vue";
import IngresarView from "@/views/IngresarView.vue";
import RegistroView from "@/views/RegistroView.vue";
import PanelView from "@/views/PanelView.vue";
import DirectorioView from "@/views/DirectorioView.vue";
import AprobacionesView from "@/views/AprobacionesView.vue";
import CatalogoView from "@/views/CatalogoView.vue";
import MisAgentesView from "@/views/MisAgentesView.vue";
import RevisionAgentesView from "@/views/RevisionAgentesView.vue";
import EjecutarAgenteView from "@/views/EjecutarAgenteView.vue";
import MisEjecucionesView from "@/views/MisEjecucionesView.vue";
import ProgramacionesView from "@/views/ProgramacionesView.vue";
import ActividadAgenteView from "@/views/ActividadAgenteView.vue";
import { rolesConsumidores } from "@/ejecuciones";

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: "/", name: "inicio", component: InicioView },
    { path: "/ingresar", name: "ingresar", component: IngresarView },
    { path: "/registro", name: "registro", component: RegistroView },
    { path: "/directorio", name: "directorio", component: DirectorioView },
    { path: "/catalogo", name: "catalogo", component: CatalogoView },
    { path: "/catalogo/:id/ejecutar", name: "ejecutar-agente", component: EjecutarAgenteView,
      props: true, meta: { requiereSesion: true, roles: rolesConsumidores } },
    { path: "/mis-ejecuciones", name: "mis-ejecuciones", component: MisEjecucionesView,
      meta: { requiereSesion: true, roles: rolesConsumidores } },
    { path: "/programaciones", name: "programaciones", component: ProgramacionesView,
      meta: { requiereSesion: true, roles: rolesConsumidores } },
    { path: "/mis-agentes", name: "mis-agentes", component: MisAgentesView, meta: { requiereSesion: true, roles: ["desarrollador"] } },
    { path: "/mis-agentes/:id/actividad", name: "actividad-agente", component: ActividadAgenteView,
      props: true, meta: { requiereSesion: true, roles: ["desarrollador"] } },
    { path: "/revision-agentes", name: "revision-agentes", component: RevisionAgentesView, meta: { requiereSesion: true, roles: ["admin"] } },
    { path: "/panel", name: "panel", component: PanelView, meta: { requiereSesion: true } },
    { path: "/aprobaciones", name: "aprobaciones", component: AprobacionesView, meta: { requiereSesion: true, roles: ["admin"] } },
  ],
});

router.beforeEach(async (destino) => {
  await sesion.restaurar({ forzar: destino.meta.requiereSesion === true });
  if (!destino.meta.requiereSesion) return true;
  if (!sesion.usuario) return { name: "ingresar" };
  if (destino.meta.roles && !destino.meta.roles.includes(sesion.usuario.rol)) return { name: "inicio" };
  return true;
});

export default router;
