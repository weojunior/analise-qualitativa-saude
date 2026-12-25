import { h, trocar } from "../dom.js";
import { acharComando, assinar, estado, situacaoDe } from "../estado.js";
import { enumerar } from "../formato.js";
import { rodar } from "../tarefas.js";
import { botao, desligar } from "./acao.js";
import { iguais, linhaDasCores, usaCores } from "./cores.js";
import { razaoDaOrfa } from "./danos.js";
import { lerResultado } from "./molde.js";
import { emCurso, opcoesDoResultado, razaoParaEsperar } from "./rodar.js";
import { nomeCurto } from "./secoes.js";

const CLASSES = "chd";
const NAS_CORES_DAS_CLASSES = "classes";
/** O explorador junta estas análises e fica velho quando uma delas roda de novo. */
const BASES_DO_EXPLORADOR = new Set([CLASSES, "simi", "lda"]);
const NO_TERMINAL = "Esta rodada foi feita no terminal e a interface só lê, por isso a figura não pode ser refeita aqui. Para usar as cores novas, crie uma rodada nova a partir dela, na lista de rodadas.";

/**
 * Perto das figuras de um resultado: as cores em uso e o botão que troca. Quando as figuras
 * são de outras cores, também o que refaz, com as mesmas opções. Nulo na análise sem figura.
 * `antesDeRefazer()` devolve o recado do que se perde ao refazer.
 */
export function blocoDasCores(id, resultado, { sinal, antesDeRefazer } = {}) {
  if (!usaCores(id) || resultado.danificado || !resultado.cores) return null;
  if (!resultado.figuras.length && !resultado.paginas?.length) return null;
  const lugar = h("div", { class: "refazer-as-cores" });
  const guardados = acharComando(id).varias && resultado.variantes?.length ? resultado.variantes : [resultado];
  let velhos = [];
  let vista = null;

  function atualizar() {
    const { rodada, geral } = estado;
    if (!rodada || !geral?.cores) return;
    const razao = razaoDaOrfa() || razaoParaEsperar(id) || "";
    velhos = guardados.filter((g) => g.cores && !iguais(g.cores, geral.cores.escolha));
    const marca = [velhos.length, emCurso(id), rodada.editavel, razao].join("|");
    if (marca === vista) return;
    vista = marca;
    trocar(lugar, velhos.length > 0 && oferecer(razao));
  }
  function oferecer(razao) {
    const dizer = (...partes) => h("p", null, contarVelhos(velhos.length, guardados.length), " ", partes);
    if (!estado.rodada.editavel) return dizer(NO_TERMINAL);
    if (emCurso(id)) return dizer("A figura nova aparece aqui quando a análise terminar.");
    const consequencia = h("span");
    const acao = botao("Refazer a figura com estas cores", { tipo: "pequeno", emCurso: "Enviando", aoClicar: () => refazer(depois) });
    let depois = [];
    desligar(acao, razao || "Vendo o que depende desta análise.");
    if (razao) consequencia.textContent = razao;
    else {
      acharDependentes(id, sinal).then((achados) => {
        depois = achados;
        trocar(consequencia, contarConsequencia(id, resultado.situacao === "desatualizada", depois));
        desligar(acao, null);
      }).catch((erro) => { if (!sinal?.aborted) consequencia.textContent = erro.message; });
    }
    return [dizer(consequencia), antesDeRefazer?.(), h("div", { class: "acoes" }, acao)];
  }
  async function refazer(depois) {
    for (const pedido of [...listarPedidos(id, velhos), ...depois]) {
      // na ordem: cada uma lê o que a anterior acabou de gravar
      await rodar(pedido.id, pedido.opcoes);
    }
  }
  assinar(atualizar, sinal);
  atualizar();
  return h("div", { class: "bloco-das-cores" }, linhaDasCores({ sinal }), lugar);
}

/** Põe `bloco` antes da primeira parte do corpo que tem figura. */
export function porPertoDasFiguras(corpo, bloco) {
  const partes = [corpo].flat(Infinity).filter(Boolean);
  const comFigura = partes.findIndex((p) => p.querySelector && (p.classList.contains("figura") || p.querySelector(".figura")));
  partes.splice(Math.max(comFigura, 0), 0, bloco);
  return partes;
}

const contarVelhos = (quantos, total) => (total === 1 ? "Este resultado foi desenhado com outras cores."
  : `${quantos} de ${total} resultados desta análise ${quantos === 1 ? "foi desenhado" : "foram desenhados"} com outras cores.`);

/** Um pedido por conjunto de opções, porque um pedido com vários termos grava vários resultados. */
function listarPedidos(id, resultados) {
  const pedidos = new Map();
  for (const { parametros } of resultados) {
    const opcoes = opcoesDoResultado(id, parametros);
    pedidos.set(JSON.stringify(opcoes), { id, opcoes });
  }
  return [...pedidos.values()];
}

/** O que fica desatualizado quando `id` roda de novo, com as opções que cada resultado já tinha. */
async function acharDependentes(id, sinal) {
  const porOpcao = (comando) => id === CLASSES && comando.opcoes.some((o) => ["classe", "cores"].includes(o.nome));
  const candidatas = estado.catalogo.comandos.filter((c) => situacaoDe(c.id) === "pronta" && !c.interno && c.id !== id
    && (c.depende_de.includes(id) || porOpcao(c) || (c.id === "explorador" && BASES_DO_EXPLORADOR.has(id))));
  const lidas = await Promise.all(candidatas.map(async (c) => {
    const lido = await lerResultado(c.id, sinal);
    const guardados = c.varias && lido.variantes.length ? lido.variantes : [lido];
    const sempre = c.depende_de.includes(id) || c.id === "explorador";
    return listarPedidos(c.id, guardados.filter(({ parametros: p }) => sempre || (p?.classe ?? null) !== null || p?.cores === NAS_CORES_DAS_CLASSES));
  }));
  return lidas.flat();
}

/** O que acontece ao refazer, dito antes do clique. */
function contarConsequencia(id, desatualizada, depois) {
  const nomes = [...new Set(depois.map((p) => nomeCurto(p.id)))];
  return [
    desatualizada ? "A análise também está desatualizada, e refazer muda os números." : "Refazer usa as mesmas opções: muda a cor, e os números ficam iguais.",
    nomes.length > 0 && `Outras análises usam este resultado e ficariam desatualizadas. Por isso o botão refaz em seguida, com as opções que já tinham: ${enumerar(nomes)}.`,
    id === CLASSES && !desatualizada && "Os nomes que você deu às classes continuam.",
    situacaoDe("report") === "pronta" && "O relatório fica com as figuras antigas até você gerar de novo.",
  ].filter(Boolean).join(" ");
}
