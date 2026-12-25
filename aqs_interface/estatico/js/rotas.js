import { estado } from "./estado.js";

const MODELOS = {
  estudos: [],
  ambiente: ["ambiente"],
  cores: ["cores"],
  entrada: [":e"],
  corpus: [":e", "corpus"],
  comparar: [":e", "comparar"],
  calibrar: [":e", ":r", "calibrar"],
  analisar: [":e", ":r", "analisar"],
  "testar-classes": [":e", ":r", "testar-classes"],
  analise: [":e", ":r", "analise", ":id"],
  palavras: [":e", ":r", "palavras"],
  mais: [":e", ":r", "mais"],
  buscar: [":e", ":r", "buscar"],
  relatorio: [":e", ":r", "relatorio"],
};
let aoTrocar = () => {};
let guarda = null;
let atual = null;

/** Monta o endereço de uma tela. Sem `e` e `r`, valem o estudo e a rodada abertos. */
export function endereco(tela, { e = estado.estudo?.id, r = estado.rodada?.id, id, busca } = {}) {
  const valores = { ":e": e, ":r": r, ":id": id };
  const partes = MODELOS[tela].map((p) => (p.startsWith(":") ? encodeURIComponent(valores[p]) : p));
  const texto = busca ? new URLSearchParams(Object.entries(busca).filter(([, v]) => v)).toString() : "";
  return `#/${partes.join("/")}${texto ? `?${texto}` : ""}`;
}

/** Lê um endereço: `{tela, e, r, id, busca}`, ou null se não existe. */
export function lerEndereco(hash) {
  const [caminho, busca = ""] = hash.replace(/^#?\/?/, "").split("?");
  const partes = caminho.split("/").filter(Boolean).map(decodificar);
  for (const [tela, modelo] of Object.entries(MODELOS)) {
    if (modelo.length !== partes.length) continue;
    if (!modelo.every((m, i) => m.startsWith(":") || m === partes[i])) continue;
    const lido = { tela, busca: new URLSearchParams(busca) };
    modelo.forEach((m, i) => { if (m.startsWith(":")) lido[m.slice(1)] = partes[i]; });
    return lido;
  }
  return null;
}

/** Vai para um endereço. Com `trocar`, não deixa a tela atual no histórico. */
export function ir(destino, { trocar = false } = {}) {
  if (trocar) {
    history.replaceState(null, "", destino);
    conferir();
  } else if (location.hash === destino) conferir(true);
  else location.hash = destino;
}

/** Muda a busca do endereço (`?q=`) sem montar a tela de novo. */
export function guardarNaBusca(valores) {
  const lido = lerEndereco(location.hash);
  const destino = endereco(lido.tela, { ...lido, busca: valores });
  history.replaceState(null, "", destino);
  atual = destino;
}

/** Impede sair da tela enquanto `temMudanca()` for verdade. `perguntar(sair)` mostra a escolha. */
export function guardarSaida(temMudanca, perguntar, sinal) {
  const minha = { temMudanca, perguntar };
  guarda = minha;
  sinal.addEventListener("abort", () => { if (guarda === minha) guarda = null; }, { once: true });
}

/** Liga o roteador: `mostrar(endereco lido)` a cada troca de tela. */
export function iniciarRotas(mostrar) {
  aoTrocar = mostrar;
  addEventListener("hashchange", () => conferir());
  addEventListener("beforeunload", (evento) => { if (guarda?.temMudanca()) evento.preventDefault(); });
  conferir();
}

function conferir(forcar = false) {
  const destino = location.hash || "#/";
  if (destino === atual && !forcar) return;
  if (guarda?.temMudanca()) {
    const { perguntar } = guarda;
    history.replaceState(null, "", atual);
    perguntar(() => { guarda = null; ir(destino); });
    return;
  }
  atual = destino;
  aoTrocar(lerEndereco(destino));
}

function decodificar(parte) {
  try { return decodeURIComponent(parte); } catch { return parte; }
}
