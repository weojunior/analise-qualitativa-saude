import { pedir, rota } from "../api.js";
import { h, novoId, trocar } from "../dom.js";
import { acharComando, assinar, estado, gravarRodada, situacaoDe, tarefaDaRodada } from "../estado.js";
import { numero, percentual, plural } from "../formato.js";
import { botao, botaoDeIr, desligar } from "../partes/acao.js";
import { linhaDasCores } from "../partes/cores.js";
import { razaoDaOrfa } from "../partes/danos.js";
import { faixa } from "../partes/faixa.js";
import { imagemQueAmplia } from "../partes/figura.js";
import { blocoDaInterpretacao } from "../partes/interpretacao.js";
import { formularioDeOpcoes } from "../partes/opcoes.js";
import { razaoDoPreparo } from "../partes/preparo.js";
import { frasearProblema, recado } from "../partes/recado.js";
import { corDaClasse } from "../partes/termos.js";
import { secao, topoDaTela } from "../partes/topo.js";
import { endereco } from "../rotas.js";
import { cancelar, quandoTerminar, rodar } from "../tarefas.js";

export const titulo = "Testar números de classes";
const TESTE = "testar_classes";
const COLUNAS = 7;

/** Compara a CHD com vários números de classes, sem mexer nos resultados da rodada. */
export async function mostrar({ alvo, e, r, sinal }) {
  const lerTeste = () => pedir(rota`/api/estudos/${e}/rodadas/${r}/teste-classes`, { sinal });
  // as classes que a tela Classes mostra agora, com o número pedido e não o formado
  const lerEmUso = async () => {
    if (["nao_rodada", "falhou"].includes(situacaoDe("chd"))) return null;
    const { parametros } = await pedir(rota`/api/estudos/${e}/rodadas/${r}/resultados/chd`, { sinal });
    return parametros?.n_classes ?? null;
  };
  let [teste, emUso] = await Promise.all([lerTeste(), lerEmUso().catch(() => null)]);
  let feitos = 0;
  let recemUsado = null;
  const abertas = new Set();

  const formulario = formularioDeOpcoes(acharComando(TESTE), estado.rodada.opcoes[TESTE] ?? {}, {});
  const aviso = h("div", { role: "status" });
  const testar = botao("Testar", {
    tipo: "principal-acao", emCurso: "Pondo na fila",
    aoClicar: async () => {
      trocar(aviso);
      if (!formulario.conferir()) return;
      const nova = await rodar(TESTE, formulario.ler());
      feitos = 0;
      if (estado.tarefa?.id !== nova.id) trocar(aviso, h("p", { class: "ajuda" }, "Entrou na fila. Começa quando a tarefa em curso terminar."));
    },
    aoFalhar: (erro) => {
      const sobra = formulario.mostrarProblemas(erro.problemas ?? []);
      if (!erro.problemas?.length || sobra.length) trocar(aviso, recado("erro", [erro.message, ...sobra.map(frasearProblema)].join(" ")));
    },
  });
  const cancelarTeste = botao("Cancelar", { emCurso: "Cancelando", aoClicar: () => cancelar(estado.tarefa) });
  const andando = h("p", { class: "ajuda", role: "status" });
  const resultado = h("div");

  function atualizarAndamento() {
    const tarefa = tarefaDaRodada();
    const daqui = tarefa?.comando === TESTE;
    const { preparacao, do_terminal: doTerminal, motivo_congelada: motivo } = estado.rodada;
    const orfa = razaoDaOrfa();
    const razao = doTerminal ? motivo : !preparacao.atual ? "Prepare o corpus antes, em Calibrar." : orfa ? orfa : daqui ? "O teste está rodando." : tarefa ? "" : razaoDoPreparo();
    desligar(testar, razao);
    formulario.travar(daqui || doTerminal);
    cancelarTeste.hidden = !daqui;
    const total = tarefa?.passos?.length ?? 0;
    const atual = tarefa?.passos?.find((p) => p.situacao === "rodando");
    trocar(andando, daqui ? (tarefa.situacao === "na_fila" || !atual ? "Na fila." : `Testando ${atual.titulo}, ${tarefa.passos.indexOf(atual) + 1} de ${total}. Pode trocar de tela.`)
      : razao && razao === orfa ? razao : razao ? [razao, " ", h("a", { href: endereco("calibrar") }, doTerminal ? "Criar em Calibrar" : "Ir para Calibrar")] : "Leva alguns segundos por número. O teste não muda os resultados da rodada.");
  }

  /** O número que a próxima análise completa vai usar. */
  function lerProximo() {
    return estado.rodada.opcoes.run_all?.n_classes ?? acharComando("run_all").opcoes.find((o) => o.nome === "n_classes").padrao;
  }

  async function usar(k) {
    const { opcoes } = estado.rodada;
    await gravarRodada({ opcoes: { chd: { ...opcoes.chd, n_classes: k }, run_all: { ...opcoes.run_all, n_classes: k } } });
    recemUsado = k;
    desenhar();
    resultado.querySelector(".recado .botao")?.focus();
  }

  function desenhar() {
    const { valores } = teste;
    if (!valores.length) {
      trocar(resultado, h("p", null, "Nenhum número testado nesta rodada."));
      return;
    }
    const proximo = lerProximo();
    const velhos = valores.filter((v) => v.desatualizado).length;
    trocar(resultado,
      recemUsado !== null && recado("certo", `A próxima análise usa ${recemUsado} classes. Os resultados mudam quando você rodar de novo.`, { acoes: [botaoDeIr("Rodar a análise completa", endereco("analisar"), "pequeno")] }),
      velhos > 0 && recado("aviso", velhos === valores.length ? "O teste é de antes da última preparação. Teste de novo." : `${plural(velhos, "linha é", "linhas são")} de antes da última preparação. Teste de novo.`),
      h("div", { class: "tabela-rolo" }, h("table", { class: "teste" }, h("caption", { class: "so-leitor" }, "Comparação dos números de classes"),
        h("thead", null, h("tr", null, ["classes", "tamanho das classes"].map((t) => h("th", { scope: "col" }, t)),
          ["menor classe", "trechos (UCE) classificados", "concordância com o R", "estabilidade"].map((t) => h("th", { scope: "col", class: "num" }, t)), h("th", null, h("span", { class: "so-leitor" }, "Ações")))),
        h("tbody", null, valores.map((v) => linhas(v, proximo))))),
      blocoDaInterpretacao(teste.interpretacao, { nivel: "h3" }),
      h("p", { class: "ajuda" }, "Concordância e estabilidade vão de 0 a 1, e perto de 1 é melhor. A concordância compara a divisão com a do R. A estabilidade mede quanto a divisão se repete quando parte dos trechos muda."),
      figuraDoTeste(valores.filter((v) => !v.desatualizado)));
  }

  // fora do desenho da tabela, para o botão das cores não perder o foco quando a figura muda
  const folha = h("div");
  const cores = linhaDasCores({ sinal, aoGravar: () => desenharFigura(), depois: () => "Cores gravadas. Esta figura já está com elas." });
  let desenharFigura = () => {};
  /** As medidas lado a lado, na folha branca, para publicar. O servidor desenha na hora do pedido. */
  function figuraDoTeste(atuais) {
    if (!atuais.length) return null;
    const src = rota`/api/estudos/${e}/rodadas/${r}/teste-classes/figura`;
    // a data do último teste e os números prontos evitam a figura antiga guardada no navegador
    const montar = () => {
      const versao = new URLSearchParams({ v: atuais.map((v) => `${v.k}:${v.rodada_em}`).join(","), cor: estado.geral?.cores?.escolha.principal ?? "" });
      return h("figure", { class: "figura" },
        imagemQueAmplia({ titulo: "Medidas de cada número de classes testado" }, `${src}?${versao}`),
        h("figcaption", null, "As mesmas medidas da tabela, uma por quadro. Procure o número em que a estabilidade e a concordância são altas sem deixar uma classe minúscula. ",
          h("a", { href: `${src}?baixar=1`, download: "" }, "Baixar a figura")));
    };
    desenharFigura = () => trocar(folha, montar());
    desenharFigura();
    return h("div", { class: "secao figura-do-teste" }, cores, folha);
  }

  function linhas(v, proximo) {
    const id = novoId("formas");
    const aberta = abertas.has(v.k);
    const detalhe = h("tr", { id, class: "formas-do-teste", hidden: !aberta }, h("td", { colspan: COLUNAS },
      h("ol", { class: "resumo-das-classes" }, v.classes.map((c) => h("li", { class: corDaClasse(c.classe) },
        h("span", { class: "quando" }, `Classe ${c.classe}, ${plural(c.n_uce, "trecho", "trechos")}`),
        h("p", null, c.formas.length ? c.formas.map((forma, i) => [i > 0 && " ", h("mark", null, forma)]) : "nenhuma forma característica")))),
      v.avisos.map((a) => h("p", { class: "ajuda" }, a))));
    const abrir = h("button", {
      type: "button", class: "abre-linha", "aria-expanded": String(aberta), "aria-controls": id, "aria-label": `${v.k} classes, ver as palavras`,
      onclick: () => {
        const abriu = detalhe.hidden;
        detalhe.hidden = !abriu;
        abrir.setAttribute("aria-expanded", String(abriu));
        if (abriu) abertas.add(v.k); else abertas.delete(v.k);
      },
    }, String(v.k));
    return [h("tr", { class: v.desatualizado && "sobra" },
      h("th", { scope: "row" }, abrir, v.n_classes !== v.k && h("p", { class: "ajuda" }, `formou ${v.n_classes}`)),
      h("td", { class: "da-faixa" }, faixa(v.tamanhos.map((n, i) => ({ classe: i + 1, n })), { rotulo: `Tamanho das ${v.n_classes} classes`, baixa: true })),
      h("td", { class: "num" }, numero(v.menor_classe)), h("td", { class: "num" }, percentual(v.percentual_classificado)),
      h("td", { class: "num" }, v.rand === null ? "sem o R" : numero(v.rand, 2)), h("td", { class: "num" }, numero(v.estabilidade, 2)),
      h("td", { class: "acao-da-linha" }, v.k === emUso && h("span", { class: "quando" }, "em uso"),
        v.k === proximo ? v.k !== emUso && h("span", { class: "quando" }, "na próxima análise") : botao("Usar este número", { tipo: "pequeno", emCurso: "Gravando", "aria-label": `Usar este número, ${v.k} classes`, aoClicar: () => usar(v.k) }))), detalhe];
  }

  trocar(alvo,
    topoDaTela({ titulo, resumo: "Prefira classes que não sejam minúsculas, com boa concordância e estabilidade, e que façam sentido na leitura dos trechos." }),
    h("div", { class: "secao faixa-do-teste" }, formulario.elemento, h("div", { class: "acoes" }, testar, cancelarTeste), andando, aviso),
    secao("Comparação", resultado));
  atualizarAndamento();
  desenhar();

  assinar(async (_, campos) => {
    if (!campos.includes("tarefa") && !campos.includes("rodada")) return;
    atualizarAndamento();
    const tarefa = tarefaDaRodada();
    if (tarefa?.comando !== TESTE) return;
    // cada número que termina já aparece na tabela
    const prontos = tarefa.passos.filter((p) => p.situacao === "concluido").length;
    if (prontos === feitos) return;
    feitos = prontos;
    teste = await lerTeste().catch(() => teste);
    if (!sinal.aborted) desenhar();
  }, sinal);
  quandoTerminar(async (tarefa) => {
    if (tarefa.rodada !== r) return;
    [teste, emUso] = await Promise.all([lerTeste().catch(() => teste), lerEmUso().catch(() => null)]);
    if (sinal.aborted) return;
    atualizarAndamento();
    if (tarefa.comando === TESTE && tarefa.situacao === "falhou") trocar(aviso, recado("erro", tarefa.mensagem ?? "O teste parou com erro."));
    desenhar();
  }, sinal);
}
