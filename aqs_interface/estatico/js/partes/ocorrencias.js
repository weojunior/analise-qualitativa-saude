import { h } from "../dom.js";
import { estado } from "../estado.js";
import { numero, plural } from "../formato.js";
import { endereco } from "../rotas.js";
import { procurar, recadoDaPreparacao } from "./busca.js";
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
  const procurarForma = () => preencher(corpo, async () => {
    let resposta;
    try {
      resposta = await procurar(estudo, rodada, { consulta: forma, modo: "lemma", janela: JANELA }, interrupcao.signal);
    } catch (erro) {
      const explicado = recadoDaPreparacao(erro, procurarForma);
      if (explicado) return explicado;
      throw erro;
    }
    return resposta.total ? mostrarLinhas(resposta, classe) : semOcorrencia(forma);
  }, { forma: "texto", sinal: interrupcao.signal });
  return procurarForma();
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
