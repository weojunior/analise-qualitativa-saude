const IDIOMA = "pt-BR";
const SEM_VALOR = "sem dado";
const DIA = 86_400_000;
const formatadores = new Map();

/** Número no formato brasileiro, com a quantidade fixa de casas. */
export function numero(valor, casas = 0) {
  if (valor === null || valor === undefined || valor === "" || Number.isNaN(Number(valor))) return SEM_VALOR;
  if (!formatadores.has(casas)) {
    formatadores.set(casas, new Intl.NumberFormat(IDIOMA, { minimumFractionDigits: casas, maximumFractionDigits: casas }));
  }
  return formatadores.get(casas).format(Number(valor));
}

/** Percentual que já vem de 0 a 100. */
export function percentual(valor, casas = 0) {
  const texto = numero(valor, casas);
  return texto === SEM_VALOR ? texto : `${texto}%`;
}

/** "1 trecho", "71 trechos". */
export function plural(quantos, um, muitos) {
  return `${numero(quantos)} ${Number(quantos) === 1 ? um : muitos}`;
}

/** "a, b e c". */
export function enumerar(itens) {
  return new Intl.ListFormat(IDIOMA, { type: "conjunction" }).format(itens.map(String));
}

/** Valor de um número do servidor, pelo campo `formato`. */
export function valorDoNumero({ valor, formato }) {
  if (valor === null || valor === undefined || valor === "") return SEM_VALOR;
  if (Array.isArray(valor)) return valor.map((v) => (typeof v === "number" ? numero(v, Number.isInteger(v) ? 0 : 2) : v)).join(", ");
  if (formato === "inteiro") return numero(valor);
  if (formato === "decimal") return numero(valor, 2);
  if (formato === "percentual") return percentual(valor);
  return String(valor);
}

/** "hoje, 18h40", "ontem, 9h12" ou "24/12/2026". */
export function data(iso, agora = new Date()) {
  if (!iso) return "";
  const quando = new Date(iso);
  if (Number.isNaN(quando.getTime())) return "";
  const inicioDoDia = (d) => new Date(d.getFullYear(), d.getMonth(), d.getDate()).getTime();
  const dias = Math.round((inicioDoDia(agora) - inicioDoDia(quando)) / DIA);
  if (dias !== 0 && dias !== 1) return quando.toLocaleDateString(IDIOMA);
  const hora = `${quando.getHours()}h${String(quando.getMinutes()).padStart(2, "0")}`;
  return `${dias === 0 ? "hoje" : "ontem"}, ${hora}`;
}

/** Duração em segundos: "12 s", "3 min 20 s", "1 h 5 min". */
export function duracao(segundos) {
  const total = Math.max(0, Math.round(segundos));
  if (total < 60) return `${total} s`;
  const minutos = Math.floor(total / 60);
  if (minutos < 60) return total % 60 ? `${minutos} min ${total % 60} s` : `${minutos} min`;
  return minutos % 60 ? `${Math.floor(minutos / 60)} h ${minutos % 60} min` : `${minutos / 60} h`;
}

/** Segundos entre duas datas, ou até agora. */
export function segundosEntre(inicio, fim) {
  return (new Date(fim ?? Date.now()) - new Date(inicio)) / 1000;
}

/** Tamanho de arquivo: "820 bytes", "1,4 KB", "2,1 MB". */
export function tamanho(bytes) {
  if (bytes < 1024) return plural(bytes, "byte", "bytes");
  const kb = bytes / 1024;
  return kb < 1024 ? `${numero(kb, kb < 10 ? 1 : 0)} KB` : `${numero(kb / 1024, 1)} MB`;
}

/** Texto sem acento e sem caixa, para procurar. */
export function simplificar(texto) {
  return String(texto).normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();
}

/** Compara textos na ordem do português, com número por valor. */
export const comparar = new Intl.Collator(IDIOMA, { numeric: true, sensitivity: "base" }).compare;
