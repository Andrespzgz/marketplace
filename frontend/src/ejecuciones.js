export const rolesConsumidores = ["desarrollador", "empresa"];

export function usd(centavos) {
  const importe = BigInt(centavos);
  const absoluto = importe < 0n ? -importe : importe;
  const unidades = absoluto / 100n;
  const decimales = String(absoluto % 100n).padStart(2, "0");
  return `USD ${importe < 0n ? "-" : ""}${unidades},${decimales}`;
}

const motivos = {
  error_proveedor: "El proveedor no pudo completar la ejecución.",
  respuesta_invalida: "El proveedor devolvió una respuesta inválida.",
  tiempo_agotado: "Se agotó el tiempo de espera del proveedor.",
  reserva_vencida: "La reserva de saldo venció.",
};

export function motivoFallo(codigo) {
  return motivos[codigo] ?? "No se pudo completar la ejecución.";
}
