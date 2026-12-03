<script setup>
import { ref, watch } from "vue";
import { api } from "@/api";

const props = defineProps({ id: { type: String, required: true } });
const hoy = new Date();
const desde = ref(new Date(hoy.getTime() - 6 * 86400000).toISOString().slice(0, 10));
const hasta = ref(hoy.toISOString().slice(0, 10));
const dias = ref([]);
const cargando = ref(false);
const consultado = ref(false);
const error = ref("");
let solicitud = 0;

async function cargar() {
  const vigente = ++solicitud;
  cargando.value = true;
  error.value = "";
  consultado.value = false;
  dias.value = [];
  try {
    const consulta = new URLSearchParams({ desde: desde.value, hasta: hasta.value });
    const datos = await api(`/web/agentes/${props.id}/actividad?${consulta}`);
    if (vigente === solicitud) {
      dias.value = datos.dias;
      consultado.value = true;
    }
  } catch (e) {
    if (vigente === solicitud) error.value = e.message;
  } finally {
    if (vigente === solicitud) cargando.value = false;
  }
}

watch(() => props.id, cargar, { immediate: true });
</script>

<template>
  <RouterLink :to="{ name: 'mis-agentes' }">Volver a Mis agentes</RouterLink>
  <h1 class="mt-2">Actividad</h1>
  <form class="row align-items-end g-3 mb-3" @submit.prevent="cargar">
    <div class="col-auto">
      <label for="actividad-desde" class="form-label">Desde (UTC)</label>
      <input id="actividad-desde" v-model="desde" class="form-control" type="date" required>
    </div>
    <div class="col-auto">
      <label for="actividad-hasta" class="form-label">Hasta (UTC)</label>
      <input id="actividad-hasta" v-model="hasta" class="form-control" type="date" :min="desde" required>
    </div>
    <div class="col-auto">
      <button class="btn btn-dark" :disabled="cargando">Consultar</button>
    </div>
  </form>
  <p v-if="cargando" role="status">Cargando actividad…</p>
  <p v-if="error" role="alert" class="alert alert-danger">{{ error }}</p>
  <p v-if="consultado && !dias.length">No hay ejecuciones admitidas en este intervalo.</p>
  <div v-if="dias.length" class="table-responsive">
    <table class="table">
      <thead><tr>
        <th scope="col">Fecha UTC</th><th scope="col">Total admitidas</th>
        <th scope="col">Exitosas</th><th scope="col">Fallidas</th>
      </tr></thead>
      <tbody><tr v-for="dia in dias" :key="dia.fecha">
        <td><time :datetime="dia.fecha">{{ dia.fecha }}</time></td>
        <td>{{ dia.total }}</td><td>{{ dia.exitosas }}</td><td>{{ dia.fallidas }}</td>
      </tr></tbody>
    </table>
  </div>
</template>
