import { h, trocar } from "../dom.js";
import { assinar, estado, situacaoDe } from "../estado.js";
import { endereco } from "../rotas.js";
import { botao, botaoDeIr } from "./acao.js";
import { emCurso, repetir } from "./rodar.js";

const temNome = () => Object.values(estado.rodada?.nomes_classes ?? {}).some((c) => c.nome);

/**
 * Diz quando o nome dado à classe entra no relatório, com o caminho para isso. Fica
 * vazio enquanto nenhuma classe tem nome. `noRelatorio` é para a própria tela dele.
 */
export function nomesNoRelatorio(sinal, { noRelatorio = false } = {}) {
  const alvo = h("div", { class: "nomes-no-relatorio" });
  let marca = null;
  const frasear = () => {
    if (emCurso("report")) return ["O relatório está sendo gerado, com os nomes das classes gravados até agora."];
    if (situacaoDe("report") === "nao_rodada") return ["Os nomes das classes entram no relatório quando ele é gerado.", botaoDeIr("Ir para o relatório", endereco("relatorio"), "pequeno")];
    if (!estado.rodada.relatorio_sem_os_nomes) return ["O relatório já tem os nomes atuais das classes."];
    // a tela do relatório já tem o botão, no alto
    if (noRelatorio) return ["Este relatório é de antes da última mudança nos nomes das classes. Gere de novo para ela entrar."];
    return [
      "O nome que você dá ou muda só entra no relatório quando ele é gerado de novo.",
      botao("Gerar o relatório de novo", { tipo: "pequeno", emCurso: "Enviando", aoClicar: () => repetir("report") }),
    ];
  };
  const desenhar = () => {
    const agora = (temNome() || estado.rodada.relatorio_sem_os_nomes) && estado.rodada.editavel ? `${situacaoDe("report")}|${estado.rodada.relatorio_sem_os_nomes}` : "";
    if (agora === marca) return;
    marca = agora;
    if (!agora) { trocar(alvo); return; }
    const [frase, acao] = frasear();
    trocar(alvo, h("p", { class: "ajuda", role: "status" }, frase), acao);
  };
  assinar(() => { if (!sinal.aborted && estado.rodada) desenhar(); }, sinal);
  desenhar();
  return alvo;
}
