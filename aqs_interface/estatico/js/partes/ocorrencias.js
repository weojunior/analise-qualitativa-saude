import { pedir, rota } from "../api.js";
import { h } from "../dom.js";
import { estado } from "../estado.js";
import { plural } from "../formato.js";
import { endereco } from "../rotas.js";
import { preencher } from "./esqueleto.js";
import { abrirGaveta } from "./gaveta.js";
import { corDaClasse } from "./termos.js";

const JANELA = 8;

/** Abre a gaveta com as ocorrências de uma forma. `classe` dá a cor da marca. */
export function verOcorrencias(forma, { classe = 0, abridor } = {}) {
  const { estudo, rodada } = estado;
  const { corpo, elemento } = abrirGaveta({ titulo: forma, abridor });
  const interrupcao = new AbortController();
  elemento.addEventListener("close", () => interrupcao.abort());
  return preencher(corpo, async () => {
    const resposta = await pedir(rota`/api/estudos/${estudo.id}/rodadas/${rodada.id}/buscar`, {
      corpo: { consulta: forma, modo: "lemma", janela: JANELA }, sinal: interrupcao.signal,
    });
    return [
      h("p", null, `${plural(resposta.total, "vez", "vezes")} em ${plural(resposta.documentos, "documento", "documentos")}. `,
        h("a", { href: endereco("buscar", { busca: { q: forma } }) }, "Abrir em Buscar no texto")),
      h("ol", { class: "trechos" }, resposta.linhas.map((l) => h("li", { class: corDaClasse(classe) },
        h("p", { class: "fala" }, l.esquerda, " ", h("mark", null, l.palavra), " ", l.direita),
        h("p", { class: "fonte-da-fala" }, [l.uci_id, ...Object.entries(l.variaveis).map(([n, v]) => `${n} ${v}`)].join(", "))))),
    ];
  }, { forma: "texto" });
}
