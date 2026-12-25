import { h, trocar } from "../dom.js";
import { estado } from "../estado.js";
import { botaoDeIr } from "../partes/acao.js";
import { editorDeCores } from "../partes/cores.js";
import { recado } from "../partes/recado.js";
import { topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";

export const titulo = "Cores das figuras";

/** Escolha das cores de todas as figuras, com a prévia ao lado. */
export async function mostrar({ alvo, sinal }) {
  const depois = h("div", { role: "status" });
  const editor = editorDeCores({ sinal, aoMexer: () => trocar(depois), aoGravar: () => {
    const podeRodar = estado.rodada?.editavel;
    trocar(depois, recado("certo", "Cores gravadas. Valem para as próximas figuras, em qualquer estudo. As que já estão prontas não mudam sozinhas: refaça uma por uma na tela dela, ou todas com a análise completa.", {
      acoes: podeRodar ? [botaoDeIr("Rodar a análise completa", endereco("analisar"), "pequeno")] : [],
    }));
    depois.scrollIntoView?.({ block: "nearest" });
  } });
  trocar(alvo, topoDaTela({ titulo, resumo: "Qualquer cor, para cada parte das figuras. A escolha vale para todas as análises e fica guardada neste computador.",
    acoes: [estado.estudo ? botaoDeIr("Voltar ao estudo", endereco("entrada", { e: estado.estudo.id })) : botaoDeIr("Ver os estudos", endereco("estudos"))] }), depois, h("div", { class: "tela-das-cores" }, editor.elemento));
  await editor.pronto;
}
