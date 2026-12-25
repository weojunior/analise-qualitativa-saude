import { escrever, h, novoId, trocar } from "../dom.js";
import { comparar, plural, simplificar } from "../formato.js";
import { botao } from "../partes/acao.js";
import { frasearProblema, recado } from "../partes/recado.js";
import { acharItem } from "./calibrar_dados.js";

const PASSO = 100;
const TEXTOS = {
  stopwords: {
    explica: "Estas palavras ficam fora da análise. Tirar a forma do dicionário tira também as flexões: perceber leva junto percebeu e percebia.",
    campos: [["palavra", "palavra"]], tirar: "Devolver", nenhuma: "Nenhuma palavra tirada ainda.",
    colar: "Uma palavra por linha.", unidade: ["palavra", "palavras"],
  },
  sinonimos: {
    explica: "A primeira palavra passa a contar como a segunda.",
    campos: [["variante", "palavra"], ["canonico", "forma que fica"]], tirar: "Separar", nenhuma: "Nenhum sinônimo ainda. Una duas formas na tabela ou escreva o par aqui.",
    colar: "Um par por linha, separado por vírgula. Exemplo: remedinho, remédio.", unidade: ["sinônimo", "sinônimos"],
  },
  expressoes: {
    explica: "Cada expressão conta como uma palavra só, como plano de saúde.",
    campos: [["expressao", "expressão"]], tirar: "Desfazer", nenhuma: "Nenhuma expressão ainda. Escreva duas ou mais palavras que andam juntas.",
    colar: "Uma expressão por linha.", unidade: ["expressão", "expressões"],
  },
};

/** Uma lista inteira em linhas editáveis, com acrescentar, tirar, procurar e colar várias. */
export function editorDaLista(lista, { listas, razaoDaTrava, aoFalhar }) {
  const textos = TEXTOS[lista];
  const minha = `editor-${lista}`;
  let limite = PASSO;
  let linhas = [];
  const procura = h("input", { type: "search", placeholder: `procurar ${textos.unidade[0]}`, "aria-label": `Procurar ${textos.unidade[0]}`, autocomplete: "off", spellcheck: "false" });
  const achadas = h("p", { class: "ajuda", role: "status" });
  const salvo = h("p", { class: "ajuda", role: "status" });
  const origem = h("p", { class: "ajuda" });
  const avisoDaLista = h("div");
  const corpo = h("ul", { class: ["itens", textos.campos.length > 1 && "pares"] });
  const mais = botao(`Mostrar mais ${PASSO}`, { tipo: "discreto pequeno", aoClicar: () => { limite += PASSO; desenhar(); } });
  const novos = textos.campos.map(([, nome]) => campoDeTexto(`Nova ${nome}`, nome));
  const erroDoNovo = erroVazio();
  const acrescentar = botao("Acrescentar", { aoClicar: () => { incluirNovo(); } });
  const colagem = h("textarea", { "aria-label": "Colar várias", spellcheck: "false", rows: 6 });
  const errosDaColagem = h("ul", { class: "problemas erro-da-acao", role: "alert" });
  const colar = botao("Acrescentar todas", { emCurso: "Acrescentando", aoClicar: incluirColadas });
  const blocoDeColar = h("details", { class: "recolhido" }, h("summary", null, "Colar várias"),
    h("div", { class: "campo colagem" }, h("p", { class: "ajuda" }, textos.colar), colagem, errosDaColagem, h("div", { class: "acoes" }, colar)));
  const entrada = h("div", { class: "entrada" }, h("div", { class: "nova-linha" }, novos, acrescentar), erroDoNovo, blocoDeColar);
  const elemento = h("div", { class: "editor-da-lista" }, h("p", null, textos.explica), origem, avisoDaLista, entrada,
    h("div", { class: "procura" }, procura, achadas, salvo), corpo, h("div", { class: "acoes" }, mais));

  procura.addEventListener("input", () => { limite = PASSO; desenhar(); });
  for (const campo of novos) {
    campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") { evento.preventDefault(); incluirNovo(); } });
  }
  listas.ouvir((qual, origem) => { if (qual === lista && origem !== minha) desenhar(); });

  function desenhar() {
    const { itens, problemas = [], preparada, perdida, ilegivel } = listas.ver(lista);
    const nova = (item) => preparada && !item.aplicada;
    const texto = simplificar(procura.value.trim());
    const trava = razaoDaTrava();
    entrada.hidden = Boolean(trava);
    escrever(origem, contarOrigem(listas.ver(lista), trava));
    // sem linha, o problema é da lista inteira
    const daLista = ilegivel ? [] : problemas.filter((p) => !p.linha).map(frasearProblema);
    if (avisoDaLista.dataset.vista !== daLista.join()) trocar(avisoDaLista, perdida ? recado("aviso", "O arquivo mudou ou saiu do lugar depois da preparação, e os itens que valeram não podem ser lidos. Os resultados desta rodada continuam valendo. Para usar a lista de novo, crie uma rodada e use Colar várias.", { titulo: "A lista usada nesta rodada se perdeu." })
      : daLista.map((texto) => h("p", { class: "ajuda" }, texto)));
    avisoDaLista.dataset.vista = daLista.join();
    const [primeiro] = textos.campos[0];
    // em ordem alfabética, com as que ainda não valeram na frente
    const vistos = itens.filter((item) => !texto || simplificar(textos.campos.map(([c]) => item[c]).join(" ")).includes(texto))
      .sort((a, b) => nova(b) - nova(a) || comparar(a[primeiro], b[primeiro]));
    // a linha que continua é a mesma: guarda o foco, o texto por gravar e o erro
    const livres = [...linhas].sort((a, b) => temFoco(b.elemento) - temFoco(a.elemento));
    linhas = vistos.slice(0, limite).map((item) => {
      const n = livres.findIndex((l) => lerChave(l.item) === lerChave(item));
      const linha = n < 0 ? montarLinha(item) : livres.splice(n, 1)[0];
      linha.vestir(item, { trava, nova: nova(item), problemas: problemas.filter((p) => p.linha && p.linha === item.linha) });
      return linha;
    });
    arrumar(linhas.map((l) => l.elemento));
    if (!vistos.length) trocar(corpo, !perdida && h("li", { class: "vazio" }, ilegivel ? "Esta lista não pode ser lida agora. Veja o recado no alto da tela." : itens.length ? "Nada com esse texto." : textos.nenhuma));
    mais.hidden = vistos.length <= limite;
    achadas.textContent = texto ? plural(vistos.length, ...textos.unidade) : "";
  }

  /** Põe as linhas na ordem sem tirar da página a que tem o foco. */
  function arrumar(elementos) {
    const comFoco = [...corpo.children].findIndex(temFoco);
    const presa = elementos.find(temFoco);
    if (presa) {
      for (const outra of [...corpo.children]) if (outra !== presa) outra.remove();
      const n = elementos.indexOf(presa);
      presa.before(...elementos.slice(0, n));
      presa.after(...elementos.slice(n + 1));
      return;
    }
    corpo.replaceChildren(...elementos);
    if (comFoco < 0) return;
    (elementos[Math.min(comFoco, elementos.length - 1)]?.querySelector(".botao") ?? procura).focus();
  }

  function montarLinha(inicial) {
    const erro = erroVazio();
    const marca = h("small", null, "nova");
    const linha = { item: inicial, elemento: null, vestir };
    let recusada = false;
    const campos = textos.campos.map(([nome, rotulo]) => {
      const campo = campoDeTexto(rotulo, rotulo, inicial[nome]);
      campo.addEventListener("keydown", (evento) => { if (evento.key === "Enter") campo.blur(); });
      campo.addEventListener("change", () => { gravar(); });
      return campo;
    });
    const tirar = botao(textos.tirar, { tipo: "discreto pequeno", aoClicar: () => listas.retirar(lista, linha.item), aoFalhar });
    linha.elemento = h("li", null, campos, marca, tirar, erro);

    function vestir(item, { trava, nova, problemas }) {
      linha.item = item;
      marca.hidden = !nova;
      tirar.hidden = Boolean(trava);
      tirar.setAttribute("aria-label", `${textos.tirar} ${item[textos.campos[0][0]]}`);
      for (const campo of campos) campo.readOnly = Boolean(trava);
      if (!recusada) acusar(erro, problemas.map((p) => p.mensagem).join(" "));
    }
    async function gravar() {
      const visto = linha.item;
      const itens = listas.ver(lista).itens;
      const posicao = acharItem(lista, itens, visto);
      if (posicao < 0) {
        desenhar();
        salvo.textContent = "Esta linha já tinha saído da lista. Nada foi mudado.";
        return;
      }
      const novo = { ...lerCampos(campos), ...(lista === "expressoes" ? { forma: "" } : {}) };
      linha.item = novo;
      recusada = false;
      acusar(erro, "");
      try {
        await listas.mudar(lista, (atuais) => atuais.map((i, n) => (n === posicao ? novo : i)), minha);
        // o servidor guarda sem maiúscula e sem espaço nas pontas
        if (linha.item === novo) textos.campos.forEach(([nome], i) => { if (document.activeElement !== campos[i]) campos[i].value = novo[nome]; });
        desenhar();
        contarGravacao(novo, itens.length);
      } catch (falha) {
        if (linha.item === novo) linha.item = visto;
        recusada = true;
        acusar(erro, frase(falha, posicao + 1));
      }
    }
    return linha;
  }

  /** "salvo", ou que a palavra já estava: o servidor guarda a repetida uma vez só. */
  function contarGravacao(novo, esperados) {
    const repetida = listas.ver(lista).itens.length < esperados;
    salvo.textContent = repetida ? `${textos.campos.map(([nome]) => novo[nome]).join(", ")}: já estava na lista.` : "salvo";
  }

  async function incluirNovo() {
    const vazio = novos.find((c) => !c.value.trim());
    if (vazio) { vazio.focus(); return; }
    const antes = listas.ver(lista).itens.length;
    acusar(erroDoNovo, "");
    const novo = lerCampos(novos);
    try {
      await listas.incluir(lista, [novo]);
      for (const campo of novos) campo.value = "";
      contarGravacao(novo, antes + 1);
      novos[0].focus();
    } catch (falha) {
      acusar(erroDoNovo, frase(falha, antes + 1));
    }
  }

  async function incluirColadas() {
    const linhas = colagem.value.split("\n").map((texto, i) => ({ texto: texto.trim(), numero: i + 1 })).filter((l) => l.texto);
    if (!linhas.length) { colagem.focus(); return; }
    const antes = listas.ver(lista).itens.length;
    trocar(errosDaColagem);
    try {
      await listas.incluir(lista, linhas.map((l) => separar(l.texto)));
      colagem.value = "";
      blocoDeColar.open = false;
      salvo.textContent = `${plural(linhas.length, "linha acrescentada", "linhas acrescentadas")}`;
    } catch (falha) {
      const problemas = falha.problemas ?? [];
      trocar(errosDaColagem, problemas.length ? problemas.map((p) => h("li", null, `Linha ${linhas[p.linha - antes - 1]?.numero ?? p.linha}. ${p.mensagem}`)) : h("li", null, falha.message),
        problemas.length > 0 && h("li", null, "Nada foi acrescentado."));
    }
  }

  function separar(texto) {
    const [primeira, ...resto] = texto.split(lista === "sinonimos" ? /[\t;,]/ : /\t/).map((p) => p.trim());
    if (lista === "stopwords") return { palavra: texto };
    if (lista === "expressoes") return { expressao: primeira, forma: resto[0] ?? "" };
    return { variante: primeira, canonico: resto.join(" ") };
  }
  const lerCampos = (campos) => Object.fromEntries(textos.campos.map(([nome], i) => [nome, limpar(campos[i].value)]));
  const lerChave = (item) => textos.campos.map(([nome]) => item[nome]).join("\t");

  desenhar();
  return { elemento, atualizar: desenhar };
}

/** De onde vieram as palavras já tiradas, enquanto sobrar alguma das que a rodada nova recebe. */
function contarOrigem({ iniciais = 0, itens }, trava) {
  if (!iniciais) return "";
  const quais = iniciais === itens.length ? "Lista inicial do AQS, com palavras de pouco sentido."
    : `${plural(iniciais, "palavra veio", "palavras vieram")} da lista inicial do AQS, que tem palavras de pouco sentido.`;
  return trava ? quais : `${quais} Mude à vontade.`;
}

function campoDeTexto(rotulo, exemplo, valor = "") {
  return h("input", { type: "text", value: valor, "aria-label": rotulo, placeholder: exemplo, autocomplete: "off", spellcheck: "false" });
}
/** Escreve como o servidor guarda, para a linha e a resposta baterem. */
const limpar = (texto) => texto.normalize("NFKC").trim().toLowerCase();
const temFoco = (elemento) => elemento.contains(document.activeElement);
const erroVazio = () => h("p", { class: "erro-da-acao", id: novoId("erro"), role: "alert", hidden: true });
function acusar(elemento, texto) {
  elemento.textContent = texto;
  elemento.hidden = !texto;
}
/** Mensagem do servidor para uma posição, ou a frase geral. */
function frase(erro, posicao) {
  const minhas = erro.problemas?.filter((p) => p.linha === posicao).map((p) => p.mensagem) ?? [];
  return minhas.join(" ") || [erro.message, ...(erro.problemas ?? []).map((p) => p.mensagem)].join(" ");
}
