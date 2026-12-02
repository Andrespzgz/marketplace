<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";

const pendientes = ref([]);
const agotados = ref([]);
const mensaje = ref("");
const error = ref("");
const ocupado = ref(false);

async function cargar() {
  const datos = await api("/aprobaciones");
  pendientes.value = datos.pendientes;
  agotados.value = datos.correos_agotados;
}

async function ejecutar(accion) {
  if (ocupado.value) return;
  ocupado.value = true;
  error.value = "";
  try {
    await accion();
  } catch (e) {
    error.value = e.message;
  } finally {
    ocupado.value = false;
  }
}

function aprobar(id) {
  return ejecutar(async () => {
    mensaje.value = "";
    const { resultado } = await api(`/aprobaciones/${id}`, { metodo: "POST" });
    mensaje.value = resultado === "ya_aprobada"
      ? "La cuenta ya había sido aprobada."
      : "Cuenta aprobada. El correo de bienvenida quedó programado.";
    await cargar();
  });
}

function reenviar(id) {
  return ejecutar(async () => {
    mensaje.value = "";
    await api(`/aprobaciones/${id}/reenviar`, { metodo: "POST" });
    mensaje.value = "Reenvío programado.";
    await cargar();
  });
}

onMounted(() => ejecutar(cargar));
</script>

<template>
  <section>
    <h1 class="h3">Aprobaciones</h1>
    <p v-if="mensaje" class="alert alert-success" role="status">{{ mensaje }}</p>
    <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>

    <h2 class="h5 mt-4">Solicitudes pendientes</h2>
    <p v-if="!pendientes.length && !ocupado && !error">No hay solicitudes pendientes.</p>
    <ul v-else-if="pendientes.length" class="list-group">
      <li v-for="cuenta in pendientes" :key="cuenta.id" class="list-group-item d-flex align-items-center justify-content-between gap-3">
        <div>
          <strong>{{ cuenta.nombre }}</strong>
          <div>{{ cuenta.email }} · {{ cuenta.rol }}</div>
        </div>
        <button type="button" class="btn btn-dark" :disabled="ocupado" @click="aprobar(cuenta.id)">
          Aprobar
        </button>
      </li>
    </ul>

    <template v-if="agotados.length">
      <h2 class="h5 mt-4">Correos que agotaron los reintentos</h2>
      <ul class="list-group">
        <li v-for="cuenta in agotados" :key="cuenta.id" class="list-group-item d-flex align-items-center justify-content-between gap-3">
          <span>{{ cuenta.nombre }} · {{ cuenta.email }}</span>
          <button type="button" class="btn btn-outline-dark" :disabled="ocupado" @click="reenviar(cuenta.id)">
            Reenviar
          </button>
        </li>
      </ul>
    </template>
  </section>
</template>
