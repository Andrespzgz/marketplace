<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
const agentes = ref([]), error = ref(""), mensaje = ref(""), ocupado = ref(false), pruebas = ref({}), respuestas = ref({});
async function cargar() { agentes.value = (await api("/agentes/pendientes")).agentes; }
async function accion(fn) { if (ocupado.value) return; ocupado.value = true; error.value = ""; try { await fn(); } catch (e) { error.value = e.message; await cargar().catch(() => {}); } finally { ocupado.value = false; } }
function probar(a) { return accion(async () => { const r = await api(`/agentes/${a.id}/probar`, { metodo: "POST", cuerpo: { version: a.version, mensaje: pruebas.value[a.id] || "" } }); respuestas.value[a.id] = r.respuesta; await cargar(); }); }
function decidir(a, decision) { return accion(async () => { await api(`/agentes/${a.id}/decision`, { metodo: "POST", cuerpo: { version: a.version, decision } }); mensaje.value = decision === "aprobar" ? "Agente aprobado." : "Agente rechazado."; await cargar(); }); }
onMounted(() => accion(cargar));
</script>
<template>
  <h1>Revisión de agentes</h1><p>La prueba confirma que el modelo simulado responde; no evalúa la calidad del agente.</p>
  <p v-if="error" class="alert alert-danger">{{ error }}</p><p v-if="mensaje" class="alert alert-success">{{ mensaje }}</p>
  <p v-if="!agentes.length && !ocupado">No hay agentes pendientes.</p>
  <article v-for="a in agentes" :key="a.id" class="card mb-3"><div class="card-body">
    <h2 class="h5">{{ a.nombre }}</h2><p>{{ a.descripcion }}</p><p>{{ a.categoria }} · USD {{ (a.precio_centavos / 100).toFixed(2) }} · {{ a.modelo }}</p>
    <p>Endpoint de prueba: {{ a.endpoint_prueba }}</p>
    <label class="form-label d-block">Mensaje para el simulador<textarea v-model="pruebas[a.id]" class="form-control" maxlength="4000"></textarea></label>
    <button class="btn btn-outline-dark me-2" :disabled="ocupado" @click="probar(a)">Probar modelo</button>
    <button class="btn btn-success me-2" :disabled="ocupado || a.version_probada !== a.version" @click="decidir(a, 'aprobar')">Aprobar</button>
    <button class="btn btn-outline-danger" :disabled="ocupado" @click="decidir(a, 'rechazar')">Rechazar</button>
    <p v-if="respuestas[a.id]" class="mt-3">Respuesta: {{ respuestas[a.id] }}</p>
  </div></article>
</template>
