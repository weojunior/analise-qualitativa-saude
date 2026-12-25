import { enderecoDoArquivo } from "../api.js";
import { h, trocar } from "../dom.js";
import { estado } from "../estado.js";
import { data } from "../formato.js";
import { linkDaPagina, moldeDaAnalise } from "../partes/molde.js";
import { nomesNoRelatorio } from "../partes/nomes_no_relatorio.js";
import { topoDaTela } from "../partes/topo.js";

export const titulo = "Relatório";
const GERAR = "Gerar o relatório de novo";

/** O relatório da rodada num quadro que ocupa o resto da tela, com a data e as ações em cima. */
export async function mostrar({ alvo, sinal }) {
  const acoes = h("div", { class: "acoes" });
  const topo = topoDaTela({ titulo, resumo: "Junta num arquivo só os resultados das análises desta rodada." });
  topo.append(acoes);
  const { elemento, pronto } = moldeDaAnalise("report", {
    sinal, cabeca: { titulo: topo.querySelector("h1"), acoes, resumo: topo.querySelector(".resumo") }, corpo: quadro,
    proprio: { soCorpo: true, refazerDireto: GERAR, acoes: abrirForaDoQuadro, resumir: (r) => `Feito ${data(r.rodada_em)}. Traz o que estava pronto nessa hora.` },
  });
  trocar(alvo, topo, elemento);
  await pronto;
}

function quadro({ paginas, rodada_em: versao }, { sinal }) {
  if (!paginas[0]) return h("p", null, "O arquivo do relatório não está na pasta da rodada. Gere de novo.");
  const pagina = h("iframe", { class: "quadro-do-relatorio", title: "Relatório do estudo", sandbox: "allow-scripts",
    src: enderecoDoArquivo(estado.estudo.id, estado.rodada.id, paginas[0].arquivo, { versao }) });
  return [nomesNoRelatorio(sinal, { noRelatorio: true }), pagina];
}

const abrirForaDoQuadro = ({ paginas, rodada_em: versao }) => paginas[0] && linkDaPagina(paginas[0], versao, "Abrir em outra aba");
