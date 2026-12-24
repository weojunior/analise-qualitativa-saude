import { h, trocar } from "../dom.js";
import { acharComando } from "../estado.js";
import { corpoDasClasses, PROPRIO_DAS_CLASSES } from "../partes/classes.js";
import { corpoDaRede, corpoDasDistancias, corpoDasEmocoes, corpoDoMapa, corpoDosTopicos, PROPRIO_DA_REDE, PROPRIO_DO_MAPA } from "../partes/corpos.js";
import { corpoGenerico, jaNaTela } from "../partes/generico.js";
import { moldeDaAnalise } from "../partes/molde.js";
import { nomeCurto } from "../partes/secoes.js";
import { topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";

const CORPOS = {
  chd: corpoDasClasses, afc_spec: corpoDoMapa, simi: corpoDaRede, lda: corpoDosTopicos, labbe: corpoDasDistancias, emotions: corpoDasEmocoes,
};
const PROPRIOS = { chd: PROPRIO_DAS_CLASSES, afc_spec: PROPRIO_DO_MAPA, simi: PROPRIO_DA_REDE };

export const titulo = ({ id }) => nomeCurto(id);

/** Uma análise da rodada: as classes com desenho próprio e as demais no molde comum. */
export async function mostrar({ alvo, sinal, id }) {
  const comando = acharComando(id);
  if (!comando || comando.interno) {
    trocar(alvo, topoDaTela({ titulo: "Esta análise não existe", resumo: "O endereço pode ser de outra versão do AQS." }),
      h("p", null, h("a", { href: endereco("mais") }, "Ver as análises que existem")));
    return;
  }
  const topo = topoDaTela({ titulo: nomeCurto(id), resumo: comando.resumo });
  const acoes = h("div", { class: "acoes" });
  topo.append(acoes);
  const { elemento, pronto } = moldeDaAnalise(id, {
    sinal, corpo: CORPOS[id] ?? corpoGenerico, proprio: PROPRIOS[id] ?? (CORPOS[id] ? {} : { jaNaTela: jaNaTela(id) }), cabeca: { acoes, resumo: topo.querySelector(".resumo") },
  });
  trocar(alvo, topo, elemento);
  await pronto;
}
