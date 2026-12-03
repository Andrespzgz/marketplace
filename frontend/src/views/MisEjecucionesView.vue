<script setup>
import { onMounted, ref } from "vue";
import { api } from "@/api";
import { motivoFallo, usd } from "@/ejecuciones";

const filas = ref([]);
const saldo = ref(null);
const siguiente = ref(null);
const paginas = ref([null]);
const listaCargando = ref(false);
const errorLista = ref("");
const detalle = ref(null);
const detalleId = ref(null);
const errorDetalle = ref("");
let solicitudDetalle = 0;
const fechaHora = new Intl.DateTimeFormat("es-CO", { dateStyle: "medium", timeStyle: "short" });

function cerrarDetalle() {
  solicitudDetalle += 1;
  detalleId.value = null;
  detalle.value = null;
  errorDetalle.value = "";
}

async function cargar(nuevasPaginas) {
  if (listaCargando.value) return;
  listaCargando.value = true;
  errorLista.value = "";
  const antes = nuevasPaginas.at(-1);
  const consulta = new URLSearchParams({ limite: "20" });
  if (antes !== null) consulta.set("antes_de", antes);
  try {
    const datos = await api(`/web/ejecuciones?${consulta}`);
    cerrarDetalle();
    filas.value = datos.ejecuciones;
    saldo.value = datos.saldo_disponible_centavos;
    siguiente.value = datos.siguiente_antes_de;
    paginas.value = nuevasPaginas;
  } catch (e) {
    errorLista.value = e.message;
  } finally {
    listaCargando.value = false;
  }
}

async function abrirDetalle(id) {
  cerrarDetalle();
  const vigente = solicitudDetalle;
  detalleId.value = id;
  try {
    const datos = await api(`/web/ejecuciones/${id}`);
    if (vigente === solicitudDetalle) detalle.value = datos.ejecucion;
  } catch (e) {
    if (vigente === solicitudDetalle) errorDetalle.value = e.message;
  }
}

onMounted(() => cargar([null]));
</script>

<template>
  <h1>Mis ejecuciones</h1>
  <p v-if="saldo !== null">Saldo disponible: <strong>{{ usd(saldo) }}</strong></p>
  <p v-if="errorLista" class="alert alert-danger" role="alert">{{ errorLista }}</p>
  <p v-if="listaCargando" role="status">Cargando historial…</p>
  <p v-if="saldo !== null && !filas.length && !listaCargando">Todavía no tienes ejecuciones.</p>
  <div v-if="filas.length" class="table-responsive">
    <table class="table align-middle">
      <thead><tr><th scope="col">Agente</th><th scope="col">Fecha y hora</th>
        <th scope="col">Estado</th><th scope="col">Importe cobrado</th><th scope="col">Resumen</th>
        <th scope="col">Detalle</th></tr></thead>
      <tbody>
        <tr v-for="fila in filas" :key="fila.id">
          <td>{{ fila.agente_nombre }}</td>
          <td><time :datetime="fila.creada_en">{{ fechaHora.format(new Date(fila.creada_en)) }}</time></td>
          <td class="text-capitalize">{{ fila.estado }}</td>
          <td>{{ usd(fila.cobro_centavos) }}</td>
          <td>{{ fila.resultado_resumen || '—' }}</td>
          <td><button class="btn btn-outline-dark btn-sm" @click="abrirDetalle(fila.id)">Ver detalle</button></td>
        </tr>
      </tbody>
    </table>
  </div>
  <nav v-if="paginas.length > 1 || siguiente !== null" aria-label="Páginas del historial" class="d-flex gap-2 mb-3">
    <button class="btn btn-outline-dark" :disabled="listaCargando || paginas.length === 1"
            @click="cargar(paginas.slice(0, -1))">Anterior</button>
    <button class="btn btn-outline-dark" :disabled="listaCargando || siguiente === null"
            @click="cargar([...paginas, siguiente])">Siguiente</button>
  </nav>
  <section v-if="detalleId !== null" class="border rounded p-3 mb-4" aria-labelledby="titulo-detalle">
    <h2 id="titulo-detalle">Detalle de ejecución</h2>
    <p v-if="errorDetalle" class="alert alert-danger" role="alert">{{ errorDetalle }}</p>
    <p v-else-if="!detalle" role="status">Cargando detalle…</p>
    <template v-else>
      <p>{{ detalle.agente_nombre }} · {{ detalle.estado }} · {{ usd(detalle.cobro_centavos) }}</p>
      <p v-if="detalle.resultado" class="resultado-texto">{{ detalle.resultado }}</p>
      <p v-else-if="detalle.estado === 'fallida'">{{ motivoFallo(detalle.motivo_fallo) }}</p>
      <p v-else>La ejecución todavía está pendiente.</p>
    </template>
    <button class="btn btn-outline-dark btn-sm" @click="cerrarDetalle">Cerrar detalle</button>
  </section>
</template>

<style scoped>
.resultado-texto { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
