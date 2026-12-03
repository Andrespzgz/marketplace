<script setup>
import { computed, onMounted, ref } from "vue";
import { api } from "@/api";
import { motivoFallo, usd } from "@/ejecuciones";

const programaciones = ref([]);
const agentes = ref([]);
const tipo = ref("recurrente");
const agenteId = ref("");
const intervalo = ref("hora");
const umbralUsd = ref("");
const mensaje = ref("");
const cargando = ref(true);
const creando = ref(false);
const accionId = ref(null);
const error = ref("");
const errorFormulario = ref("");
const fechaHora = new Intl.DateTimeFormat("es-CO", {
  dateStyle: "medium", timeStyle: "short", timeZone: "UTC",
});
const agenteSeleccionado = computed(() => agentes.value.find(a => String(a.id) === agenteId.value));

function precioPositivo(centavos) {
  return BigInt(centavos) > 0n;
}

function mostrarFecha(valor) {
  return valor ? fechaHora.format(new Date(valor)) : "—";
}

function estadoLegible(estado) {
  return ({
    activa: "Activa",
    pausada: "Pausada",
    completada: "Completada",
    cancelada: "Cancelada",
    pendiente: "Pendiente",
    procesando: "En curso",
    terminado: "Despachada",
    fallido: "Fallido",
    cancelado: "Cancelado",
    exitosa: "Exitosa",
    fallida: "Fallida",
  })[estado] ?? estado ?? "—";
}

function motivoLegible(codigo) {
  return ({
    saldo_insuficiente: "Saldo insuficiente; agrega crédito y reanuda.",
    agente_no_disponible: "El agente ya no está aprobado.",
    cuenta_inactiva: "La cuenta no está activa.",
    proveedor_no_configurado: "El modelo no está configurado en el servidor.",
    error_despacho: "No se pudo preparar la ejecución; revisa el backend.",
  })[codigo] ?? "";
}

async function cargar() {
  cargando.value = true;
  error.value = "";
  try {
    const [catalogo, lista] = await Promise.all([
      api("/catalogo"),
      api("/web/programaciones"),
    ]);
    agentes.value = catalogo.agentes;
    programaciones.value = lista.programaciones;
    if (!agenteId.value && agentes.value.length) agenteId.value = String(agentes.value[0].id);
  } catch (e) {
    error.value = e.message;
  } finally {
    cargando.value = false;
  }
}

function convertirUmbral(importe) {
  const valor = String(importe).trim();
  const partes = /^(0|[1-9]\d*)(?:\.(\d{1,2}))?$/.exec(valor);
  if (!partes) throw new Error("Indica un umbral en USD con hasta dos decimales.");
  const centavos = BigInt(partes[1]) * 100n + BigInt((partes[2] ?? "").padEnd(2, "0") || "0");
  if (centavos > 18446744073709551615n) throw new Error("El umbral excede el máximo permitido.");
  return centavos.toString();
}

async function crear() {
  if (creando.value) return;
  errorFormulario.value = "";
  let cuerpo = {
    agente_id: agenteId.value,
    tipo: tipo.value,
    mensaje: mensaje.value.trim(),
  };
  if (!cuerpo.agente_id || !cuerpo.mensaje) {
    errorFormulario.value = "Selecciona un agente e indica el mensaje.";
    return;
  }
  if (tipo.value === "recurrente") {
    cuerpo.intervalo = intervalo.value;
  } else {
    try {
      cuerpo.umbral_centavos = convertirUmbral(umbralUsd.value);
    } catch (e) {
      errorFormulario.value = e.message;
      return;
    }
  }
  creando.value = true;
  try {
    await api("/web/programaciones", { metodo: "POST", cuerpo });
    mensaje.value = "";
    umbralUsd.value = "";
    await cargar();
  } catch (e) {
    errorFormulario.value = e.message;
  } finally {
    creando.value = false;
  }
}

async function cambiarEstado(plan, estado) {
  if (accionId.value !== null) return;
  if (estado === "cancelada" && !window.confirm("¿Cancelar esta programación? No se podrá reanudar.")) return;
  accionId.value = plan.id;
  error.value = "";
  try {
    await api(`/web/programaciones/${plan.id}/estado`, {
      metodo: "POST",
      cuerpo: { estado },
    });
    await cargar();
  } catch (e) {
    error.value = e.message;
  } finally {
    accionId.value = null;
  }
}

function resumenUltima(plan) {
  if (plan.estado_ultima_ejecucion === "fallida") return motivoFallo(plan.motivo_fallo_ultima_ejecucion);
  if (plan.ultimo_despacho_estado === "fallido") {
    return motivoLegible(plan.ultimo_despacho_motivo) || "Fallido";
  }
  if (plan.estado_ultima_ejecucion) return estadoLegible(plan.estado_ultima_ejecucion);
  if (plan.ultimo_despacho_estado) return estadoLegible(plan.ultimo_despacho_estado);
  return "Sin ejecuciones";
}

onMounted(cargar);
</script>

<template>
  <h1>Ejecuciones programadas</h1>
  <p>Las fechas usan UTC. Las ejecuciones programadas se cobran del mismo saldo y aparecen en Mis ejecuciones.</p>
  <p v-if="error" class="alert alert-danger" role="alert">{{ error }}</p>
  <section class="card mb-4" aria-labelledby="nueva-programacion">
    <div class="card-body">
      <h2 id="nueva-programacion" class="h4">Crear programación</h2>
      <p v-if="!agentes.length && !cargando">No hay agentes aprobados disponibles en el catálogo.</p>
      <form @submit.prevent="crear">
        <div class="row g-3">
          <div class="col-md-6">
            <label for="agente-programado" class="form-label">Agente</label>
            <select id="agente-programado" v-model="agenteId" class="form-select" required :disabled="creando || !agentes.length">
              <option v-for="agente in agentes" :key="agente.id" :value="String(agente.id)">
                {{ agente.nombre }} · {{ usd(agente.precio_centavos) }} por ejecución
              </option>
            </select>
          </div>
          <div class="col-md-6">
            <label for="tipo-programacion" class="form-label">Tipo</label>
            <select id="tipo-programacion" v-model="tipo" class="form-select" :disabled="creando">
              <option value="recurrente">Recurrente</option>
              <option value="condicional">Cuando haya saldo</option>
            </select>
          </div>
          <div v-if="tipo === 'recurrente'" class="col-md-6">
            <label for="frecuencia-programacion" class="form-label">Frecuencia</label>
            <select id="frecuencia-programacion" v-model="intervalo" class="form-select" :disabled="creando">
              <option value="hora">Cada hora</option>
              <option value="dia">Cada día</option>
            </select>
          </div>
          <div v-else class="col-md-6">
            <label for="umbral-programacion" class="form-label">Umbral de saldo (USD)</label>
            <input id="umbral-programacion" v-model="umbralUsd" class="form-control"
                   type="text" inputmode="decimal" maxlength="21" required :disabled="creando">
            <div class="form-text">Se ejecuta una vez cuando el saldo supera el umbral y cubre el precio actual.</div>
          </div>
          <div class="col-12">
            <label for="mensaje-programado" class="form-label">Mensaje para el agente</label>
            <textarea id="mensaje-programado" v-model="mensaje" class="form-control"
                      rows="3" maxlength="4000" required :disabled="creando"></textarea>
          </div>
        </div>
        <p v-if="agenteSeleccionado && precioPositivo(agenteSeleccionado.precio_centavos) && tipo === 'recurrente'"
           class="form-text mt-2">
          Si al llegar la hora no hay saldo suficiente para {{ usd(agenteSeleccionado.precio_centavos) }},
          la programación se pausará.
        </p>
        <p v-if="errorFormulario" class="alert alert-danger mt-3" role="alert">{{ errorFormulario }}</p>
        <button class="btn btn-dark mt-3" :disabled="creando || !agentes.length">
          {{ creando ? "Guardando…" : "Crear programación" }}
        </button>
      </form>
    </div>
  </section>

  <h2 class="h4">Mis programaciones</h2>
  <p v-if="cargando" role="status">Cargando programaciones…</p>
  <p v-else-if="!programaciones.length">Todavía no tienes programaciones.</p>
  <div v-else class="table-responsive">
    <table class="table align-middle">
      <thead>
        <tr>
          <th scope="col">Agente</th>
          <th scope="col">Regla</th>
          <th scope="col">Mensaje</th>
          <th scope="col">Próxima / última</th>
          <th scope="col">Estado</th>
          <th scope="col">Última ejecución</th>
          <th scope="col">Acciones</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="plan in programaciones" :key="plan.id">
          <td>{{ plan.agente_nombre }}<br><small>#{{ plan.id }} · {{ usd(plan.precio_centavos) }} actual</small></td>
          <td>
            {{ plan.tipo === "recurrente" ? (plan.intervalo === "hora" ? "Cada hora" : "Cada día")
              : `Saldo > ${usd(plan.umbral_centavos)}` }}
          </td>
          <td class="mensaje">{{ plan.mensaje }}</td>
          <td>
            <small v-if="plan.proxima_ejecucion">Próxima: {{ mostrarFecha(plan.proxima_ejecucion) }}<br></small>
            <small v-if="plan.ultima_ejecucion">Última: {{ mostrarFecha(plan.ultima_ejecucion) }}</small>
            <span v-if="!plan.proxima_ejecucion && !plan.ultima_ejecucion">—</span>
          </td>
          <td>
            {{ estadoLegible(plan.estado) }}
            <small v-if="plan.motivo_estado" class="d-block text-muted">{{ motivoLegible(plan.motivo_estado) }}</small>
          </td>
          <td>{{ resumenUltima(plan) }}</td>
          <td class="text-nowrap">
            <button v-if="plan.estado === 'activa'" class="btn btn-outline-dark btn-sm me-1"
                    :disabled="accionId !== null" @click="cambiarEstado(plan, 'pausada')">Pausar</button>
            <button v-if="plan.estado === 'pausada'" class="btn btn-outline-dark btn-sm me-1"
                    :disabled="accionId !== null" @click="cambiarEstado(plan, 'activa')">Reanudar</button>
            <button v-if="plan.estado !== 'cancelada'" class="btn btn-outline-danger btn-sm"
                    :disabled="accionId !== null" @click="cambiarEstado(plan, 'cancelada')">Cancelar</button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>

<style scoped>
.mensaje { min-width: 14rem; max-width: 24rem; white-space: pre-wrap; overflow-wrap: anywhere; }
</style>
