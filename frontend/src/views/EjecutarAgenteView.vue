<script setup>
import { ref, watch } from "vue";
import { api } from "@/api";
import { motivoFallo, usd } from "@/ejecuciones";

const props = defineProps({ id: { type: String, required: true } });
const oferta = ref(null);
const mensaje = ref("");
const ejecucion = ref(null);
const error = ref("");
const ocupado = ref(false);
let intento = null;
let version = 0;

async function cargar(reiniciar = true) {
  const vigente = ++version;
  ocupado.value = true;
  oferta.value = null;
  error.value = "";
  if (reiniciar) {
    mensaje.value = "";
    ejecucion.value = null;
    intento = null;
  }
  try {
    const datos = await api(`/web/agentes/${props.id}/ejecuciones`);
    if (vigente === version) oferta.value = datos;
  } catch (e) {
    if (vigente === version) error.value = e.message;
  } finally {
    if (vigente === version) ocupado.value = false;
  }
}

function nuevaClave() {
  return Array.from(crypto.getRandomValues(new Uint8Array(16)), dato => dato.toString(16).padStart(2, "0")).join("");
}

async function ejecutar() {
  if (ocupado.value || !oferta.value || ejecucion.value) return;
  const texto = mensaje.value.trim();
  if (!texto) return;
  if (intento?.mensaje !== texto) intento = { mensaje: texto, clave: nuevaClave() };
  const vigente = version;
  ocupado.value = true;
  error.value = "";
  try {
    const datos = await api(`/web/agentes/${props.id}/ejecuciones`, {
      metodo: "POST",
      cuerpo: { mensaje: texto, precio_centavos: oferta.value.precio_centavos },
      encabezados: { "Idempotency-Key": intento.clave },
    });
    if (vigente === version) ejecucion.value = datos.ejecucion;
  } catch (e) {
    if (vigente !== version) return;
    if (e.estado === 402 || e.estado === 409) {
      await cargar(false);
      if (vigente + 1 === version && oferta.value) error.value = e.message;
    } else {
      error.value = e.message;
    }
  } finally {
    if (vigente === version) ocupado.value = false;
  }
}

async function consultarEstado() {
  if (ocupado.value) return;
  const vigente = version;
  ocupado.value = true;
  error.value = "";
  try {
    const datos = await api(`/web/ejecuciones/${ejecucion.value.id}`);
    if (vigente === version) ejecucion.value = datos.ejecucion;
  } catch (e) {
    if (vigente === version) error.value = e.message;
  } finally {
    if (vigente === version) ocupado.value = false;
  }
}

watch(() => props.id, () => cargar(), { immediate: true });
</script>

<template>
  <RouterLink :to="{ name: 'catalogo' }">Volver al catálogo</RouterLink>
  <h1 class="mt-2">{{ oferta ? `Ejecutar ${oferta.nombre}` : 'Ejecutar agente' }}</h1>
  <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
  <p v-if="!oferta && ocupado" role="status">Consultando precio y saldo…</p>
  <form v-if="oferta && !ejecucion" class="mb-4" @submit.prevent="ejecutar">
    <p>Precio por ejecución: <strong>{{ usd(oferta.precio_centavos) }}</strong></p>
    <p>Saldo disponible: <strong>{{ usd(oferta.saldo_disponible_centavos) }}</strong></p>
    <label for="mensaje-ejecucion" class="form-label">Mensaje</label>
    <textarea id="mensaje-ejecucion" v-model="mensaje" class="form-control mb-3"
              rows="4" maxlength="4000" :disabled="ocupado" required></textarea>
    <button class="btn btn-dark" :disabled="ocupado || !mensaje.trim()">
      {{ ocupado ? 'Ejecutando…' : 'Confirmar ejecución' }}
    </button>
  </form>
  <section v-if="ejecucion" aria-labelledby="resultado-ejecucion" class="mb-4">
    <h2 id="resultado-ejecucion">Resultado</h2>
    <template v-if="ejecucion.estado === 'pendiente'">
      <p role="status">La ejecución está pendiente.</p>
      <button class="btn btn-outline-dark me-2" :disabled="ocupado" @click="consultarEstado">Consultar estado</button>
    </template>
    <template v-else>
      <template v-if="ejecucion.estado === 'fallida'">
        <p>{{ motivoFallo(ejecucion.motivo_fallo) }}</p>
        <p><strong>USD 0 cobrados</strong></p>
      </template>
      <template v-else>
        <p class="resultado-texto">{{ ejecucion.resultado }}</p>
        <p><strong>{{ usd(ejecucion.cobro_centavos) }} cobrados</strong></p>
      </template>
      <button class="btn btn-outline-dark me-2" @click="cargar()">Nueva ejecución</button>
    </template>
    <RouterLink :to="{ name: 'mis-ejecuciones' }">Ver historial</RouterLink>
  </section>
</template>

<style scoped>
.resultado-texto { white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
