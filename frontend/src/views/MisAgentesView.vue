<script setup>
import { onMounted, reactive, ref } from "vue";
import { api } from "@/api";
const lista = ref([]), error = ref(""), mensaje = ref(""), ocupado = ref(false), seleccionado = ref(null);
const modelo = reactive({ nombre: "", descripcion: "", precio: "0.00", categoria: "", endpoint_prueba: "", modelo: "simulado/eco-1" });
async function cargar() { lista.value = (await api("/agentes/mios")).agentes; }
function nuevo() { seleccionado.value = null; Object.assign(modelo, { nombre: "", descripcion: "", precio: "0.00", categoria: "", endpoint_prueba: "", modelo: "simulado/eco-1" }); }
function editar(a) { seleccionado.value = a; Object.assign(modelo, { nombre: a.nombre, descripcion: a.descripcion, precio: (a.precio_centavos / 100).toFixed(2), categoria: a.categoria, endpoint_prueba: a.endpoint_prueba, modelo: a.modelo }); }
async function guardar() {
  ocupado.value = true; error.value = ""; mensaje.value = "";
  try { await api(seleccionado.value ? `/agentes/${seleccionado.value.id}` : "/agentes", { metodo: seleccionado.value ? "PUT" : "POST", cuerpo: { ...modelo, ...(seleccionado.value ? { version: seleccionado.value.version } : {}) } }); nuevo(); await cargar(); mensaje.value = "Agente enviado para revisión."; }
  catch (e) { error.value = e.message; await cargar().catch(() => {}); } finally { ocupado.value = false; }
}
onMounted(() => cargar().catch(e => { error.value = e.message; }));
</script>
<template>
  <h1>Mis agentes</h1><p v-if="error" class="alert alert-danger">{{ error }}</p><p v-if="mensaje" class="alert alert-success">{{ mensaje }}</p>
  <ul class="list-group mb-4"><li v-for="a in lista" :key="a.id" class="list-group-item d-flex justify-content-between">
    <span>{{ a.nombre }} — {{ a.estado }}</span>
    <div class="d-flex gap-2">
      <RouterLink class="btn btn-outline-dark btn-sm"
                  :to="{ name: 'actividad-agente', params: { id: a.id } }">Actividad</RouterLink>
      <button v-if="a.estado !== 'pendiente'" class="btn btn-outline-dark btn-sm" @click="editar(a)">Editar</button>
    </div>
  </li></ul>
  <h2 class="h4">{{ seleccionado ? 'Editar y enviar a revisión' : 'Publicar agente' }}</h2>
  <form @submit.prevent="guardar" class="mb-4">
    <label class="form-label d-block">Nombre<input v-model="modelo.nombre" class="form-control" maxlength="120" required></label>
    <label class="form-label d-block">Descripción<textarea v-model="modelo.descripcion" class="form-control" maxlength="4000" required></textarea></label>
    <label class="form-label d-block">Precio por ejecución (USD)<input v-model="modelo.precio" class="form-control" type="number" min="0" step="0.01" required></label>
    <label class="form-label d-block">Categoría<input v-model="modelo.categoria" class="form-control" maxlength="80" required></label>
    <label class="form-label d-block">Endpoint de prueba<input v-model="modelo.endpoint_prueba" class="form-control" type="url" maxlength="2048" required></label>
    <label class="form-label d-block">Modelo simulado<select v-model="modelo.modelo" class="form-select"><option>simulado/eco-1</option><option>simulado/resumen-1</option><option>simulado/lento-1</option></select></label>
    <button class="btn btn-dark me-2" :disabled="ocupado">Enviar</button><button v-if="seleccionado" type="button" class="btn btn-outline-secondary" @click="nuevo">Cancelar</button>
  </form>
</template>
