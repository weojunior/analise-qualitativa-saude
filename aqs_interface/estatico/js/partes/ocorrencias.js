import { pedir, rota } from "../api.js";
import { h } from "../dom.js";
import { estado } from "../estado.js";
import { numero, plural } from "../formato.js";
import { endereco } from "../rotas.js";
import { escritasNoTexto, ocorrenciaCorrida } from "./contexto.js";
import { listaCrescente } from "./crescente.js";
import { preencher } from "./esqueleto.js";
import { abrirGaveta } from "./gaveta.js";
import { corDaClasse } from "./termos.js";

const JANELA = 8;
const POR_VEZ = 30;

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
    return resposta.total ? mostrarLinhas(resposta, classe) : semOcorrencia(forma);
  }, { forma: "texto", sinal: interrupcao.signal });
}

function mostrarLinhas(resposta, classe) {
  const { consulta, total, documentos, linhas } = resposta;
  return [
    h("div", { class: "resumo-da-gaveta" },
      h("p", { role: "status" }, `${plural(total, "vez", "vezes")} em ${plural(documentos, "documento", "documentos")}, no corpus inteiro.`),
      h("p", { class: "ajuda" }, escritasNoTexto(linhas, total)),
      total > linhas.length && h("p", { class: "ajuda" }, `Aqui estão só as primeiras ${numero(linhas.length)} de ${plural(total, "ocorrência", "ocorrências")}.`),
      h("p", null, h("a", { href: endereco("buscar", { busca: { q: consulta } }) }, "Abrir em Buscar no texto"))),
    listaCrescente(linhas, (linha) => ocorrenciaCorrida(linha, corDaClasse(classe)), { passo: POR_VEZ, rotulo: `Ocorrências de ${consulta}` }).elemento,
  ];
}

function semOcorrencia(forma) {
  return h("p", null, `A busca não achou ${forma} no texto. O corpus pode ter mudado depois da preparação. `,
    h("a", { href: endereco("calibrar") }, "Ver a preparação"));
}
