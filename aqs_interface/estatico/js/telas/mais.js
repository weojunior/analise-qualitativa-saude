import { h, trocar } from "../dom.js";
import { assinar, estado, naoTerminou, situacaoDe } from "../estado.js";
import { enumerar } from "../formato.js";
import { botao, botaoDeIr } from "../partes/acao.js";
import { repetir } from "../partes/rodar.js";
import { listarMais, nomeCurto } from "../partes/secoes.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";

export const titulo = "Mais análises";
const PALAVRAS = { pronta: "pronta", desatualizada: "desatualizada", falhou: "falhou", rodando: "rodando", na_fila: "na fila", nao_rodada: "não rodada" };
const TOM = { desatualizada: "velha", falhou: "falha" };

/** Lista das análises que não têm lugar na lateral, por assunto, com o estado de cada uma. */
export function mostrar({ alvo, sinal }) {
  const comandos = listarMais();
  const linhas = comandos.map(montarLinha);
  const grupos = estado.catalogo.grupos.map((g) => ({ ...g, itens: linhas.filter((l) => l.comando.grupo === g.id) })).filter((g) => g.itens.length);
  trocar(alvo,
    topoDaTela({ titulo, resumo: "Cada uma responde a uma pergunta. Rode só as que servem ao seu estudo." }),
    grupos.map((g) => secao(g.titulo, h("ul", { class: "linhas-de-analise" }, g.itens.map((l) => l.elemento)))));
  assinar(() => { if (estado.rodada) for (const linha of linhas) linha.atualizar(); }, sinal);
}

const temResultado = (id) => Boolean(estado.rodada.analises.find((a) => a.analise === id)?.rodada_em);

function montarLinha(comando) {
  const destino = endereco("analise", { id: comando.id });
  const situacao = h("p", { class: "situacao" });
  const acao = h("div", { class: "acoes" });
  const elemento = h("li", null, h("div", null, h("h3", null, h("a", { href: destino }, comando.titulo)), h("p", null, comando.resumo)), situacao, acao);
  let vista = null;
  function atualizar() {
    const agora = situacaoDe(comando.id);
    const faltam = comando.depende_de.filter((base) => situacaoDe(base) !== "pronta");
    const palavra = naoTerminou(comando.id) ? "não terminou" : PALAVRAS[agora];
    const marca = [agora, palavra, ...faltam].join();
    if (marca === vista) return;
    vista = marca;
    trocar(situacao, palavra, agora === "nao_rodada" && faltam.length > 0 && h("small", null, `usa ${enumerar(faltam.map(nomeCurto))}`));
    situacao.className = ["situacao", naoTerminou(comando.id) ? "falha" : TOM[agora]].filter(Boolean).join(" ");
    trocar(acao, escolherAcao(comando, agora, faltam, destino));
  }
  atualizar();
  return { comando, elemento, atualizar };
}

/** "Ver o resultado" para quem já rodou, "Ver o que houve" para quem parou sem resultado, "Rodar" para quem pode rodar já, e a tela dela para quem pede dados. */
function escolherAcao(comando, situacao, faltam, destino) {
  const paraVer = (rotulo) => {
    const link = botaoDeIr(rotulo, destino, "pequeno");
    link.setAttribute("aria-label", `${rotulo}: ${comando.titulo}`);
    return link;
  };
  if (naoTerminou(comando.id) || (situacao === "falhou" && !temResultado(comando.id))) return paraVer("Ver o que houve");
  if (situacao !== "nao_rodada") return paraVer("Ver o resultado");
  if (!estado.rodada.editavel || faltam.length) return paraVer("Ver o que falta");
  // "Palavras típicas" pede a classe ou a variável, e nenhuma das duas é obrigatória sozinha
  const pedeTexto = comando.varias && comando.opcoes.some((o) => o.basica && o.tipo === "texto" && o.padrao === null);
  if (pedeTexto || comando.opcoes.some((o) => o.obrigatoria)) return paraVer("Preencher e rodar");
  return botao("Rodar", { tipo: "pequeno", emCurso: "Enviando", "aria-label": `Rodar: ${comando.titulo}`, aoClicar: () => repetir(comando.id) });
}
