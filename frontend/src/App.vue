<script setup>
import { onMounted, ref } from "vue";
import { useRouter } from "vue-router";
import { sesion } from "@/sesion";
import { api } from "@/api";
import { rolesConsumidores } from "@/ejecuciones";

const router = useRouter();
const nombreCaso = ref("Proyecto");
const verificacion = ref(false);
const cerrandoSesion = ref(false);
const errorSalida = ref("");

onMounted(async () => {
  try {
    const config = await api("/config");
    nombreCaso.value = config.nombre;
    verificacion.value = config.verificacion;
  } catch {
    /* El backend aún no responde; se mantiene el nombre genérico. */
  }
});

async function salir() {
  if (cerrandoSesion.value) return;
  cerrandoSesion.value = true;
  errorSalida.value = "";
  try {
    await sesion.salir();
  } catch {
    errorSalida.value = "No se pudo confirmar el cierre de sesión. Intenta de nuevo.";
    return;
  } finally {
    cerrandoSesion.value = false;
  }
  await router.push({ name: "inicio" });
}
</script>

<template>
  <nav class="navbar navbar-expand navbar-dark bg-dark mb-4">
    <div class="container">
      <RouterLink class="navbar-brand" to="/">{{ nombreCaso }}</RouterLink>
      <ul class="navbar-nav me-auto">
        <li class="nav-item">
          <RouterLink class="nav-link" to="/directorio">Directorio</RouterLink>
        </li>
        <li class="nav-item"><RouterLink class="nav-link" to="/catalogo">Catálogo</RouterLink></li>
        <li v-if="sesion.usuario?.rol === 'desarrollador'" class="nav-item"><RouterLink class="nav-link" to="/mis-agentes">Mis agentes</RouterLink></li>
        <li v-if="rolesConsumidores.includes(sesion.usuario?.rol)" class="nav-item">
          <RouterLink class="nav-link" :to="{ name: 'mis-ejecuciones' }">Mis ejecuciones</RouterLink>
        </li>
        <li v-if="rolesConsumidores.includes(sesion.usuario?.rol)" class="nav-item">
          <RouterLink class="nav-link" :to="{ name: 'programaciones' }">Programaciones</RouterLink>
        </li>
        <li v-if="sesion.usuario?.rol === 'admin'" class="nav-item"><RouterLink class="nav-link" to="/revision-agentes">Revisión de agentes</RouterLink></li>
        <li class="nav-item" v-if="sesion.usuario">
          <RouterLink class="nav-link" to="/panel">Panel</RouterLink>
        </li>
        <li class="nav-item" v-if="verificacion && sesion.usuario?.rol === 'admin'">
          <RouterLink class="nav-link" to="/aprobaciones">Aprobaciones</RouterLink>
        </li>
      </ul>
      <div v-if="sesion.usuario" class="d-flex align-items-center gap-3 text-white">
        <span>{{ sesion.usuario.nombre }} ({{ sesion.usuario.rol }})</span>
        <button class="btn btn-outline-light btn-sm" :disabled="cerrandoSesion" @click="salir">Salir</button>
      </div>
      <div v-else class="d-flex gap-2">
        <RouterLink class="btn btn-outline-light btn-sm" to="/ingresar">Ingresar</RouterLink>
        <RouterLink class="btn btn-light btn-sm" to="/registro">Registrarse</RouterLink>
      </div>
    </div>
  </nav>
  <main class="container">
    <div v-if="errorSalida || sesion.errorRecuperacion" class="alert alert-danger" role="alert">
      {{ errorSalida || sesion.errorRecuperacion }}
    </div>
    <RouterView />
  </main>
</template>
