<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { rolesConsumidores } from "@/ejecuciones";
import { sesion } from "@/sesion";
const agentes = ref([]), error = ref("");
onMounted(async () => { try { agentes.value = (await api("/catalogo")).agentes; } catch (e) { error.value = e.message; } });
</script>
<template>
  <h1>Catálogo de agentes</h1>
  <p v-if="error" class="alert alert-danger">{{ error }}</p>
  <p v-if="!agentes.length && !error">No hay agentes publicados.</p>
  <article v-for="a in agentes" :key="a.id" class="card mb-3"><div class="card-body">
    <h2 class="h5">{{ a.nombre }}</h2><p>{{ a.descripcion }}</p>
    <span>{{ a.categoria }} · USD {{ (a.precio_centavos / 100).toFixed(2) }} por ejecución</span>
    <RouterLink v-if="rolesConsumidores.includes(sesion.usuario?.rol)"
                :to="{ name: 'ejecutar-agente', params: { id: a.id } }"
                class="btn btn-dark btn-sm ms-2">Ejecutar</RouterLink>
  </div></article>
</template>
